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


def main() -> None:
    app()


if __name__ == "__main__":
    main()
