from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from math import ceil
from typing import Protocol

from llm_eval.benchmarks import BenchmarkPlugin
from llm_eval.config import ModelSpec
from llm_eval.dataset import BenchmarkTask, DatasetFilter, DatasetLoader
from llm_eval.generation import GenerationConfig, GenerationRequest, ModelAdapter
from llm_eval.harness import ExecutionRecord
from llm_eval.logging import get_logger
from llm_eval.metrics import MetricsSummary
from llm_eval.providers import ProviderFactory
from llm_eval.storage import ResultStore
from llm_eval.utils import FileCache


class EvaluationHarness(Protocol):
    def evaluate(self, task: BenchmarkTask, sample) -> ExecutionRecord:
        ...


@dataclass(slots=True)
class RunnerConfig:
    dataset_path: str
    dataset_name: str
    benchmark_name: str = "humaneval"
    sample_size: int | None = None
    max_workers: int = 4
    retries: int = 1
    cache_dir: str = ".cache"
    database_path: str = "results/eval.sqlite"
    difficulties: set[str] | None = None
    tags: set[str] | None = None
    task_ids: set[str] | None = None


@dataclass(slots=True)
class MatrixRunResult:
    model_id: str
    experiment_id: str
    metrics: MetricsSummary


class BenchmarkRunner:
    def __init__(
        self,
        model_adapter: ModelAdapter,
        harness: EvaluationHarness,
        store: ResultStore,
        cache: FileCache,
        benchmark: BenchmarkPlugin,
        loader: DatasetLoader | None = None,
    ) -> None:
        self._model_adapter = model_adapter
        self._harness = harness
        self._store = store
        self._cache = cache
        self._benchmark = benchmark
        self._loader = loader or DatasetLoader()
        self._logger = get_logger(__name__)

    def run(self, runner_config: RunnerConfig, generation_config: GenerationConfig) -> tuple[str, MetricsSummary]:
        supported_task_type = getattr(self._harness, "supported_task_type", "function")
        if self._benchmark.metadata.task_type != supported_task_type:
            raise NotImplementedError(
                f"Benchmark '{self._benchmark.metadata.name}' requires a {self._benchmark.metadata.task_type}-level harness. "
                f"Current runner is configured for {supported_task_type}-level benchmarks."
            )
        self._retries = max(1, runner_config.retries)
        tasks = self._load_tasks(runner_config)
        self._logger.info(
            "starting benchmark run",
            extra={
                "event": "benchmark_run_started",
                "fields": {
                    "benchmark_name": runner_config.benchmark_name,
                    "dataset_name": runner_config.dataset_name,
                    "task_count": len(tasks),
                    "model_name": generation_config.model_name,
                },
            },
        )
        experiment = self._store.create_experiment(
            model_name=generation_config.model_name,
            dataset_name=runner_config.dataset_name,
            config={**asdict(runner_config), **asdict(generation_config)},
            total_tasks_expected=len(tasks),
            total_samples_expected=len(tasks) * generation_config.num_samples,
        )
        try:
            requests = [GenerationRequest(task=task, prompt=self._build_prompt(task)) for task in tasks]
            records = self._run_incremental(
                experiment.experiment_id,
                requests,
                generation_config,
                runner_config.max_workers,
            )

            metrics = MetricsSummary.from_records(
                model_name=generation_config.model_name,
                records=records,
                samples_per_task=generation_config.num_samples,
            )
            self._store.save_metrics(experiment.experiment_id, metrics)
            self._store.update_experiment_status(experiment.experiment_id, "completed")
            self._logger.info(
                "benchmark run completed",
                extra={
                    "event": "benchmark_run_completed",
                    "fields": {
                        "experiment_id": experiment.experiment_id,
                        "pass_at_1": metrics.pass_at_1,
                        "pass_at_5": metrics.pass_at_5,
                    },
                },
            )
            return experiment.experiment_id, metrics
        except Exception:
            self._store.update_experiment_status(experiment.experiment_id, "failed")
            raise

    def _load_tasks(self, runner_config: RunnerConfig) -> list[BenchmarkTask]:
        dataset_filter = DatasetFilter(
            difficulties=runner_config.difficulties or set(),
            tags=runner_config.tags or set(),
            task_ids=runner_config.task_ids or set(),
        )
        tasks = self._loader.load(runner_config.dataset_path, dataset_filter=dataset_filter)
        return self._loader.sample(tasks, runner_config.sample_size)

    def _build_prompt(self, task: BenchmarkTask) -> str:
        return self._benchmark.build_prompt(task)

    def _run_incremental(
        self,
        experiment_id: str,
        requests: list[GenerationRequest],
        generation_config: GenerationConfig,
        max_workers: int,
    ) -> list[ExecutionRecord]:
        total_samples = len(requests) * generation_config.num_samples
        completed_samples = 0
        records: list[ExecutionRecord] = []
        batch_size = max(1, generation_config.batch_size)
        total_batches = ceil(len(requests) / batch_size)

        for batch_index, start in enumerate(range(0, len(requests), batch_size), start=1):
            batch_requests = requests[start : start + batch_size]
            generated_batches = self._get_or_generate_batch(batch_requests, generation_config)
            batch_records = self._evaluate_parallel(
                [request.task for request in batch_requests],
                generated_batches,
                max_workers,
            )
            for record in batch_records:
                self._store.save_result(experiment_id, record)
                records.append(record)
                completed_samples += 1
                self._store.update_experiment_progress(experiment_id, completed_samples)
            self._logger.info(
                "benchmark progress updated",
                extra={
                    "event": "benchmark_run_progress",
                    "fields": {
                        "experiment_id": experiment_id,
                        "batch_index": batch_index,
                        "total_batches": total_batches,
                        "completed_samples": completed_samples,
                        "total_samples": total_samples,
                        "progress": round(completed_samples / total_samples, 4) if total_samples else 1.0,
                    },
                },
            )
        return records

    def _get_or_generate_batch(
        self,
        requests: list[GenerationRequest],
        generation_config: GenerationConfig,
    ) -> list[list[dict]]:
        uncached_requests: list[GenerationRequest] = []
        outputs: dict[str, list[dict]] = {}
        for request in requests:
            key = self._cache_key(request.task.task_id, generation_config)
            cached = self._cache.get(key)
            if cached is None:
                uncached_requests.append(request)
            else:
                outputs[request.task.task_id] = cached

        if uncached_requests:
            self._logger.info(
                "generating uncached tasks",
                extra={
                    "event": "generation_requested",
                    "fields": {"count": len(uncached_requests), "model_name": generation_config.model_name},
                },
            )
            fresh_outputs = self._model_adapter.generate_batch(uncached_requests, generation_config)
            for request, samples in zip(uncached_requests, fresh_outputs, strict=True):
                serialized = [asdict(sample) for sample in samples]
                key = self._cache_key(request.task.task_id, generation_config)
                self._cache.set(key, serialized)
                outputs[request.task.task_id] = serialized

        return [outputs[request.task.task_id] for request in requests]

    def _cache_key(self, task_id: str, generation_config: GenerationConfig) -> dict[str, object]:
        return {
            "task_id": task_id,
            "benchmark": self._benchmark.metadata.name,
            "prompt_version": self._benchmark.metadata.prompt_version,
            "model_name": generation_config.model_name,
            "temperature": generation_config.temperature,
            "top_p": generation_config.top_p,
            "max_tokens": generation_config.max_tokens,
            "num_samples": generation_config.num_samples,
            "extra": generation_config.extra,
        }

    def _evaluate_parallel(
        self,
        tasks: list[BenchmarkTask],
        generated_batches: list[list[dict]],
        max_workers: int,
    ) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        futures = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for task, batch in zip(tasks, generated_batches, strict=True):
                for sample in batch:
                    futures.append(executor.submit(self._evaluate_one, task, sample))
            for future in as_completed(futures):
                records.append(future.result())
        records.sort(key=lambda item: (item.task_id, item.sample_index))
        return records

    def _evaluate_one(self, task: BenchmarkTask, sample_payload: dict) -> ExecutionRecord:
        from llm_eval.generation import GenerationSample

        sample = GenerationSample(**sample_payload)
        return self._run_with_retries(task, sample)

    def _run_with_retries(self, task: BenchmarkTask, sample) -> ExecutionRecord:
        last_error: ExecutionRecord | None = None
        for _ in range(self._retries):
            record = self._harness.evaluate(task, sample)
            last_error = record
            if record.result != "runtime_error":
                return record
        assert last_error is not None
        return last_error


