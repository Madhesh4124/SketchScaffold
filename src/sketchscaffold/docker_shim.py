"""The sole Docker entry point, restricted to four Compose operations."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from sketchscaffold.compose import validate_compose_yaml

DockerOperation = Literal["up", "down", "logs", "ps"]


@dataclass(frozen=True)
class DockerResult:
    operation: DockerOperation
    returncode: int
    stdout: str
    stderr: str


class DockerOperationError(RuntimeError):
    def __init__(self, operation: str, detail: str, logs: str = "") -> None:
        self.operation = operation
        self.detail = detail
        self.logs = logs
        message = f"Docker Compose {operation} failed: {detail}"
        if logs:
            message += f"\nContainer logs:\n{logs}"
        super().__init__(message)


class DockerShim:
    """Run only `up`, `down`, `logs`, and `ps` for a validated Compose file."""

    allowed_operations = frozenset({"up", "down", "logs", "ps"})

    def up(self, compose_dir: Path) -> DockerResult:
        self._validate_compose(compose_dir)
        try:
            result = self._invoke("up", compose_dir, timeout=30)
        except (subprocess.TimeoutExpired, OSError) as exc:
            detail = (
                "timed out after 30 seconds"
                if isinstance(exc, subprocess.TimeoutExpired)
                else str(exc)
            )
            logs = self._best_effort_logs(compose_dir)
            self._best_effort_down(compose_dir)
            raise DockerOperationError("up", detail, logs) from exc
        if result.returncode != 0:
            logs = self._best_effort_logs(compose_dir)
            self._best_effort_down(compose_dir)
            detail = result.stderr.strip() or f"exit status {result.returncode}"
            raise DockerOperationError("up", detail, logs)
        return result

    def down(self, compose_dir: Path) -> DockerResult:
        self._validate_compose(compose_dir)
        return self._invoke("down", compose_dir, timeout=15)

    def logs(self, compose_dir: Path) -> DockerResult:
        self._validate_compose(compose_dir)
        return self._invoke("logs", compose_dir, timeout=15)

    def ps(self, compose_dir: Path) -> DockerResult:
        self._validate_compose(compose_dir)
        return self._invoke("ps", compose_dir, timeout=15)

    def _invoke(self, operation: DockerOperation, compose_dir: Path, timeout: int) -> DockerResult:
        if operation not in self.allowed_operations:
            raise ValueError(f"Docker operation {operation!r} is not allowed")
        directory, compose_file = self._compose_paths(compose_dir)
        project = "sketchscaffold-" + re.sub(r"[^a-z0-9_-]", "-", directory.name.lower())[:40]
        command = [
            "docker",
            "compose",
            "--project-name",
            project,
            "--project-directory",
            str(directory),
            "-f",
            str(compose_file),
            operation,
        ]
        if operation == "up":
            command.extend(["--detach", "--wait", "--wait-timeout", "30"])
        elif operation == "down":
            command.extend(["--remove-orphans", "--volumes", "--timeout", "2"])
        elif operation == "logs":
            command.extend(["--no-color", "--timestamps"])
        completed = subprocess.run(
            command,
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return DockerResult(operation, completed.returncode, completed.stdout, completed.stderr)

    def _best_effort_logs(self, compose_dir: Path) -> str:
        try:
            result = self._invoke("logs", compose_dir, timeout=10)
        except (OSError, subprocess.SubprocessError, ValueError):
            return "Container logs unavailable."
        return result.stdout.strip() or result.stderr.strip() or "No container logs were returned."

    def _best_effort_down(self, compose_dir: Path) -> None:
        try:
            self._invoke("down", compose_dir, timeout=10)
        except (OSError, subprocess.SubprocessError, ValueError):
            return

    @staticmethod
    def _compose_paths(compose_dir: Path) -> tuple[Path, Path]:
        directory = compose_dir.resolve(strict=True)
        compose_file = (directory / "compose.yaml").resolve(strict=True)
        if compose_file.parent != directory or not compose_file.is_file():
            raise ValueError("compose.yaml must be a regular file inside compose_dir")
        return directory, compose_file

    def _validate_compose(self, compose_dir: Path) -> None:
        _, compose_file = self._compose_paths(compose_dir)
        validate_compose_yaml(compose_file.read_text(encoding="utf-8"))
