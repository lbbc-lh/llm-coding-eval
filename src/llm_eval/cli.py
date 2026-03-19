from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from llm_eval.benchmarks import get_default_registry
from llm_eval.config import AppConfig, ModelSpec, ProviderConfig
from llm_eval.dataset import DatasetLoader, DatasetPreparer
from llm_eval.dashboard import DashboardServer
from llm_eval.generation import GenerationConfig
from llm_eval.harness import RepositoryHarness
from llm_eval.leaderboard import LeaderboardService
from llm_eval.logging import configure_logging
from llm_eval.providers import ProviderFactory
from llm_eval.runner import BenchmarkRunner, MatrixBenchmarkRunner, RunnerConfig
from llm_eval.sandbox import DockerSandbox, SandboxConfig
from llm_eval.storage import ResultStore
from llm_eval.utils import FileCache


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="llm-eval")
    subparsers = parser.add_subparsers(dest="command", required=True)
    benchmark_names = get_default_registry().names()

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--benchmark", choices=benchmark_names, default="humaneval")
    run_parser.add_argument("--dataset")
    run_parser.add_argument("--dataset-name", required=True)
    run_parser.add_argument("--provider", choices=["local", "openai", "vllm", "openai_compatible"], default="local")
    run_parser.add_argument("--model", required=True)
    run_parser.add_argument("--base-url")
    run_parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    run_parser.add_argument("--num-samples", type=int, default=1)
    run_parser.add_argument("--temperature", type=float, default=0.2)
    run_parser.add_argument("--top-p", type=float, default=0.95)
    run_parser.add_argument("--max-tokens", type=int, default=512)
    run_parser.add_argument("--max-workers", type=int, default=4)
    run_parser.add_argument("--sample-size", type=int)
    run_parser.add_argument("--difficulty", action="append", default=[])
    run_parser.add_argument("--tag", action="append", default=[])
    run_parser.add_argument("--task-id", action="append", default=[])
    run_parser.add_argument("--database-path", default="results/eval.sqlite")
    run_parser.add_argument("--cache-dir", default=".cache")
    run_parser.add_argument("--timeout-seconds", type=int, default=20)
    run_parser.add_argument("--docker-image")
    run_parser.add_argument("--no-docker", action="store_true")
    run_parser.add_argument("--log-level", default="INFO")

    matrix_parser = subparsers.add_parser("run-matrix")
    matrix_parser.add_argument("--benchmark", choices=benchmark_names, default="humaneval")
    matrix_parser.add_argument("--dataset")
    matrix_parser.add_argument("--dataset-name", required=True)
    matrix_parser.add_argument("--models-config", required=True)
    matrix_parser.add_argument("--num-samples", type=int, default=1)
    matrix_parser.add_argument("--temperature", type=float, default=0.2)
    matrix_parser.add_argument("--top-p", type=float, default=0.95)
    matrix_parser.add_argument("--max-tokens", type=int, default=512)
    matrix_parser.add_argument("--max-workers", type=int, default=4)
    matrix_parser.add_argument("--sample-size", type=int)
    matrix_parser.add_argument("--difficulty", action="append", default=[])
    matrix_parser.add_argument("--tag", action="append", default=[])
    matrix_parser.add_argument("--task-id", action="append", default=[])
    matrix_parser.add_argument("--database-path", default="results/eval.sqlite")
    matrix_parser.add_argument("--cache-dir", default=".cache")
    matrix_parser.add_argument("--timeout-seconds", type=int, default=20)
    matrix_parser.add_argument("--docker-image")
    matrix_parser.add_argument("--no-docker", action="store_true")
    matrix_parser.add_argument("--log-level", default="INFO")

    leaderboard_parser = subparsers.add_parser("leaderboard")
    leaderboard_parser.add_argument("--database-path", default="results/eval.sqlite")
    leaderboard_parser.add_argument("--log-level", default="INFO")

    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    doctor_parser.add_argument("--log-level", default="INFO")

    prepare_parser = subparsers.add_parser("prepare-dataset")
    prepare_parser.add_argument("--benchmark", choices=benchmark_names, required=True)
    prepare_parser.add_argument("--output", required=True)
    prepare_parser.add_argument("--input")
    prepare_parser.add_argument("--snapshot-root")
    prepare_parser.add_argument("--log-level", default="INFO")

    dashboard_parser = subparsers.add_parser("dashboard")
    dashboard_parser.add_argument("--database-path", default="results/eval.sqlite")
    dashboard_parser.add_argument("--host", default="127.0.0.1")
    dashboard_parser.add_argument("--port", type=int, default=8008)
    dashboard_parser.add_argument("--log-level", default="INFO")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(args.log_level)

    if args.command == "leaderboard":
        print(LeaderboardService(ResultStore(args.database_path)).render_markdown())
        return
    if args.command == "doctor":
        _run_doctor(args.api_key_env)
        return
    if args.command == "prepare-dataset":
        destination = DatasetPreparer().prepare(
            args.benchmark,
            args.output,
            input_path=args.input,
            snapshot_root=args.snapshot_root,
        )
        print(destination)
        return
    if args.command == "dashboard":
        DashboardServer(ResultStore(args.database_path)).serve(args.host, args.port)
        return
    if args.command == "run-matrix":
        _run_matrix(args)
        return

    app_config = AppConfig(log_level=args.log_level, cache_dir=args.cache_dir, database_path=args.database_path)
    provider_config = ProviderConfig(
        provider=args.provider,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
    )
    benchmark_registry = get_default_registry()
    benchmark = benchmark_registry.get(args.benchmark)
    dataset_path = args.dataset or benchmark.metadata.default_dataset_path
    if not dataset_path:
        raise ValueError(f"--dataset is required for benchmark '{args.benchmark}'")
    docker_image = args.docker_image or benchmark.metadata.runtime_image or "python:3.10-slim"

    model_adapter = ProviderFactory().create(provider_config)
    store = ResultStore(app_config.database_path)
    runner = BenchmarkRunner(
        model_adapter=model_adapter,
        harness=_build_harness(args, benchmark, docker_image),
        store=store,
        cache=FileCache(app_config.cache_dir),
        benchmark=benchmark,
        loader=DatasetLoader(seed=42),
    )

    experiment_id, metrics = runner.run(
        RunnerConfig(
            dataset_path=dataset_path,
            dataset_name=args.dataset_name,
            benchmark_name=args.benchmark,
            sample_size=args.sample_size,
            max_workers=args.max_workers,
            cache_dir=args.cache_dir,
            database_path=args.database_path,
            difficulties=set(args.difficulty),
            tags=set(args.tag),
            task_ids=set(args.task_id),
        ),
        GenerationConfig(
            model_name=args.model,
            temperature=args.temperature,
            top_p=args.top_p,
            max_tokens=args.max_tokens,
            num_samples=args.num_samples,
            extra={},
        ),
    )
    print(f"experiment_id={experiment_id}")
    print(metrics)


