from __future__ import annotations

import gzip
import json
import re
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .schema import BenchmarkTask


@dataclass(frozen=True, slots=True)
class DatasetSource:
    benchmark_name: str
    source_name: str
    url: str
    format: str
    description: str


DATASET_SOURCES: dict[str, DatasetSource] = {
    "humaneval": DatasetSource(
        benchmark_name="humaneval",
        source_name="openai/human-eval",
        url="https://raw.githubusercontent.com/openai/human-eval/master/data/HumanEval.jsonl.gz",
        format="jsonl.gz",
        description="Official HumanEval dataset published by OpenAI.",
    ),
    "mbpp": DatasetSource(
        benchmark_name="mbpp",
        source_name="google-research/google-research",
        url="https://raw.githubusercontent.com/google-research/google-research/refs/heads/master/mbpp/mbpp.jsonl",
        format="jsonl",
        description="Original MBPP dataset released in google-research/mbpp.",
    ),
    "evalplus": DatasetSource(
        benchmark_name="evalplus",
        source_name="evalplus/humanevalplus_release",
        url="https://github.com/evalplus/humanevalplus_release/raw/main/HumanEvalPlus-OriginFmt.jsonl.gz",
        format="jsonl.gz",
        description="HumanEval+ release in original HumanEval-compatible format.",
    ),
}


