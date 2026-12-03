"""Generate and validate the small, fixed Docker Compose scaffold."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from sketchscaffold.compose_models import (
    NETWORK_NAME,
    POSTGRES_IMAGE,
    REDIS_IMAGE,
    STUB_IMAGE,
    ComposeDocument,
)
from sketchscaffold.models import DirectedGraph

LOCAL_DATABASE_PASSWORD = "sketchscaffold-local-only"
STUB_HEALTHCHECK = [
    "CMD",
    "python",
    "-c",
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')",
]


@dataclass(frozen=True)
class ComposeArtifacts:
    compose_yaml: str
    config: dict


def validate_compose_yaml(compose_yaml: str) -> ComposeDocument:
    """Parse YAML safely and validate every field against the compose allowlist."""
    try:
        payload = yaml.safe_load(compose_yaml)
    except yaml.YAMLError as exc:
        raise ValueError("Compose document is not valid YAML") from exc
    if not isinstance(payload, dict):
        raise ValueError("Compose document must be a mapping")
    return ComposeDocument.model_validate(payload)


def generate_compose(graph: DirectedGraph, output_dir: Path | None = None) -> ComposeArtifacts:
    """Generate a Compose preview and a machine-readable service configuration."""
    graph = DirectedGraph.model_validate(graph.model_dump(mode="json"))
    services: dict[str, dict] = {}
    config: dict[str, dict] = {}
    volumes: dict[str, dict] = {}

    for node in graph.nodes:
        common = {
            "networks": [NETWORK_NAME],
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "mem_limit": "256m" if node.kind == "fastapi" else "512m",
            "cpus": "0.50",
            "pids_limit": 128 if node.kind == "fastapi" else 64,
            "tmpfs": ["/tmp:rw,noexec,nosuid,size=32m"],
        }

        if node.kind == "fastapi":
            outgoing = [
                {
                    "source": node.id,
                    "target": edge.target,
                    "target_kind": next(
                        item.kind for item in graph.nodes if item.id == edge.target
                    ),
                    "type": edge.type,
                    "password": LOCAL_DATABASE_PASSWORD if edge.type == "db-connection" else None,
                }
                for edge in graph.edges
                if edge.source == node.id
            ]
            environment = {
                "ROLE": "fastapi",
                "EDGES_JSON": json.dumps(outgoing, separators=(",", ":")),
            }
            services[node.id] = {
                "image": STUB_IMAGE,
                "environment": environment,
                "healthcheck": {
                    "test": STUB_HEALTHCHECK,
                    "interval": "2s",
                    "timeout": "2s",
                    "retries": 15,
                    "start_period": "5s",
                },
                **common,
            }
            config[node.id] = {"role": "fastapi", "edges": outgoing, "image": STUB_IMAGE}
        elif node.kind == "redis":
            volume_name = f"redis-{node.id}-data"
            services[node.id] = {
                "image": REDIS_IMAGE,
                "environment": {"ROLE": "redis", "REDIS_PASSWORD": LOCAL_DATABASE_PASSWORD},
                "user": "999:999",
                "command": ["redis-server", "--requirepass", LOCAL_DATABASE_PASSWORD],
                "healthcheck": {
                    "test": ["CMD", "redis-cli", "-a", LOCAL_DATABASE_PASSWORD, "ping"],
                    "interval": "2s",
                    "timeout": "2s",
                    "retries": 15,
                    "start_period": "5s",
                },
                "volumes": [f"{volume_name}:/data"],
                **common,
            }
            volumes[volume_name] = {}
            config[node.id] = {"role": "redis", "image": REDIS_IMAGE}
        else:
            volume_name = f"postgres-{node.id}-data"
            services[node.id] = {
                **common,
                "image": POSTGRES_IMAGE,
                "environment": {
                    "ROLE": "postgres",
                    "POSTGRES_DB": "sketchscaffold",
                    "POSTGRES_USER": "sketchscaffold",
                    "POSTGRES_PASSWORD": LOCAL_DATABASE_PASSWORD,
                    "PGDATA": "/data",
                },
                "healthcheck": {
                    "test": ["CMD-SHELL", "pg_isready -U sketchscaffold -d sketchscaffold"],
                    "interval": "2s",
                    "timeout": "2s",
                    "retries": 15,
                    "start_period": "5s",
                },
                "volumes": [f"{volume_name}:/data"],
                "tmpfs": [
                    "/tmp:rw,noexec,nosuid,size=32m",
                    "/var/run/postgresql:rw,noexec,nosuid,size=16m",
                ],
                "user": "999:999",
            }
            volumes[volume_name] = {
                "driver": "local",
                "driver_opts": {
                    "type": "tmpfs",
                    "device": "tmpfs",
                    "o": "size=64m,uid=999,gid=999,mode=0700",
                },
            }
            config[node.id] = {"role": "postgres", "image": POSTGRES_IMAGE}

    document = {
        "services": services,
        "networks": {NETWORK_NAME: {"internal": True}},
        "volumes": volumes,
    }
    compose_yaml = yaml.safe_dump(document, sort_keys=False, allow_unicode=False)
    validate_compose_yaml(compose_yaml)

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "compose.yaml").write_text(compose_yaml, encoding="utf-8")
        (output_dir / "config.json").write_text(
            json.dumps(config, indent=2) + "\n", encoding="utf-8"
        )

    return ComposeArtifacts(compose_yaml=compose_yaml, config=config)
