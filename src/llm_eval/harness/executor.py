from __future__ import annotations

import json
from dataclasses import dataclass, field

from llm_eval.dataset import BenchmarkTask
from llm_eval.generation import GenerationSample
from llm_eval.sandbox import DockerSandbox


class ExecutionOutcome:
    PASSED = "passed"
    COMPILE_ERROR = "compile_error"
    RUNTIME_ERROR = "runtime_error"
    TIMEOUT = "timeout"
    WRONG_ANSWER = "wrong_answer"


@dataclass(slots=True)
class ExecutionRecord:
    task_id: str
    model_name: str
    sample_index: int
    generated_code: str
    result: str
    runtime_seconds: float
    error_type: str | None = None
    stdout: str = ""
    stderr: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


class TestHarness:
    __test__ = False
    supported_task_type = "function"

    def __init__(self, sandbox: DockerSandbox) -> None:
        self._sandbox = sandbox

    def evaluate(self, task: BenchmarkTask, sample: GenerationSample) -> ExecutionRecord:
        harness_code = self._build_harness(task)
        result = self._sandbox.run_python(sample.code, harness_code)
        if result.timed_out:
            outcome = ExecutionOutcome.TIMEOUT
            error_type = ExecutionOutcome.TIMEOUT
        elif result.return_code == 0:
            outcome = ExecutionOutcome.PASSED
            error_type = None
        else:
            outcome, error_type = self._classify_failure(result.stderr)

        return ExecutionRecord(
            task_id=task.task_id,
            model_name=sample.model_name,
            sample_index=sample.sample_index,
            generated_code=sample.code,
            result=outcome,
            runtime_seconds=result.runtime_seconds,
            error_type=error_type,
            stdout=result.stdout,
            stderr=result.stderr,
            metadata={"command": json.dumps(result.command or [])},
        )

    def _build_harness(self, task: BenchmarkTask) -> str:
        return f"""import importlib.util
import os
import traceback

workspace = os.getcwd()
spec = importlib.util.spec_from_file_location("solution", os.path.join(workspace, "solution.py"))
module = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(module)
except SyntaxError:
    traceback.print_exc()
    raise

{task.test_code}

def main():
    try:
        run_tests(module)
    except AssertionError:
        traceback.print_exc()
        raise
    except Exception:
        traceback.print_exc()
        raise

if __name__ == "__main__":
    main()
"""

    def _classify_failure(self, stderr: str) -> tuple[str, str]:
        if "SyntaxError" in stderr or "IndentationError" in stderr:
            return ExecutionOutcome.COMPILE_ERROR, ExecutionOutcome.COMPILE_ERROR
        if "AssertionError" in stderr:
            return ExecutionOutcome.WRONG_ANSWER, ExecutionOutcome.WRONG_ANSWER
        return ExecutionOutcome.RUNTIME_ERROR, ExecutionOutcome.RUNTIME_ERROR
