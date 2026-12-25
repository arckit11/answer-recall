"""Weekly GPU-hour guard. A job must reserve its projected hours before it is submitted."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class QuotaExceeded(Exception):
    pass


@dataclass(frozen=True)
class QuotaConfig:
    weekly_gpu_hours: float
    reset_weekday: int
    reset_hour_utc: int
    log: Path

    @classmethod
    def load(cls, path: Path) -> "QuotaConfig":
        raw = yaml.safe_load(path.read_text())
        return cls(
            weekly_gpu_hours=float(raw["weekly_gpu_hours"]),
            reset_weekday=WEEKDAYS.index(raw["reset_weekday"]),
            reset_hour_utc=int(raw["reset_hour_utc"]),
            log=path.parent.parent / raw["log"],
        )


@dataclass
class Job:
    id: str
    purpose: str
    started_at: str
    reserved_hours: float
    ended_at: str | None = None
    gpu_hours: float | None = None


def week_start(now: datetime, config: QuotaConfig) -> datetime:
    start = now.astimezone(UTC).replace(
        hour=config.reset_hour_utc, minute=0, second=0, microsecond=0
    )
    start -= timedelta(days=(start.weekday() - config.reset_weekday) % 7)
    return start if start <= now else start - timedelta(days=7)


def load_jobs(config: QuotaConfig) -> list[Job]:
    if not config.log.exists():
        return []
    return [Job(**item) for item in json.loads(config.log.read_text())["jobs"]]


def save_jobs(jobs: list[Job], config: QuotaConfig) -> None:
    config.log.parent.mkdir(parents=True, exist_ok=True)
    temporary = config.log.with_suffix(".tmp")
    temporary.write_text(json.dumps({"jobs": [asdict(j) for j in jobs]}, indent=2) + "\n")
    temporary.replace(config.log)


def used_hours(jobs: list[Job], now: datetime, config: QuotaConfig) -> float:
    start = week_start(now, config)
    return sum(
        # An unfinished job counts in full, so two jobs cannot both claim the same hours.
        job.reserved_hours if job.gpu_hours is None else job.gpu_hours
        for job in jobs
        if datetime.fromisoformat(job.started_at) >= start
    )


def remaining_hours(
    now: datetime, config: QuotaConfig, platform_remaining: float | None = None
) -> float:
    ours = config.weekly_gpu_hours - used_hours(load_jobs(config), now, config)
    if platform_remaining is not None:
        ours = min(ours, platform_remaining)
    return max(ours, 0.0)


def reserve(
    job_id: str,
    purpose: str,
    hours: float,
    now: datetime,
    config: QuotaConfig,
    platform_remaining: float | None = None,
) -> Job:
    if hours <= 0:
        raise ValueError("projected hours must be positive")
    left = remaining_hours(now, config, platform_remaining)
    if hours > left:
        raise QuotaExceeded(
            f"{purpose}: needs {hours:.2f} GPU hours, {left:.2f} left in the week "
            f"starting {week_start(now, config):%Y-%m-%d %H:%M} UTC"
        )
    jobs = load_jobs(config)
    if any(j.id == job_id for j in jobs):
        raise ValueError(f"job {job_id} already exists")
    job = Job(id=job_id, purpose=purpose, started_at=now.isoformat(), reserved_hours=hours)
    save_jobs([*jobs, job], config)
    return job


def finish(job_id: str, ended_at: datetime, gpu_hours: float, config: QuotaConfig) -> None:
    jobs = load_jobs(config)
    job = next(j for j in jobs if j.id == job_id)
    job.ended_at = ended_at.isoformat()
    job.gpu_hours = round(gpu_hours, 4)
    save_jobs(jobs, config)
