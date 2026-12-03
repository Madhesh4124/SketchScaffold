from pathlib import Path

import pytest

from sketchscaffold.quota import GeminiQuota, GeminiRateLimitError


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