def _run_matrix(args: argparse.Namespace) -> None:
    app_config = AppConfig(log_level=args.log_level, cache_dir=args.cache_dir, database_path=args.database_path)
    benchmark_registry = get_default_registry()
    benchmark = benchmark_registry.get(args.benchmark)
    dataset_path = args.dataset or benchmark.metadata.default_dataset_path
    if not dataset_path:
        raise ValueError(f"--dataset is required for benchmark '{args.benchmark}'")
    docker_image = args.docker_image or benchmark.metadata.runtime_image or "python:3.10-slim"

    runner = MatrixBenchmarkRunner(
        harness=_build_harness(args, benchmark, docker_image),
        store=ResultStore(app_config.database_path),
        cache=FileCache(app_config.cache_dir),
        benchmark=benchmark,
        provider_factory=ProviderFactory(),
        loader=DatasetLoader(seed=42),
    )
    results = runner.run(
        RunnerConfig(
            dataset_path=dataset_path,
            dataset_name=args.dataset_name,
            benchmark_name=args.benchmark,
            sample_size=args.sample_size,
            max_workers=args.max_workers,
            cache_dir=args.cache_dir,
            database_path=args.database_path,
            difficulties=set(args.difficulty),
            tags=set(args.tag),
            task_ids=set(args.task_id),
        ),
        GenerationConfig(
            model_name="matrix-placeholder",
            temperature=args.temperature,
            top_p=args.top_p,
            max_tokens=args.max_tokens,
            num_samples=args.num_samples,
            extra={},
        ),
        _load_model_specs(args.models_config),
    )
    for result in results:
        print(f"model_id={result.model_id} experiment_id={result.experiment_id} pass@1={result.metrics.pass_at_1:.3f}")


def _load_model_specs(path: str) -> list[ModelSpec]:
    payload = json.loads(Path(path).read_text())
    if not isinstance(payload, list) or not payload:
        raise ValueError("--models-config must point to a non-empty JSON array")
    return [ModelSpec.from_dict(item) for item in payload]


def _build_harness(args: argparse.Namespace, benchmark, docker_image: str):
    if benchmark.metadata.task_type == "repository":
        return RepositoryHarness()
    return DockerSandboxRunner(
        SandboxConfig(
            image=docker_image,
            timeout_seconds=args.timeout_seconds,
            use_docker=not args.no_docker,
        )
    )


class DockerSandboxRunner:
    def __init__(self, sandbox_config: SandboxConfig) -> None:
        from llm_eval.harness import TestHarness

        self._harness = TestHarness(DockerSandbox(sandbox_config))

    def evaluate(self, task, sample):
        return self._harness.evaluate(task, sample)


def _run_doctor(api_key_env: str) -> None:
    checks = {
        "openai_api_key_visible": bool(os.environ.get(api_key_env)),
        "openai_base_url_visible": bool(os.environ.get("OPENAI_BASE_URL")),
        "docker_cli_available": _command_ok(["docker", "--version"]),
        "python_cli_available": _command_ok(["python3", "--version"]),
    }
    for key, value in checks.items():
        print(f"{key}={value}")


def _command_ok(command: list[str]) -> bool:
    try:
        subprocess.run(command, capture_output=True, text=True, timeout=5, check=True)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    main()