class DatasetPreparer:
    def prepare(
        self,
        benchmark_name: str,
        output_path: str | Path,
        *,
        input_path: str | Path | None = None,
        snapshot_root: str | Path | None = None,
    ) -> Path:
        if benchmark_name == "swebench":
            if input_path is None:
                raise ValueError("SWE-bench preparation requires --input with official-style records.")
            raw_items = self._load_local_items(input_path)
            tasks = [self._convert_swebench(item, snapshot_root) for item in raw_items]
        else:
            if benchmark_name not in DATASET_SOURCES:
                raise ValueError(f"Unsupported benchmark for dataset preparation: {benchmark_name}")
            source = DATASET_SOURCES[benchmark_name]
            raw_items = self._download_items(source)
            tasks = self._convert_items(benchmark_name, raw_items, source)

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(json.dumps(task.to_dict(), sort_keys=True) for task in tasks) + "\n")
        return destination

    def available_sources(self) -> list[DatasetSource]:
        return [DATASET_SOURCES[name] for name in sorted(DATASET_SOURCES)]

    def _download_items(self, source: DatasetSource) -> list[dict[str, Any]]:
        try:
            with urllib.request.urlopen(source.url, timeout=120) as response:
                raw = response.read()
        except Exception:
            raw = subprocess.run(
                ["curl", "--fail", "--location", "--silent", "--show-error", source.url],
                capture_output=True,
                check=True,
            ).stdout
        if source.format == "jsonl.gz":
            text = gzip.decompress(raw).decode("utf-8")
        else:
            text = raw.decode("utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def _load_local_items(self, path: str | Path) -> list[dict[str, Any]]:
        file_path = Path(path)
        if file_path.suffix == ".json":
            payload = json.loads(file_path.read_text())
            return payload if isinstance(payload, list) else payload["tasks"]
        if file_path.suffix == ".jsonl":
            return [json.loads(line) for line in file_path.read_text().splitlines() if line.strip()]
        raise ValueError(f"Unsupported dataset format: {file_path.suffix}")

    def _convert_items(
        self,
        benchmark_name: str,
        items: list[dict[str, Any]],
        source: DatasetSource,
    ) -> list[BenchmarkTask]:
        if benchmark_name in {"humaneval", "evalplus"}:
            return [self._convert_humaneval_like(item, benchmark_name, source) for item in items]
        if benchmark_name == "mbpp":
            return [self._convert_mbpp(item, source) for item in items if 11 <= int(item["task_id"]) <= 510]
        raise ValueError(f"Unsupported benchmark conversion: {benchmark_name}")

    def _convert_swebench(
        self,
        item: dict[str, Any],
        snapshot_root: str | Path | None,
    ) -> BenchmarkTask:
        task_id = item.get("instance_id") or item.get("task_id")
        if not task_id:
            raise ValueError("SWE-bench item must include instance_id or task_id")
        problem_statement = item.get("problem_statement") or item.get("prompt")
        if not problem_statement:
            raise ValueError("SWE-bench item must include problem_statement or prompt")
        patch = item.get("patch") or item.get("reference_solution")
        if not patch:
            raise ValueError("SWE-bench item must include patch or reference_solution")
        metadata = dict(item.get("metadata", {}))
        if "test_command" not in metadata and item.get("test_command"):
            metadata["test_command"] = item["test_command"]
        if "target_files" not in metadata:
            metadata["target_files"] = _extract_patch_paths(patch)
        if item.get("test_patch") and "test_patch" not in metadata:
            metadata["test_patch"] = item["test_patch"]
        if item.get("repo") and "repo" not in metadata:
            metadata["repo"] = item["repo"]
        if item.get("base_commit") and "base_commit" not in metadata:
            metadata["base_commit"] = item["base_commit"]
        if item.get("instance_id") and "instance_id" not in metadata:
            metadata["instance_id"] = item["instance_id"]
        if snapshot_root is not None and "snapshot_path" not in metadata:
            metadata["snapshot_path"] = str(Path(snapshot_root) / str(task_id))

        return BenchmarkTask(
            task_id=str(task_id),
            prompt=str(problem_statement),
            reference_solution=str(patch),
            test_code="",
            difficulty=str(item.get("difficulty", "unknown")),
            tags=list(item.get("tags", ["repository", "swebench"])),
            entry_point="solve",
            language="python",
            metadata=metadata,
        )

    def _convert_humaneval_like(
        self,
        item: dict[str, Any],
        benchmark_name: str,
        source: DatasetSource,
    ) -> BenchmarkTask:
        entry_point = item["entry_point"]
        reference_solution = f"{item['prompt']}{item['canonical_solution']}"
        test_snippet = item["test"]
        test_code = (
            "def run_tests(module):\n"
            "    namespace = {}\n"
            "    namespace.update(module.__dict__)\n"
            f"    exec({test_snippet!r}, namespace, namespace)\n"
            f"    namespace['check'](getattr(module, {entry_point!r}))\n"
        )
        return BenchmarkTask(
            task_id=item["task_id"],
            prompt=item["prompt"],
            reference_solution=reference_solution,
            test_code=test_code,
            difficulty="unknown",
            tags=[],
            entry_point=entry_point,
            language="python",
            metadata={
                "benchmark": benchmark_name,
                "source_name": source.source_name,
                "source_url": source.url,
            },
        )

    def _convert_mbpp(self, item: dict[str, Any], source: DatasetSource) -> BenchmarkTask:
        reference_solution = item["code"]
        entry_point = item.get("function_name") or _extract_entry_point(reference_solution)
        test_setup_code = item.get("test_setup_code", "")
        tests = list(item.get("test_list", []))
        challenge_tests = list(item.get("challenge_test_list", []))
        all_tests = tests + challenge_tests
        test_code = (
            "def run_tests(module):\n"
            "    namespace = {}\n"
            "    namespace.update(module.__dict__)\n"
            f"    setup_code = {test_setup_code!r}\n"
            "    if setup_code.strip():\n"
            "        exec(setup_code, namespace, namespace)\n"
            f"    for snippet in {all_tests!r}:\n"
            "        exec(snippet, namespace, namespace)\n"
        )
        return BenchmarkTask(
            task_id=f"mbpp_{item['task_id']}",
            prompt=item["text"],
            reference_solution=reference_solution,
            test_code=test_code,
            difficulty="easy",
            tags=["mbpp"],
            entry_point=entry_point,
            language="python",
            metadata={
                "benchmark": "mbpp",
                "source_name": source.source_name,
                "source_url": source.url,
                "original_task_id": item["task_id"],
            },
        )


def _extract_entry_point(code: str) -> str:
    match = re.search(r"def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", code)
    if not match:
        raise ValueError("Unable to infer entry point from MBPP code.")
    return match.group(1)


def _extract_patch_paths(patch: str) -> list[str]:
    paths: list[str] = []
    for line in patch.splitlines():
        if line.startswith("+++ "):
            raw_path = line[4:].strip()
            if raw_path == "/dev/null":
                continue
            if raw_path.startswith("b/"):
                raw_path = raw_path[2:]
            paths.append(raw_path)
    return paths
