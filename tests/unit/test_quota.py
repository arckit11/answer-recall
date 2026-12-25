from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from recall.jobs import quota

SATURDAY = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


@pytest.fixture
def config(tmp_path: Path) -> quota.QuotaConfig:
    return quota.QuotaConfig(
        weekly_gpu_hours=30, reset_weekday=5, reset_hour_utc=0, log=tmp_path / "quota.json"
    )


def test_job_past_the_weekly_hours_is_refused(config: quota.QuotaConfig) -> None:
    quota.reserve("a", "first", 28, SATURDAY, config)
    quota.finish("a", SATURDAY + timedelta(hours=28), 28, config)

    with pytest.raises(quota.QuotaExceeded, match="needs 3.00 GPU hours, 2.00 left"):
        quota.reserve("b", "second", 3, SATURDAY + timedelta(days=2), config)

    assert [job.id for job in quota.load_jobs(config)] == ["a"]


def test_unfinished_job_holds_its_reservation(config: quota.QuotaConfig) -> None:
    quota.reserve("a", "running", 20, SATURDAY, config)

    with pytest.raises(quota.QuotaExceeded):
        quota.reserve("b", "second", 11, SATURDAY, config)


def test_finished_job_counts_its_real_hours(config: quota.QuotaConfig) -> None:
    quota.reserve("a", "quick", 20, SATURDAY, config)
    quota.finish("a", SATURDAY + timedelta(hours=1), 1, config)

    assert quota.remaining_hours(SATURDAY, config) == 29


def test_kaggle_figure_wins_when_lower(config: quota.QuotaConfig) -> None:
    with pytest.raises(quota.QuotaExceeded):
        quota.reserve("a", "job", 5, SATURDAY, config, platform_remaining=4)


def test_hours_return_after_the_weekly_reset(config: quota.QuotaConfig) -> None:
    quota.reserve("a", "last week", 30, SATURDAY - timedelta(days=1), config)

    assert quota.remaining_hours(SATURDAY, config) == 30


@pytest.mark.parametrize(
    ("now", "start"),
    [
        (datetime(2026, 12, 26, 0, 0, tzinfo=UTC), datetime(2026, 12, 26, tzinfo=UTC)),
        (datetime(2026, 12, 25, 23, 59, tzinfo=UTC), datetime(2026, 12, 19, tzinfo=UTC)),
        (datetime(2027, 1, 1, 12, 0, tzinfo=UTC), datetime(2026, 12, 26, tzinfo=UTC)),
    ],
)
def test_week_starts_on_saturday(config: quota.QuotaConfig, now: datetime, start: datetime) -> None:
    assert quota.week_start(now, config) == start
