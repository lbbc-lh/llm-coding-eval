from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from llm_eval.dataset import BenchmarkTask, RepositoryTaskSpec
from llm_eval.generation import GenerationSample, extract_code

from .executor import ExecutionOutcome, ExecutionRecord


@dataclass(slots=True)
class RepositoryPatch:
    files: dict[str, str]
    unified_diff: str | None = None

    @classmethod
    def from_model_output(cls, text: str, target_files: list[str]) -> "RepositoryPatch":
        normalized = extract_code(text).strip()
        if not normalized:
            raise ValueError("empty repository patch")

        try:
            payload = json.loads(normalized)
        except json.JSONDecodeError:
            if _looks_like_unified_diff(normalized):
                return cls(files={}, unified_diff=normalized + "\n")
            if len(target_files) == 1:
                return cls(files={target_files[0]: normalized + "\n"})
            raise ValueError("repository patch must be JSON, unified diff, or target a single file")

        files = payload.get("files")
        if not isinstance(files, dict) or not files:
            raise ValueError("repository patch JSON must contain a non-empty 'files' object")
        return cls(files={str(path): str(content) for path, content in files.items()})


class RepositoryWorkspaceBuilder:
    def build(self, workspace: Path, spec: RepositoryTaskSpec) -> None:
        if spec.snapshot_path:
            source = Path(spec.snapshot_path)
            if not source.exists():
                raise ValueError(f"snapshot_path does not exist: {spec.snapshot_path}")
            for item in source.iterdir():
                destination = workspace / item.name
                if item.is_dir():
                    shutil.copytree(item, destination)
                else:
                    shutil.copy2(item, destination)
        for relative_path, content in spec.repo_files.items():
            destination = workspace / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content)


class RepositoryHarness:
    supported_task_type = "repository"

    def __init__(self, builder: RepositoryWorkspaceBuilder | None = None) -> None:
        self._builder = builder or RepositoryWorkspaceBuilder()

    def evaluate(self, task: BenchmarkTask, sample: GenerationSample) -> ExecutionRecord:
        spec = task.repository_spec()
        with tempfile.TemporaryDirectory(prefix="llm_repo_eval_") as tmpdir:
            workspace = Path(tmpdir)
            try:
                self._builder.build(workspace, spec)
                if spec.test_patch:
                    _apply_unified_diff(workspace, spec.test_patch)
                patch = RepositoryPatch.from_model_output(sample.code, spec.target_files)
                self._apply_patch(workspace, patch)
                self._run_setup_commands(workspace, spec)
            except Exception as exc:
                return ExecutionRecord(
                    task_id=task.task_id,
                    model_name=sample.model_name,
                    sample_index=sample.sample_index,
                    generated_code=sample.code,
                    result=ExecutionOutcome.COMPILE_ERROR,
                    runtime_seconds=0.0,
                    error_type="invalid_patch",
                    stderr=str(exc),
                metadata={"mode": "repository"},
            )

            start = time.perf_counter()
            try:
                proc = subprocess.run(
                    spec.test_command,
                    cwd=workspace,
                    capture_output=True,
                    text=True,
                    timeout=spec.timeout_seconds,
                )
                runtime_seconds = time.perf_counter() - start
            except subprocess.TimeoutExpired as exc:
                return ExecutionRecord(
                    task_id=task.task_id,
                    model_name=sample.model_name,
                    sample_index=sample.sample_index,
                    generated_code=sample.code,
                    result=ExecutionOutcome.TIMEOUT,
                    runtime_seconds=time.perf_counter() - start,
                    error_type=ExecutionOutcome.TIMEOUT,
                    stdout=exc.stdout or "",
                    stderr=exc.stderr or "",
                    metadata={"mode": "repository", "command": json.dumps(spec.test_command)},
                )

            outcome, error_type = self._classify(proc.returncode, proc.stdout, proc.stderr)
            return ExecutionRecord(
                task_id=task.task_id,
                model_name=sample.model_name,
                sample_index=sample.sample_index,
                generated_code=sample.code,
                result=outcome,
                runtime_seconds=runtime_seconds,
                error_type=error_type,
                stdout=proc.stdout,
                stderr=proc.stderr,
            metadata={"mode": "repository", "command": json.dumps(spec.test_command)},
        )

    def _apply_patch(self, workspace: Path, patch: RepositoryPatch) -> None:
        if patch.unified_diff:
            _apply_unified_diff(workspace, patch.unified_diff)
        for relative_path, content in patch.files.items():
            destination = workspace / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content)

    def _run_setup_commands(self, workspace: Path, spec: RepositoryTaskSpec) -> None:
        commands = []
        if spec.install_command:
            commands.append(spec.install_command)
        commands.extend(spec.pre_test_commands)
        for command in commands:
            proc = subprocess.run(
                command,
                cwd=workspace,
                capture_output=True,
                text=True,
                timeout=spec.timeout_seconds,
            )
            if proc.returncode != 0:
                raise ValueError(
                    f"setup command failed: {command!r}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
                )

    def _classify(self, return_code: int, stdout: str, stderr: str) -> tuple[str, str | None]:
        if return_code == 0:
            return ExecutionOutcome.PASSED, None
        combined = f"{stdout}\n{stderr}"
        if "AssertionError" in combined or "FAILED" in combined:
            return ExecutionOutcome.WRONG_ANSWER, ExecutionOutcome.WRONG_ANSWER
        return ExecutionOutcome.RUNTIME_ERROR, ExecutionOutcome.RUNTIME_ERROR


