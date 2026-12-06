"""Persistent request accounting shared by local MCP processes."""

import sqlite3
import time
from pathlib import Path


class RequestBudgetError(RuntimeError):
    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class GeminiRateLimitError(RequestBudgetError):
    """A local Gemini request budget is exhausted."""


class GeminiQuota:
    """Reserve attempts atomically, including failed requests and correction retries.

    A rolling 24-hour cap is conservative across provider daily reset time zones.
    All processes must share the same ledger path. Calls outside this application
    are not visible to the ledger.
    """

    provider = "Gemini"
    daily_limit = 20
    minute_limit = 5
    error_type = GeminiRateLimitError

    def __init__(self, path: Path = Path(".sketchscaffold/gemini-quota.sqlite3")) -> None:
        self.path = path

    def reserve(self, now: float | None = None) -> None:
        timestamp = time.time() if now is None else now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=10) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS requests (at REAL NOT NULL)")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM requests WHERE at <= ?", (timestamp - 86400,))
            daily = connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
            minute = connection.execute(
                "SELECT COUNT(*) FROM requests WHERE at > ?", (timestamp - 60,)
            ).fetchone()[0]
            if daily >= self.daily_limit:
                raise self.error_type(
                    f"{self.provider} daily budget exhausted "
                    f"({self.daily_limit} per rolling 24 hours)"
                )
            if minute >= self.minute_limit:
                oldest = connection.execute(
                    "SELECT MIN(at) FROM requests WHERE at > ?", (timestamp - 60,)
                ).fetchone()[0]
                raise self.error_type(
                    f"{self.provider} minute budget exhausted "
                    f"({self.minute_limit} per rolling minute)",
                    retry_after=max(0.05, oldest + 60 - timestamp + 0.05),
                )
            connection.execute("INSERT INTO requests VALUES (?)", (timestamp,))


class NvidiaRateLimitError(RequestBudgetError):
    """The independent, shared NVIDIA request budget is exhausted."""


class NvidiaQuota(GeminiQuota):
    """Local conservative budget, not a claim about an account's provider quota."""

    provider = "NVIDIA"
    daily_limit = 100
    minute_limit = 10
    error_type = NvidiaRateLimitError

    def __init__(self, path: Path = Path(".sketchscaffold/nvidia-quota.sqlite3")) -> None:
        super().__init__(path)
