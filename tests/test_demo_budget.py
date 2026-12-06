"""Offline checks for concurrent, lazy cloud-client ownership."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import ModuleType, SimpleNamespace

import pytest

from sketchscaffold.demo_budget import DemoBudget


def fake_firestore(monkeypatch, factory):
    cloud = ModuleType("google.cloud")
    cloud.firestore = SimpleNamespace(Client=factory)
    monkeypatch.setitem(sys.modules, "google.cloud", cloud)


def test_cloud_client_is_initialized_once_across_simultaneous_workers(tmp_path, monkeypatch):
    created = []
    gate = Barrier(8)

    def factory(**kwargs):
        time.sleep(0.02)  # Let the other workers reach the lazy-init boundary.
        client = object()
        created.append(client)
        return client

    fake_firestore(monkeypatch, factory)
    budget = DemoBudget(tmp_path / "unused", project="offline-project")

    def get_client(_):
        gate.wait(timeout=10)
        return budget._get_cloud_client()

    with ThreadPoolExecutor(max_workers=8) as pool:
        clients = list(pool.map(get_client, range(8)))
    assert len(created) == 1
    assert all(client is created[0] for client in clients)


def test_failed_cloud_client_initialization_can_retry_without_retaining_a_bad_client(
    tmp_path, monkeypatch
):
    calls = []
    healthy = object()

    def factory(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("unavailable")
        return healthy

    fake_firestore(monkeypatch, factory)
    budget = DemoBudget(tmp_path / "unused", project="offline-project")
    with pytest.raises(RuntimeError):
        budget._get_cloud_client()
    assert budget.client is None
    assert budget._get_cloud_client() is healthy
