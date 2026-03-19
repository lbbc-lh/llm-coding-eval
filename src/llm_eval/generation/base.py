from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from llm_eval.dataset import BenchmarkTask


@dataclass(slots=True)
class GenerationConfig:
    model_name: str
    temperature: float = 0.2
    top_p: float = 0.95
    max_tokens: int = 512
    num_samples: int = 1
    batch_size: int = 1
    stop: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class GenerationRequest:
    task: BenchmarkTask
    prompt: str


@dataclass(slots=True)
class GenerationSample:
    task_id: str
    model_name: str
    sample_index: int
    code: str
    raw_response: dict[str, Any] = field(default_factory=dict)


class ModelAdapter(ABC):
    @abstractmethod
    def generate_batch(
        self,
        requests: list[GenerationRequest],
        config: GenerationConfig,
    ) -> list[list[GenerationSample]]:
        raise NotImplementedError
