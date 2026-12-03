"""Persistent request accounting shared by local MCP processes."""

import sqlite3
import time
from pathlib import Path


class GeminiRateLimitError(RuntimeError):
    """A local Gemini request budget is exhausted."""


class GeminiQuota:
    """Reserve attempts atomically, including failed requests and correction retries.

    A rolling 24-hour cap is conservative across provider daily reset time zones.
    All processes must share the same ledger path. Calls outside this application
    are not visible to the ledger.
    """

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
            if daily >= 20:
                raise GeminiRateLimitError(
                    "Gemini daily budget exhausted (20 per rolling 24 hours)"
                )
            if minute >= 5:
                raise GeminiRateLimitError("Gemini minute budget exhausted (5 per rolling minute)")
            connection.execute("INSERT INTO requests VALUES (?)", (timestamp,))