class MatrixBenchmarkRunner:
    def __init__(
        self,
        harness: EvaluationHarness,
        store: ResultStore,
        cache: FileCache,
        benchmark: BenchmarkPlugin,
        provider_factory: ProviderFactory | None = None,
        loader: DatasetLoader | None = None,
    ) -> None:
        self._harness = harness
        self._store = store
        self._cache = cache
        self._benchmark = benchmark
        self._provider_factory = provider_factory or ProviderFactory()
        self._loader = loader

    def run(
        self,
        runner_config: RunnerConfig,
        generation_config: GenerationConfig,
        model_specs: list[ModelSpec],
    ) -> list[MatrixRunResult]:
        results: list[MatrixRunResult] = []
        for model_spec in model_specs:
            model_generation_config = GenerationConfig(
                model_name=model_spec.model_name,
                temperature=generation_config.temperature,
                top_p=generation_config.top_p,
                max_tokens=generation_config.max_tokens,
                num_samples=generation_config.num_samples,
                batch_size=generation_config.batch_size,
                stop=list(generation_config.stop),
                extra={"model_id": model_spec.model_id, **generation_config.extra},
            )
            runner = BenchmarkRunner(
                model_adapter=self._provider_factory.create_for_model(model_spec),
                harness=self._harness,
                store=self._store,
                cache=self._cache,
                benchmark=self._benchmark,
                loader=self._loader,
            )
            experiment_id, metrics = runner.run(runner_config, model_generation_config)
            results.append(MatrixRunResult(model_id=model_spec.model_id, experiment_id=experiment_id, metrics=metrics))
        return results
