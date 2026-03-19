import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from llm_eval.benchmarks import get_default_registry
from llm_eval.dataset import DatasetLoader
from llm_eval.generation import EchoLocalModelAdapter, GenerationConfig
from llm_eval.harness import TestHarness
from llm_eval.leaderboard import LeaderboardService
from llm_eval.logging import configure_logging
from llm_eval.runner import BenchmarkRunner, RunnerConfig
from llm_eval.sandbox import DockerSandbox, SandboxConfig
from llm_eval.storage import ResultStore
from llm_eval.utils import FileCache


def main() -> None:
    configure_logging("INFO")
    benchmark = get_default_registry().get("humaneval")
    runner = BenchmarkRunner(
        model_adapter=EchoLocalModelAdapter(),
        harness=TestHarness(DockerSandbox(SandboxConfig(use_docker=False, timeout_seconds=5))),
        store=ResultStore(PROJECT_ROOT / "results" / "eval.sqlite"),
        cache=FileCache(PROJECT_ROOT / ".cache"),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )
    experiment_id, metrics = runner.run(
        RunnerConfig(
            dataset_path=str(PROJECT_ROOT / "datasets" / "samples" / "humaneval_style.jsonl"),
            dataset_name="sample_humaneval",
            benchmark_name="humaneval",
            sample_size=None,
            max_workers=2,
            database_path=str(PROJECT_ROOT / "results" / "eval.sqlite"),
        ),
        GenerationConfig(
            model_name="echo-local",
            temperature=0.0,
            top_p=1.0,
            max_tokens=256,
            num_samples=2,
        ),
    )

    print(f"experiment_id={experiment_id}")
    print(metrics)
    print()
    print(LeaderboardService(ResultStore(PROJECT_ROOT / "results" / "eval.sqlite")).render_markdown())


if __name__ == "__main__":
    main()
