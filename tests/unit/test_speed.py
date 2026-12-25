from typing import Any

import pytest

from recall.jobs import kaggle, speed, speed_script


def config() -> dict[str, Any]:
    specs = speed.model_specs(speed.read_yaml("speed.yaml"), speed.read_yaml("models.yaml"))
    return {"job_id": "speed-test", "ollama_version": "0.0.0", "models": specs}


def test_generated_notebook_compiles_and_holds_the_config() -> None:
    namespace: dict[str, Any] = {"__name__": "not_main"}
    exec(compile(speed.build_script(config()), "main.py", "exec"), namespace)

    assert namespace["CONFIG"] == config()


def test_roles_sharing_a_server_must_share_model_and_context() -> None:
    models = speed.read_yaml("models.yaml")
    with pytest.raises(ValueError, match="do not share"):
        speed.model_specs({"models": [{"role": ["answer", "judge"]}]}, models)


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            {"tool_calls": [{"function": {"name": "search_docs", "arguments": {"query": "x"}}}]},
            None,
        ),
        ({"content": "no thanks"}, "no tool call"),
        ({"tool_calls": [{"function": {"name": "rm", "arguments": {}}}]}, "wrong tool 'rm'"),
        ({"tool_calls": [{"function": {"name": "search_docs", "arguments": {}}}]}, "missing query"),
    ],
)
def test_tool_call_check(message: dict[str, Any], problem: str | None) -> None:
    assert speed_script.check_tool_call({"message": message}) == problem


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ('{"verdict": "yes", "reason": "it says so"}', None),
        ("yes", "not JSON"),
        ('{"verdict": "maybe", "reason": "x"}', "bad verdict"),
        ('{"verdict": "no"}', "missing reason"),
    ],
)
def test_structured_reply_check(content: str, problem: str | None) -> None:
    assert speed_script.check_structured({"message": {"content": content}}) == problem


def measurement(model: str, role: str, seconds: float, one_gpu: bool) -> dict[str, Any]:
    return {
        "model": model,
        "one_gpu_server": one_gpu,
        "pull_s": 100,
        "load_s": 20,
        "roles": {role: {"throughput": {"seconds_per_request": seconds}}},
    }


def test_projection_on_known_numbers() -> None:
    result = {
        "job_id": "j",
        "install_s": 0,
        "models": [measurement("a", "answer", 2.0, True), measurement("b", "check", 9.0, False)],
    }
    plan = {
        "gpu_count": 2,
        "projection": {
            "jobs": 2,
            "work": [{"name": "w", "calls": {"answer": 3600, "check": 400}}],
        },
    }

    projection = speed.project(result, plan)

    # 3600 x 2 s over two servers, plus 400 x 9 s on one, is 7200 s.
    assert projection["work"][0]["gpu_hours"] == 2.0
    assert projection["job_setup_gpu_hours"] == round(2 * 240 / 2 / 3600, 2)


def test_unmeasured_role_is_not_projected() -> None:
    plan = {"gpu_count": 2, "projection": {"jobs": 1, "work": [{"name": "w", "calls": {"x": 1}}]}}

    projection = speed.project({"job_id": "j", "models": []}, plan)

    assert projection["work"][0]["gpu_hours"] is None
    assert projection["total_gpu_hours"] is None


def test_kaggle_status_is_parsed() -> None:
    assert kaggle.parse_status('a/b has status "KernelWorkerStatus.RUNNING"') == "running"
    assert kaggle.parse_status('a/b has status "complete"') == "complete"
    with pytest.raises(kaggle.KaggleError):
        kaggle.parse_status("403 Forbidden")


def test_summary_reports_clean_version_and_measured_prompt_size() -> None:
    check = {
        "attempted": 10,
        "failures": ["3: no tool call"],
        "prompt_tokens_per_s": 700.0,
        "output_tokens_per_s": 30.0,
    }
    batch = {
        "concurrency": 4,
        "mean_prompt_tokens": 5000,
        "mean_output_tokens": 250,
        "seconds_per_request": 12.0,
    }
    result = {
        "job_id": "j",
        "started_at": "t",
        "ollama_version": "Warning: no server\nWarning: client version is 1.2.3",
        "models": [
            {
                "model": "m",
                "roles": {
                    "answer": {"tool_calls": check, "structured": check, "throughput": batch}
                },
            }
        ],
    }
    plan = {"models": [{"role": ["answer"], "prompt_tokens": 4000}]}
    projection = {"work": [], "assumed_jobs": 1, "job_setup_gpu_hours": 0, "total_gpu_hours": 0}

    text = speed.summary(result, projection, plan)

    assert "Ollama 1.2.3." in text
    assert "answer 5000 (set: 4000)" in text
    assert "9/10" in text
    assert "3: no tool call" in text
