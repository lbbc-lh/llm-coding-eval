from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from llm_eval.dataset import BenchmarkTask


@dataclass(frozen=True, slots=True)
class BenchmarkMetadata:
    name: str
    prompt_version: str
    description: str
    task_type: str = "function"
    default_dataset_path: str | None = None
    runtime_image: str | None = None


class BenchmarkPlugin(ABC):
    metadata: BenchmarkMetadata

    @abstractmethod
    def build_prompt(self, task: BenchmarkTask) -> str:
        raise NotImplementedError

    def cache_namespace(self) -> str:
        return f"{self.metadata.name}:{self.metadata.prompt_version}"
