from __future__ import annotations

from llm_eval.benchmarks.base import BenchmarkMetadata, BenchmarkPlugin
from llm_eval.dataset import BenchmarkTask


class HumanEvalBenchmark(BenchmarkPlugin):
    metadata = BenchmarkMetadata(
        name="humaneval",
        prompt_version="v1",
        description="HumanEval-style function synthesis benchmark",
        default_dataset_path="datasets/samples/humaneval_style.jsonl",
        runtime_image="python:3.10-slim",
    )

    def build_prompt(self, task: BenchmarkTask) -> str:
        return (
            "You are solving a Python coding benchmark task.\n"
            "Write only valid Python code.\n"
            "Do not include markdown fences or explanations.\n\n"
            f"Task ID: {task.task_id}\n"
            f"Prompt:\n{task.prompt}\n\n"
            f"Entry point: {task.entry_point}\n"
        )


class MBPPBenchmark(BenchmarkPlugin):
    metadata = BenchmarkMetadata(
        name="mbpp",
        prompt_version="v1",
        description="MBPP-style beginner Python programming problems",
        runtime_image="python:3.10-slim",
    )

    def build_prompt(self, task: BenchmarkTask) -> str:
        return (
            "Solve the following MBPP-style Python task.\n"
            "Return only a complete Python function implementation.\n"
            "Do not include tests or explanations.\n\n"
            f"Task ID: {task.task_id}\n"
            f"Problem:\n{task.prompt}\n\n"
            f"Required function name: {task.entry_point}\n"
        )


class EvalPlusBenchmark(BenchmarkPlugin):
    metadata = BenchmarkMetadata(
        name="evalplus",
        prompt_version="v1",
        description="EvalPlus-compatible function benchmark",
        runtime_image="llm-eval-python-numpy:py310",
    )

    def build_prompt(self, task: BenchmarkTask) -> str:
        return (
            "Generate robust Python code for this EvalPlus-style task.\n"
            "The code must satisfy hidden edge-case tests.\n"
            "Return code only.\n\n"
            f"Task ID: {task.task_id}\n"
            f"Problem:\n{task.prompt}\n\n"
            f"Entry point: {task.entry_point}\n"
        )


class SweBenchBenchmark(BenchmarkPlugin):
    metadata = BenchmarkMetadata(
        name="swebench",
        prompt_version="v1",
        description="SWE-bench-style repository repair benchmark scaffold",
        task_type="repository",
        default_dataset_path="datasets/samples/swebench_style.jsonl",
        runtime_image="llm-eval-python-numpy:py310",
    )

    def build_prompt(self, task: BenchmarkTask) -> str:
        repo_files = ", ".join(task.metadata.get("target_files", [])) or "the required repository files"
        return (
            "You are fixing a repository-level software issue.\n"
            "Return JSON only in the form {\"files\": {\"relative/path.py\": \"updated file contents\"}}.\n"
            f"Only include the files you want to modify. Target files: {repo_files}.\n\n"
            f"Task ID: {task.task_id}\n"
            f"Issue:\n{task.prompt}\n"
        )
