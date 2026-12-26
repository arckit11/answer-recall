"""`recall eval ...` and `recall cases ...`."""

import json
from pathlib import Path
from typing import Annotated

import typer
import yaml

from recall.db import store
from recall.evals import calibrate, experiments, gate, mutants, report, runner
from recall.evals.cases import suite as load_suite
from recall.evals.cases import validate

eval_app = typer.Typer(no_args_is_help=True, help="Run, compare and gate test runs.")
cases_app = typer.Typer(no_args_is_help=True, help="Build and check the test set.")

Backend = Annotated[str, typer.Option(help="kaggle, local or fake")]


@cases_app.command("validate")
def validate_cases() -> None:
    """Quotes exist, patterns match, no page in both splits, no duplicates."""
    problems = validate(store.connect())
    for problem in problems:
        typer.echo(problem)
    typer.echo(f"{len(problems)} problems")
    raise typer.Exit(1 if problems else 0)


@cases_app.command("build")
def build_cases() -> None:
    """Turn fetched draft results into the files in datasets/."""
    from recall.evals import build

    typer.echo(json.dumps(build.build(), indent=2))


@eval_app.command("run")
def run_suite(
    suite: Annotated[str, typer.Option(help="smoke, critical, gate or dev")] = "gate",
    repeats: int = 3,
    config: Annotated[Path | None, typer.Option(help="YAML of agent config changes")] = None,
    backend: Backend = "kaggle",
    run_id: str = "",
    variant: str = "agent",
) -> None:
    """Run a suite. The same run id resumes where it stopped."""
    from recall.evals import fingerprint

    cases = load_suite(suite)
    if not cases:
        raise typer.BadParameter(f"suite {suite} has no cases yet")
    overrides = yaml.safe_load(config.read_text()) if config else {}
    run_id = run_id or f"{suite}-{fingerprint.evidence_hash()[:8]}"
    spec = runner.RunSpec(
        run_id, variant, tuple(c.id for c in cases), repeats, suite, overrides or {}
    )
    if backend == "kaggle":
        record = experiments.submit(run_id, [spec], cases, f"{suite} run {run_id}")
        typer.echo(f"submitted {record['id']}; then: recall job wait {record['id']}")
        return
    for summary in experiments.run_here(run_id, [spec], cases, backend, "local run"):
        typer.echo(json.dumps(summary, indent=2))


@eval_app.command("report")
def rebuild(name: str) -> None:
    """Grade again from the saved results of a job. No model is called."""
    from recall.evals import reports_cli

    for folder in reports_cli.build(name):
        typer.echo(folder)


def _compare(baseline: str, candidate: str, model_comparison: bool) -> gate.Verdict:
    before_manifest, before = report.load(baseline)
    after_manifest, after = report.load(candidate)
    gate.check_comparable(before_manifest, after_manifest, model_comparison)
    return gate.decide(before, after)


@eval_app.command("compare")
def compare(baseline: str, candidate: str, model_comparison: bool = False) -> None:
    """What changed between two runs, by how much, and which cases flipped."""
    verdict = _compare(baseline, candidate, model_comparison)
    typer.echo(gate.sentence(verdict))
    for name, delta in verdict.deltas.items():
        typer.echo(
            f"  {name:<11} {delta['value'] * 100:+6.1f} points "
            f"[{delta['low'] * 100:+.1f}, {delta['high'] * 100:+.1f}]"
        )
    for label, cases in (
        ("now failing", verdict.flipped_fail),
        ("now passing", verdict.flipped_pass),
    ):
        for case in cases:
            typer.echo(f"  {label}: {case}  /runs/{candidate}/cases/{case}?base={baseline}")


def baseline_id() -> str:
    from recall import paths

    data = json.loads((paths.REPORTS / "baseline.json").read_text())
    return str(data["run_id"])


@eval_app.command("gate")
def run_gate(candidate: str, baseline: str = "", model_comparison: bool = False) -> None:
    """Exit 0 pass, 1 blocked, 2 could not decide."""
    try:
        verdict = _compare(baseline or baseline_id(), candidate, model_comparison)
    except (FileNotFoundError, gate.Incomparable) as error:
        typer.echo(f"Could not decide: {error}")
        raise typer.Exit(2) from error
    typer.echo(gate.sentence(verdict))
    raise typer.Exit(verdict.exit_code)


@eval_app.command("selftest")
def selftest(
    mutant: str = "",
    fake: Annotated[bool, typer.Option(help="Scripted model on the mini corpus")] = False,
) -> None:
    """Break the agent on purpose and check that the gate notices."""
    if fake:
        from recall.evals.selftest_fake import selftest as run_fake

        raise typer.Exit(0 if run_fake(say=typer.echo) else 1)
    from recall.evals import harness

    names = [mutant] if mutant else [v.id for v in mutants.MUTANTS]
    harness.submit_mutants(names, typer.echo)


@eval_app.command("search")
def search_quality(
    tune: Annotated[bool, typer.Option(help="Try other fusion settings instead")] = False,
) -> None:
    """Compare keyword, vector, fused and reranked search on the dev questions. No GPU is needed."""
    from recall.evals import search_eval
    from recall.evals.cases import load_cases
    from recall.search.search import default_searcher

    if tune:
        for row in search_eval.tune(default_searcher(), load_cases("dev"))["tried"]:
            typer.echo(json.dumps(row))
        return
    search_eval.write(default_searcher(), load_cases("dev"), "dev", typer.echo)


@eval_app.command("stale")
def stale_pairs(run_id: str = "stale-dev") -> None:
    """Run outdated-answer detection and its baselines on the dev pairs, on Kaggle."""
    from recall.evals import fingerprint
    from recall.evals.cases import load_pairs
    from recall.jobs import manage, pack
    from recall.stale import evaluate

    if not run_id.startswith("stale"):
        raise typer.BadParameter("the run id must start with 'stale'")
    pack.require_clean()
    job = evaluate.build_job(run_id, load_pairs("dev"))
    job["evidence_hash"] = fingerprint.evidence_hash()
    experiments.spec_path(run_id).parent.mkdir(parents=True, exist_ok=True)
    experiments.spec_path(run_id).write_text(json.dumps(job))
    record = manage.submit(run_id, job)
    record["evidence_hash"] = job["evidence_hash"]
    manage.save_record(record)
    typer.echo(f"submitted {record['id']}; then: recall job wait {record['id']}")


@eval_app.command("release")
def release(reason: str) -> None:
    """The one held-out run. Needs a clean tree and is logged."""
    from recall.evals import release as job

    job.run(reason, typer.echo)


@eval_app.command("calibrate")
def run_calibrate(
    export: Annotated[list[str], typer.Option(help="Run ids to sample claims from")] = [],  # noqa: B006
) -> None:
    """Compare the judge with a person's labels, or export claims to label."""
    if export:
        typer.echo(f"{calibrate.export(export)} claims in {calibrate.labels_path()}")
    typer.echo(json.dumps(calibrate.write_report(), indent=2))
