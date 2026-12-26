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


@app.command()
def search(
    query: str,
    snapshot: str = "S3",
    mode: Annotated[str, typer.Option(help="keyword, vector, fused or reranked")] = "",
    keep: int = 6,
) -> None:
    """Search one snapshot and print what comes back."""
    from recall.search.search import default_searcher

    searcher = default_searcher()
    ids = searcher.search(query, snapshot, keep=keep, mode=mode or None)  # type: ignore[arg-type]
    for section in store.sections_by_ids(searcher.db, ids):
        typer.echo(f"{section.id}  {section.title}\n    {section.url}")


@app.command()
def ask(question: str, snapshot: str = "S3") -> None:
    """Answer one question with the small local model."""
    from recall.agent import loop
    from recall.agent.config import default_config
    from recall.ledger import otel
    from recall.ledger.store import save_answer
    from recall.llm.ollama import Ollama
    from recall.search.search import default_searcher

    config = default_config("local")

    def show(step: dict[str, object]) -> None:
        if step["kind"] == "tool":
            typer.echo(f"  {step['name']} {step.get('input')}")

    searcher = default_searcher()
    trace = loop.answer(question, snapshot, Ollama(), searcher, config, on_step=show)
    typer.echo(f"\n{config.settings.model} on docs as of {snapshot}: {trace['outcome']}")
    typer.echo(trace["answer"])
    final = trace["submission"] or {"claims": []}
    for claim in final["claims"]:
        for citation in claim["citations"]:
            typer.echo(f'  "{citation["quotes"][0][:160]}"\n    {citation["url"]}')
    save_answer(searcher.db, trace, searcher.embedder)
    otel.export(trace, config.settings.model)


stale_app = typer.Typer(no_args_is_help=True, help="Outdated answers.")
app.add_typer(stale_app, name="stale")


@stale_app.command("check")
def stale_check(
    old: Annotated[str, typer.Option("--from")] = "S2",
    new: Annotated[str, typer.Option("--to")] = "S3",
    backend: Annotated[str, typer.Option(help="local or fake")] = "local",
) -> None:
    """Check every saved answer from one snapshot against a newer one, and draft corrections."""
    from recall.agent.config import default_config
    from recall.llm.base import LLM, settings_for
    from recall.llm.ollama import Ollama
    from recall.llm.scripted import ScriptedAgent
    from recall.search.search import default_searcher
    from recall.stale import check

    models = paths.read_config("models.yaml")
    llm: LLM = Ollama() if backend == "local" else ScriptedAgent()
    tally = check.check(
        default_searcher(),
        llm,
        settings_for("local", models),
        default_config("local", models),
        old,
        new,
        typer.echo,
    )
    typer.echo(check.as_json(tally))


@stale_app.command("import")
def stale_import() -> None:
    """Load the flagged answers of the measured dev run into the ledger."""
    from recall.search.embed import FastEmbedder
    from recall.stale.load import import_items

    typer.echo(f"{import_items(store.connect(), FastEmbedder())} recall items added")


@app.command()
def serve() -> None:
    """Run the web app on localhost."""
    import uvicorn

    from recall.api.main import create_app

    port = int(paths.read_config("app.yaml")["api_port"])
    uvicorn.run(create_app(), host="127.0.0.1", port=port)


def main() -> None:
    from recall.evals.cli import cases_app, eval_app

    app.add_typer(eval_app, name="eval")
    app.add_typer(cases_app, name="cases")
    app()


if __name__ == "__main__":
    main()
