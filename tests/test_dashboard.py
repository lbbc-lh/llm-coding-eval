import json

from llm_eval.harness import ExecutionRecord
from llm_eval.metrics import MetricsSummary
from llm_eval.storage import ResultStore


def test_dashboard_queries(tmp_path) -> None:
    store = ResultStore(tmp_path / "eval.sqlite")
    experiment = store.create_experiment(
        model_name="demo-model",
        dataset_name="demo-benchmark",
        config={"benchmark_name": "humaneval", "sample_size": 2},
        total_tasks_expected=1,
        total_samples_expected=1,
    )
    store.save_result(
        experiment.experiment_id,
        ExecutionRecord(
            task_id="task_1",
            model_name="demo-model",
            sample_index=0,
            generated_code="def solve():\n    return 1\n",
            result="passed",
            runtime_seconds=0.1,
            error_type=None,
            stdout="",
            stderr="",
            metadata={},
        ),
    )
    store.save_metrics(
        experiment.experiment_id,
        MetricsSummary(
            model_name="demo-model",
            total_tasks=1,
            total_samples=1,
            pass_at_1=1.0,
            pass_at_5=1.0,
            average_runtime=0.1,
            error_rate=0.0,
            compile_error_rate=0.0,
            runtime_error_rate=0.0,
            timeout_rate=0.0,
            test_success_rate=1.0,
        ),
    )

    summary = store.fetch_dashboard_summary()
    assert summary["experiments"] == 1
    assert summary["models"] == 1

    experiments = store.fetch_recent_experiments()
    assert experiments[0]["benchmark_name"] == "humaneval"
    assert experiments[0]["status"] == "completed"
    assert experiments[0]["progress_percent"] == 100.0

    store.update_experiment_progress(experiment.experiment_id, 1)
    store.update_experiment_status(experiment.experiment_id, "completed")

    detail = store.fetch_experiment_detail(experiment.experiment_id)
    assert detail["model_name"] == "demo-model"
    assert detail["results"][0]["task_id"] == "task_1"
    assert detail["status"] == "completed"
    assert detail["progress_percent"] == 100.0
