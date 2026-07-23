"""Compilation and execution of user submissions."""

import subprocess
from pathlib import Path

COMPILE_TIMEOUT_S = 10


class CompilationError(Exception):
    """Raised when the compiler rejects the source code."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def compile_cpp(source_file: Path, output_bin: Path) -> Path:
    cmd = ["g++", "-O2", "-std=c++17", str(source_file), "-o", str(output_bin)]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=COMPILE_TIMEOUT_S,
    )
    if result.returncode != 0:
        raise CompilationError(result.stderr)
    return output_bin
