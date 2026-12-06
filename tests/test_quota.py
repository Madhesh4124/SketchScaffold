from pathlib import Path

import pytest

from sketchscaffold.quota import (
    GeminiQuota,
    GeminiRateLimitError,
    NvidiaQuota,
    NvidiaRateLimitError,
)


def test_shared_minute_limit_and_expiry(tmp_path: Path) -> None:
    path = tmp_path / "quota.sqlite3"
    for _ in range(5):
        GeminiQuota(path).reserve(100)
    with pytest.raises(GeminiRateLimitError, match="minute"):
        GeminiQuota(path).reserve(159)
    GeminiQuota(path).reserve(160)


def test_daily_limit_survives_new_instances(tmp_path: Path) -> None:
    path = tmp_path / "quota.sqlite3"
    for index in range(20):
        GeminiQuota(path).reserve(index * 61)
    with pytest.raises(GeminiRateLimitError, match="daily"):
        GeminiQuota(path).reserve(2000)
    GeminiQuota(path).reserve(86400)


def test_nvidia_models_share_a_separate_persistent_minute_budget(tmp_path):
    path = tmp_path / "nvidia.sqlite3"
    for _ in range(10):
        NvidiaQuota(path).reserve(100)
    with pytest.raises(NvidiaRateLimitError, match="minute") as error:
        NvidiaQuota(path).reserve(159)
    assert 1 <= error.value.retry_after < 2
    NvidiaQuota(path).reserve(160)
    GeminiQuota(tmp_path / "gemini.sqlite3").reserve(159)


def test_nvidia_daily_cap_counts_failures_across_instances(tmp_path):
    path = tmp_path / "nvidia.sqlite3"
    for index in range(100):
        NvidiaQuota(path).reserve(index * 61)
    with pytest.raises(NvidiaRateLimitError, match="daily") as error:
        NvidiaQuota(path).reserve(6200)
    assert error.value.retry_after is None


def test_parallel_nvidia_reservations_cannot_exceed_the_shared_limit(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "nvidia.sqlite3"

    def reserve(_):
        try:
            NvidiaQuota(path).reserve(100)
            return True
        except NvidiaRateLimitError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(14))) == 10
