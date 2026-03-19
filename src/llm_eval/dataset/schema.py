from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class TaskExample:
    input: dict[str, Any]
    output: Any


@dataclass(slots=True)
class RepositoryTaskSpec:
    repo_files: dict[str, str]
    test_command: list[str]
    target_files: list[str] = field(default_factory=list)
    timeout_seconds: int = 20
    snapshot_path: str | None = None
    test_patch: str | None = None
    install_command: list[str] = field(default_factory=list)
    pre_test_commands: list[list[str]] = field(default_factory=list)

    @classmethod
    def from_metadata(cls, metadata: dict[str, Any]) -> "RepositoryTaskSpec":
        raw_command = metadata.get("test_command", [])
        if isinstance(raw_command, str):
            test_command = shlex.split(raw_command)
        else:
            test_command = [str(item) for item in raw_command]
        raw_install_command = metadata.get("install_command", [])
        if isinstance(raw_install_command, str):
            install_command = shlex.split(raw_install_command)
        else:
            install_command = [str(item) for item in raw_install_command]
        pre_test_commands: list[list[str]] = []
        for command in metadata.get("pre_test_commands", []):
            if isinstance(command, str):
                pre_test_commands.append(shlex.split(command))
            else:
                pre_test_commands.append([str(item) for item in command])
        return cls(
            repo_files={str(path): str(content) for path, content in metadata.get("repo_files", {}).items()},
            test_command=test_command,
            target_files=[str(path) for path in metadata.get("target_files", [])],
            timeout_seconds=int(metadata.get("timeout_seconds", 20)),
            snapshot_path=str(metadata["snapshot_path"]) if metadata.get("snapshot_path") else None,
            test_patch=str(metadata["test_patch"]) if metadata.get("test_patch") else None,
            install_command=install_command,
            pre_test_commands=pre_test_commands,
        )

    def validate(self) -> None:
        if not self.repo_files and not self.snapshot_path:
            raise ValueError("repository task metadata must include repo_files or snapshot_path")
        if not self.test_command:
            raise ValueError("repository task metadata must include test_command")
        for relative_path in self.repo_files:
            _validate_relative_path(relative_path)
        for relative_path in self.target_files:
            _validate_relative_path(relative_path)
        if self.snapshot_path and not Path(self.snapshot_path).exists():
            raise ValueError(f"snapshot_path does not exist: {self.snapshot_path}")


@dataclass(slots=True)
class BenchmarkTask:
    task_id: str
    prompt: str
    reference_solution: str
    test_code: str
    difficulty: str
    tags: list[str] = field(default_factory=list)
    examples: list[TaskExample] = field(default_factory=list)
    entry_point: str = "solve"
    language: str = "python"
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "BenchmarkTask":
        examples = [
            TaskExample(input=item.get("input", {}), output=item.get("output"))
            for item in payload.get("tests", [])
        ]
        return cls(
            task_id=payload["task_id"],
            prompt=payload["prompt"],
            reference_solution=payload["reference_solution"],
            test_code=payload.get("test_code", ""),
            difficulty=payload.get("difficulty", "unknown"),
            tags=list(payload.get("tags", [])),
            examples=examples,
            entry_point=payload.get("entry_point", "solve"),
            language=payload.get("language", "python"),
            metadata=dict(payload.get("metadata", {})),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "prompt": self.prompt,
            "reference_solution": self.reference_solution,
            "test_code": self.test_code,
            "tests": [{"input": ex.input, "output": ex.output} for ex in self.examples],
            "difficulty": self.difficulty,
            "tags": self.tags,
            "entry_point": self.entry_point,
            "language": self.language,
            "metadata": self.metadata,
        }

    def repository_spec(self) -> RepositoryTaskSpec:
        spec = RepositoryTaskSpec.from_metadata(self.metadata)
        spec.validate()
        return spec


def _validate_relative_path(relative_path: str) -> None:
    candidate = Path(relative_path)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"invalid repository path: {relative_path}")
