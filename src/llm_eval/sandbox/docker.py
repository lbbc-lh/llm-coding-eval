from __future__ import annotations

import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class SandboxConfig:
    image: str = "python:3.10-slim"
    timeout_seconds: int = 10
    memory_limit: str = "512m"
    cpus: float = 1.0
    pids_limit: int = 128
    use_docker: bool = True
    user: str = "65534:65534"
    tmpfs_size: str = "64m"


@dataclass(slots=True)
class SandboxResult:
    return_code: int
    stdout: str
    stderr: str
    runtime_seconds: float
    timed_out: bool = False
    command: list[str] | None = None
    workspace_path: str | None = None


class DockerSandbox:
    def __init__(self, config: SandboxConfig) -> None:
        self.config = config

    def run_python(self, solution_code: str, test_harness_code: str) -> SandboxResult:
        with tempfile.TemporaryDirectory(prefix="llm_eval_") as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "solution.py").write_text(solution_code)
            (workspace / "run_tests.py").write_text(test_harness_code)
            command = self._build_command(workspace)
            start = time.perf_counter()
            try:
                proc = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=self.config.timeout_seconds,
                    cwd=workspace if not self.config.use_docker else None,
                )
                runtime = time.perf_counter() - start
                return SandboxResult(
                    return_code=proc.returncode,
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    runtime_seconds=runtime,
                    timed_out=False,
                    command=command,
                    workspace_path=str(workspace),
                )
            except subprocess.TimeoutExpired as exc:
                runtime = time.perf_counter() - start
                return SandboxResult(
                    return_code=-1,
                    stdout=exc.stdout or "",
                    stderr=exc.stderr or "",
                    runtime_seconds=runtime,
                    timed_out=True,
                    command=command,
                    workspace_path=str(workspace),
                )

    def _build_command(self, workspace: Path) -> list[str]:
        if not self.config.use_docker:
            return ["python3", str(workspace / "run_tests.py")]

        return [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            self.config.memory_limit,
            "--cpus",
            str(self.config.cpus),
            "--pids-limit",
            str(self.config.pids_limit),
            "--read-only",
            "--user",
            self.config.user,
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={self.config.tmpfs_size}",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-v",
            f"{workspace}:/workspace:ro",
            "-w",
            "/workspace",
            self.config.image,
            "python",
            "run_tests.py",
        ]
