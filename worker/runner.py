"""Compilation and execution of user submissions."""

import subprocess
import tempfile
import time
from pathlib import Path

from worker.languages import Language
from worker.sandbox_command import build_command
from worker.verdict import ExecutionResult

COMPILE_TIMEOUT_S = 10


class CompilationError(Exception):
    """Raised when the compiler rejects the source code."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def prepare_workspace(source_code: str, filename: str = "main.cpp") -> Path:
    """Create an isolated directory holding the submitted source."""
    workdir = Path(tempfile.mkdtemp(prefix="judge_"))
    (workdir / filename).write_text(source_code)
    return workdir


def compile_source(language: Language, workdir: Path) -> Path:
    """Compile the workspace source if needed and return the program to execute."""
    program = workdir / language.program_file
    if not language.is_compiled:
        return program

    result = subprocess.run(
        list(language.compile_argv),
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=COMPILE_TIMEOUT_S,
    )
    if result.returncode != 0:
        raise CompilationError(result.stderr)
    return program


def run_binary(
    bin_path: Path,
    input_data: str,
    timeout_ms: int,
    memory_limit_mb: int = 64,
    interpreter: str | None = None,
) -> ExecutionResult:
    """Run a binary feeding ``input_data`` to stdin, enforcing a wall-clock limit."""
    start = time.perf_counter()
    proc = subprocess.Popen(
        build_command(bin_path, timeout_ms, memory_limit_mb, interpreter),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        stdout, stderr = proc.communicate(input=input_data, timeout=timeout_ms / 1000)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        return ExecutionResult(
            exit_code=-1,
            stdout=stdout,
            stderr=stderr,
            time_ms=timeout_ms,
            timed_out=True,
        )

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return ExecutionResult(
        exit_code=proc.returncode,
        stdout=stdout,
        stderr=stderr,
        time_ms=elapsed_ms,
    )
