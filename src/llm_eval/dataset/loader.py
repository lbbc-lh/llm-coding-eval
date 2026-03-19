from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from .schema import BenchmarkTask


@dataclass(slots=True)
class DatasetFilter:
    difficulties: set[str] = field(default_factory=set)
    tags: set[str] = field(default_factory=set)
    task_ids: set[str] = field(default_factory=set)

    def matches(self, task: BenchmarkTask) -> bool:
        if self.difficulties and task.difficulty not in self.difficulties:
            return False
        if self.tags and not self.tags.intersection(task.tags):
            return False
        if self.task_ids and task.task_id not in self.task_ids:
            return False
        return True


class DatasetLoader:
    def __init__(self, seed: int = 0) -> None:
        self._random = random.Random(seed)

    def load(self, path: str | Path, dataset_filter: DatasetFilter | None = None) -> list[BenchmarkTask]:
        file_path = Path(path)
        if file_path.suffix == ".json":
            payload = json.loads(file_path.read_text())
            items = payload if isinstance(payload, list) else payload["tasks"]
        elif file_path.suffix == ".jsonl":
            items = [json.loads(line) for line in file_path.read_text().splitlines() if line.strip()]
        else:
            raise ValueError(f"Unsupported dataset format: {file_path.suffix}")

        tasks = [BenchmarkTask.from_dict(item) for item in items]
        if dataset_filter is not None:
            tasks = [task for task in tasks if dataset_filter.matches(task)]
        return tasks

    def sample(self, tasks: list[BenchmarkTask], sample_size: int | None = None) -> list[BenchmarkTask]:
        if sample_size is None or sample_size >= len(tasks):
            return list(tasks)
        return self._random.sample(tasks, sample_size)
