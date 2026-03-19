import sqlite3
from pathlib import Path

from llm_eval.benchmarks import get_default_registry
from llm_eval.config import ModelSpec
from llm_eval.dataset import DatasetLoader
from llm_eval.generation import EchoLocalModelAdapter, GenerationConfig
from llm_eval.harness import RepositoryHarness, RepositoryPatch, TestHarness
from llm_eval.providers import ProviderFactory
from llm_eval.runner import BenchmarkRunner, MatrixBenchmarkRunner, RunnerConfig
from llm_eval.sandbox import DockerSandbox, SandboxConfig
from llm_eval.storage import ResultStore
from llm_eval.utils import FileCache


def test_runner_end_to_end(tmp_path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    benchmark = get_default_registry().get("humaneval")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=TestHarness(DockerSandbox(SandboxConfig(use_docker=False, timeout_seconds=5))),
        store=ResultStore(tmp_path / "eval.sqlite"),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    _, metrics = runner.run(
        RunnerConfig(
            dataset_path=str(project_root / "datasets" / "samples" / "humaneval_style.jsonl"),
            dataset_name="sample",
            benchmark_name="humaneval",
            max_workers=2,
        ),
        GenerationConfig(model_name="echo-local", num_samples=2),
    )

    assert metrics.total_tasks == 2
    assert metrics.pass_at_1 == 0.5
    assert metrics.test_success_rate == 0.5


def test_runner_rejects_repository_benchmarks(tmp_path) -> None:
    benchmark = get_default_registry().get("swebench")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=TestHarness(DockerSandbox(SandboxConfig(use_docker=False, timeout_seconds=5))),
        store=ResultStore(tmp_path / "eval.sqlite"),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    try:
        runner.run(
            RunnerConfig(
                dataset_path=str(tmp_path / "missing.jsonl"),
                dataset_name="sample",
                benchmark_name="swebench",
            ),
            GenerationConfig(model_name="echo-local"),
        )
    except NotImplementedError as exc:
        assert "repository-level harness" in str(exc)
    else:
        raise AssertionError("Expected repository benchmark to be rejected")


def test_matrix_runner_runs_multiple_models(tmp_path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    benchmark = get_default_registry().get("humaneval")
    database_path = tmp_path / "eval.sqlite"
    matrix_runner = MatrixBenchmarkRunner(
        harness=TestHarness(DockerSandbox(SandboxConfig(use_docker=False, timeout_seconds=5))),
        store=ResultStore(database_path),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        provider_factory=ProviderFactory(),
        loader=DatasetLoader(seed=42),
    )

    results = matrix_runner.run(
        RunnerConfig(
            dataset_path=str(project_root / "datasets" / "samples" / "humaneval_style.jsonl"),
            dataset_name="sample",
            benchmark_name="humaneval",
            max_workers=2,
        ),
        GenerationConfig(model_name="placeholder", num_samples=1),
        [
            ModelSpec(model_id="local-a", provider="local", model_name="echo-local-a"),
            ModelSpec(model_id="local-b", provider="local", model_name="echo-local-b"),
        ],
    )

    assert [item.model_id for item in results] == ["local-a", "local-b"]
    with sqlite3.connect(database_path) as conn:
        experiment_count = conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
    assert experiment_count == 2


def test_repository_runner_end_to_end(tmp_path) -> None:
    dataset_path = tmp_path / "swebench_sample.jsonl"
    dataset_path.write_text(
        '{"task_id":"repo-add","prompt":"Fix add() so it returns a sum.","reference_solution":"{\\"files\\": {\\"math_utils.py\\": \\"def add(a, b):\\\\n    return a + b\\\\n\\"}}","test_code":"","difficulty":"medium","metadata":{"repo_files":{"math_utils.py":"def add(a, b):\\n    return a - b\\n"},"target_files":["math_utils.py"],"test_command":["python3","-c","from math_utils import add; assert add(1, 2) == 3"]}}\n'
    )
    benchmark = get_default_registry().get("swebench")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=RepositoryHarness(),
        store=ResultStore(tmp_path / "repo.sqlite"),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    _, metrics = runner.run(
        RunnerConfig(
            dataset_path=str(dataset_path),
            dataset_name="repo-sample",
            benchmark_name="swebench",
        ),
        GenerationConfig(model_name="echo-local", num_samples=1),
    )

    assert metrics.total_tasks == 1
    assert metrics.pass_at_1 == 1.0


def test_repository_patch_accepts_unified_diff() -> None:
    patch = RepositoryPatch.from_model_output(
        "--- a/math_utils.py\n+++ b/math_utils.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return a - b\n+    return a + b\n",
        ["math_utils.py"],
    )
    assert patch.unified_diff is not None
    assert patch.files == {}


def test_repository_runner_accepts_unified_diff_reference_solution(tmp_path) -> None:
    dataset_path = tmp_path / "swebench_diff.jsonl"
    dataset_path.write_text(
        '{"task_id":"repo-add-diff","prompt":"Fix add() so it returns a sum.","reference_solution":"--- a/math_utils.py\\n+++ b/math_utils.py\\n@@ -1,2 +1,2 @@\\n def add(a, b):\\n-    return a - b\\n+    return a + b\\n","test_code":"","difficulty":"medium","metadata":{"repo_files":{"math_utils.py":"def add(a, b):\\n    return a - b\\n"},"target_files":["math_utils.py"],"test_command":["python3","-c","from math_utils import add; assert add(1, 2) == 3"]}}\n'
    )
    benchmark = get_default_registry().get("swebench")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=RepositoryHarness(),
        store=ResultStore(tmp_path / "repo-diff.sqlite"),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    _, metrics = runner.run(
        RunnerConfig(
            dataset_path=str(dataset_path),
            dataset_name="repo-diff-sample",
            benchmark_name="swebench",
        ),
        GenerationConfig(model_name="echo-local", num_samples=1),
    )

    assert metrics.total_tasks == 1
    assert metrics.pass_at_1 == 1.0


def test_repository_runner_supports_snapshot_path_and_test_patch(tmp_path) -> None:
    snapshot = tmp_path / "sympy__sympy-12345"
    snapshot.mkdir()
    (snapshot / "math_utils.py").write_text("def add(a, b):\n    return a - b\n")
    dataset_path = tmp_path / "swebench_snapshot.jsonl"
    dataset_path.write_text(
        '{"task_id":"sympy__sympy-12345","prompt":"Fix add() so it returns a sum.","reference_solution":"--- a/math_utils.py\\n+++ b/math_utils.py\\n@@ -1,2 +1,2 @@\\n def add(a, b):\\n-    return a - b\\n+    return a + b\\n","test_code":"","difficulty":"medium","metadata":{"snapshot_path":"'
        + str(snapshot)
        + '","test_patch":"--- /dev/null\\n+++ b/test_math.py\\n@@ -0,0 +1,4 @@\\n+from math_utils import add\\n+\\n+def main():\\n+    assert add(1, 2) == 3\\n","pre_test_commands":[["python3","-c","from pathlib import Path; Path(\'sentinel.txt\').write_text(\'ok\')"]],"test_command":["python3","-c","from test_math import main; main(); from pathlib import Path; assert Path(\'sentinel.txt\').read_text() == \'ok\'"],"target_files":["math_utils.py"]}}\n'
    )
    benchmark = get_default_registry().get("swebench")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=RepositoryHarness(),
        store=ResultStore(tmp_path / "repo-snapshot.sqlite"),
        cache=FileCache(tmp_path / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    _, metrics = runner.run(
        RunnerConfig(
            dataset_path=str(dataset_path),
            dataset_name="repo-snapshot-sample",
            benchmark_name="swebench",
        ),
        GenerationConfig(model_name="echo-local", num_samples=1),
    )

    assert metrics.total_tasks == 1
    assert metrics.pass_at_1 == 1.0
