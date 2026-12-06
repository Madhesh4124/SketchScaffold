"""Atomic demo admission limits; Firestore keeps hosted limits across restarts."""

import os
import sqlite3
import time
from pathlib import Path
from threading import Lock

from sketchscaffold.quota import RequestBudgetError


def check_limit(attempts: list[float], now: float, daily: int, minute: int) -> None:
    if len(attempts) >= daily:
        raise RequestBudgetError("Today's demo allowance is used. Try the saved examples.")
    recent = [at for at in attempts if at > now - 60]
    if len(recent) >= minute:
        raise RequestBudgetError("Please wait a minute before trying again.", retry_after=60)


class DemoBudget:
    def __init__(self, path: Path, daily: int = 20, project: str | None = None):
        if not 1 <= daily <= 100:
            raise ValueError("Demo daily cap must be between 1 and 100")
        self.path, self.daily, self.project = path, daily, project
        self.client = None
        self._client_lock = Lock()

    def _get_cloud_client(self):
        from google.cloud import firestore

        with self._client_lock:
            if self.client is None:
                self.client = firestore.Client(project=self.project)
            return self.client

    def reserve(self, scope: str = "attempts", now: float | None = None) -> None:
        timestamp = time.time() if now is None else now
        daily, minute = (self.daily, 5) if scope == "attempts" else (30, 2)
        if self.project:
            self._reserve_cloud(scope, timestamp, daily, minute)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=10) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS events (scope TEXT, at REAL)")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM events WHERE at <= ?", (timestamp - 86400,))
            attempts = [
                row[0]
                for row in connection.execute("SELECT at FROM events WHERE scope = ?", (scope,))
            ]
            check_limit(attempts, timestamp, daily, minute)
            connection.execute("INSERT INTO events VALUES (?, ?)", (scope, timestamp))

    def _reserve_cloud(self, scope: str, now: float, daily: int, minute: int) -> None:
        from google.cloud import firestore

        client = self._get_cloud_client()
        ref = client.collection("sketchscaffold_demo_limits").document(scope)

        @firestore.transactional
        def reserve(transaction):
            snapshot = ref.get(transaction=transaction)
            data = snapshot.to_dict() or {}
            attempts = [at for at in data.get("attempts", []) if at > now - 86400]
            check_limit(attempts, now, daily, minute)
            transaction.set(ref, {"attempts": [*attempts, now]})

        reserve(client.transaction())


class CombinedQuota:
    """Called at each actual transport attempt, including SDK retries."""

    def __init__(self, budget: DemoBudget, provider_quota):
        self.budget, self.provider_quota = budget, provider_quota

    def reserve(self) -> None:
        # Conservative reservations are never refunded after another limiter rejects.
        self.budget.reserve()
        self.provider_quota.reserve()


def configured_budget() -> DemoBudget:
    project = os.environ.get("DEMO_QUOTA_PROJECT")
    if os.environ.get("K_SERVICE") and not project:
        raise RuntimeError("Hosted demo requires DEMO_QUOTA_PROJECT for durable limits")
    return DemoBudget(
        Path(os.environ.get("DEMO_BUDGET_PATH", ".sketchscaffold/demo-budget.sqlite3")),
        daily=int(os.environ.get("DEMO_DAILY_LIMIT", "20")),
        project=project,
    )