@dataclass(slots=True)
class _UnifiedDiffFile:
    old_path: str
    new_path: str
    hunks: list[tuple[int, int, list[str]]]


HUNK_RE = re.compile(r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@")


def _looks_like_unified_diff(text: str) -> bool:
    return text.startswith("--- ") or text.startswith("diff --git ")


def _apply_unified_diff(workspace: Path, unified_diff: str) -> None:
    for file_patch in _parse_unified_diff(unified_diff):
        _apply_file_patch(workspace, file_patch)


def _parse_unified_diff(unified_diff: str) -> list[_UnifiedDiffFile]:
    lines = unified_diff.splitlines(keepends=True)
    file_patches: list[_UnifiedDiffFile] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("diff --git "):
            index += 1
            continue
        if not line.startswith("--- "):
            index += 1
            continue
        old_path = _normalize_diff_path(line[4:].strip())
        index += 1
        if index >= len(lines) or not lines[index].startswith("+++ "):
            raise ValueError("invalid unified diff: missing +++ header")
        new_path = _normalize_diff_path(lines[index][4:].strip())
        index += 1
        hunks: list[tuple[int, int, list[str]]] = []
        while index < len(lines):
            current = lines[index]
            if current.startswith("diff --git ") or current.startswith("--- "):
                break
            if not current.startswith("@@ "):
                index += 1
                continue
            match = HUNK_RE.match(current.rstrip("\n"))
            if match is None:
                raise ValueError(f"invalid unified diff hunk header: {current.strip()}")
            old_start = int(match.group("old_start"))
            old_count = int(match.group("old_count") or "1")
            index += 1
            hunk_lines: list[str] = []
            while index < len(lines):
                hunk_line = lines[index]
                if hunk_line.startswith(("diff --git ", "--- ", "@@ ")):
                    break
                if hunk_line.startswith(("\\ No newline at end of file",)):
                    index += 1
                    continue
                hunk_lines.append(hunk_line)
                index += 1
            hunks.append((old_start, old_count, hunk_lines))
        file_patches.append(_UnifiedDiffFile(old_path=old_path, new_path=new_path, hunks=hunks))
    if not file_patches:
        raise ValueError("no file patches found in unified diff")
    return file_patches


def _apply_file_patch(workspace: Path, file_patch: _UnifiedDiffFile) -> None:
    relative_path = file_patch.new_path if file_patch.new_path != "/dev/null" else file_patch.old_path
    if relative_path == "/dev/null":
        raise ValueError("file deletion patches are not supported")
    destination = workspace / relative_path
    original = destination.read_text() if destination.exists() else ""
    original_lines = original.splitlines(keepends=True)
    updated_lines: list[str] = []
    original_index = 0

    for old_start, _old_count, hunk_lines in file_patch.hunks:
        target_index = max(old_start - 1, 0)
        updated_lines.extend(original_lines[original_index:target_index])
        original_index = target_index

        for hunk_line in hunk_lines:
            if not hunk_line:
                continue
            marker = hunk_line[0]
            content = hunk_line[1:]
            if marker == " ":
                _assert_original_line(original_lines, original_index, content)
                updated_lines.append(content)
                original_index += 1
            elif marker == "-":
                _assert_original_line(original_lines, original_index, content)
                original_index += 1
            elif marker == "+":
                updated_lines.append(content)
            else:
                raise ValueError(f"unsupported unified diff line: {hunk_line!r}")

    updated_lines.extend(original_lines[original_index:])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("".join(updated_lines))


def _assert_original_line(original_lines: list[str], index: int, expected: str) -> None:
    if index >= len(original_lines):
        raise ValueError("unified diff does not match file contents")
    if original_lines[index] != expected:
        raise ValueError("unified diff context mismatch")


def _normalize_diff_path(path: str) -> str:
    if path == "/dev/null":
        return path
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path
