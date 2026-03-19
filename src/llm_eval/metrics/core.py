from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from llm_eval.harness import ExecutionOutcome, ExecutionRecord


def pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased pass@k estimator from the HumanEval paper."""
    if n <= 0:
        return 0.0
    if n - c < k:
        return 1.0
    numerator = math.comb(n - c, k)
    denominator = math.comb(n, k)
    return 1.0 - (numerator / denominator)


def _rate(records: Iterable[ExecutionRecord], outcome: str) -> float:
    items = list(records)
    if not items:
        return 0.0
    matches = sum(1 for record in items if record.result == outcome)
    return matches / len(items)


def compile_error_rate(records: Iterable[ExecutionRecord]) -> float:
    return _rate(records, ExecutionOutcome.COMPILE_ERROR)


def runtime_error_rate(records: Iterable[ExecutionRecord]) -> float:
    return _rate(records, ExecutionOutcome.RUNTIME_ERROR)


def timeout_rate(records: Iterable[ExecutionRecord]) -> float:
    return _rate(records, ExecutionOutcome.TIMEOUT)


def test_success_rate(records: Iterable[ExecutionRecord]) -> float:
    return _rate(records, ExecutionOutcome.PASSED)


@dataclass(slots=True)
class MetricsSummary:
    model_name: str
    total_tasks: int
    total_samples: int
    pass_at_1: float
    pass_at_5: float
    average_runtime: float
    error_rate: float
    compile_error_rate: float
    runtime_error_rate: float
    timeout_rate: float
    test_success_rate: float

    @classmethod
    def from_records(cls, model_name: str, records: list[ExecutionRecord], samples_per_task: int) -> "MetricsSummary":
        grouped: dict[str, list[ExecutionRecord]] = {}
        for record in records:
            grouped.setdefault(record.task_id, []).append(record)

        pass1_scores = []
        pass5_scores = []
        for task_records in grouped.values():
            n = len(task_records)
            c = sum(1 for record in task_records if record.result == ExecutionOutcome.PASSED)
            pass1_scores.append(pass_at_k(n, c, 1))
            pass5_scores.append(pass_at_k(n, c, min(5, samples_per_task)))

        return cls(
            model_name=model_name,
            total_tasks=len(grouped),
            total_samples=len(records),
            pass_at_1=sum(pass1_scores) / len(pass1_scores) if pass1_scores else 0.0,
            pass_at_5=sum(pass5_scores) / len(pass5_scores) if pass5_scores else 0.0,
            average_runtime=sum(record.runtime_seconds for record in records) / len(records) if records else 0.0,
            error_rate=sum(1 for record in records if record.result != ExecutionOutcome.PASSED) / len(records) if records else 0.0,
            compile_error_rate=compile_error_rate(records),
            runtime_error_rate=runtime_error_rate(records),
            timeout_rate=timeout_rate(records),
            test_success_rate=test_success_rate(records),
        )
