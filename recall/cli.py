"""The `recall` command. Each command is a thin call into the module that does the work."""

import json
from typing import Annotated

import typer

from recall import paths
from recall.db import store

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def root() -> None:
    """A RAG agent over the Kubernetes docs and the harness that tests it."""


@app.command()
def ingest(
    report: Annotated[bool, typer.Option(help="Write reports/corpus/summary.json")] = True,
) -> None:
    """Fetch, clean, split, store and embed the four snapshots."""
    from recall.corpus import ingest as job
    from recall.corpus import report as corpus_report
    from recall.search.embed import FastEmbedder

    db = store.connect()
    result = job.ingest(db, paths.read_config("corpus.yaml"), FastEmbedder())
    typer.echo(json.dumps(result, indent=2))
    if report:
        corpus_report.write(db, result)


job_app = typer.Typer(no_args_is_help=True, help="Kaggle GPU jobs.")
app.add_typer(job_app, name="job")


@job_app.command()
def submit(name: str) -> None:
    """Pack the committed code and the database, and start a private notebook."""
    from recall.jobs import manage

    typer.echo(json.dumps(manage.submit(name), indent=2))


@job_app.command()
def wait(job_id: str) -> None:
    """Poll until the job ends, then fetch its results."""
    from recall.jobs import manage

    typer.echo(json.dumps(manage.wait(job_id), indent=2))


@job_app.command()
def fetch(job_id: str) -> None:
    """Download a job's output and import it. Importing twice changes nothing."""
    from recall.jobs import manage

    typer.echo(json.dumps(manage.fetch(job_id), indent=2))


@job_app.command()
def status(job_id: str) -> None:
    from recall.jobs import manage

    typer.echo(manage.status(job_id))


@app.command()
def quota() -> None:
    """GPU hours left this week: the lower of our own log and Kaggle's figure."""
    from datetime import UTC, datetime

    from recall.jobs import kaggle, manage
    from recall.jobs import quota as guard

    limits = manage.limits()
    platform = kaggle.gpu_hours_remaining()
    left = guard.remaining_hours(datetime.now(UTC), limits, platform)
    typer.echo(f"{left:.2f} GPU hours left (Kaggle reports {platform:.2f})")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
