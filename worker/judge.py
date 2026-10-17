"""High level judging pipeline: compile once, run against every test case."""

import shutil
import signal
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from worker.comparator import outputs_match
from worker.runner import CompilationError, compile_cpp, prepare_workspace, run_binary
from worker.verdict import ExecutionResult, Verdict

# nsjail reports a child killed by a signal as 128 + signum; plain Popen as -signum.
_SIGKILL_EXIT_CODES = {-signal.SIGKILL, 128 + signal.SIGKILL}


@dataclass(frozen=True)
class TestCaseData:
    input: str
    expected_output: str


@dataclass
class JudgeReport:
    verdict: Verdict
    max_time_ms: int = 0
    compiler_message: str | None = None
    case_verdicts: list[Verdict] = field(default_factory=list)


def classify(result: ExecutionResult, expected_output: str) -> Verdict:
    # A killed process also has a non-zero exit code, so timeouts must be checked first.
    if result.timed_out:
        return Verdict.TIME_LIMIT_EXCEEDED
    if result.exit_code in _SIGKILL_EXIT_CODES:
        # Outside of a timeout, SIGKILL comes from the cgroup OOM killer.
        return Verdict.MEMORY_LIMIT_EXCEEDED
    if result.exit_code != 0:
        return Verdict.RUNTIME_ERROR
    if outputs_match(result.stdout, expected_output):
        return Verdict.ACCEPTED
    return Verdict.WRONG_ANSWER


def judge_cpp(
    source_code: str,
    test_cases: Sequence[TestCaseData],
    time_limit_ms: int,
    memory_limit_mb: int = 64,
) -> JudgeReport:
    return judge("cpp", source_code, test_cases, time_limit_ms, memory_limit_mb)


def judge(
    language: str,
    source_code: str,
    test_cases: Sequence[TestCaseData],
    time_limit_ms: int,
    memory_limit_mb: int = 64,
) -> JudgeReport:
    if language == "python":
        workdir = prepare_workspace(source_code, filename="main.py")
    else:
        workdir = prepare_workspace(source_code)
    try:
        return _judge_in(language, workdir, test_cases, time_limit_ms, memory_limit_mb)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _judge_in(
    language: str,
    workdir: Path,
    test_cases: Sequence[TestCaseData],
    time_limit_ms: int,
    memory_limit_mb: int,
) -> JudgeReport:
    interpreter = None
    if language == "python":
        program = workdir / "main.py"
        interpreter = "python3"
    else:
        program = workdir / "main"
        try:
            compile_cpp(workdir / "main.cpp", program)
        except CompilationError as exc:
            return JudgeReport(verdict=Verdict.COMPILATION_ERROR, compiler_message=exc.message)

    report = JudgeReport(verdict=Verdict.ACCEPTED)
    for case in test_cases:
        result = run_binary(program, case.input, time_limit_ms, memory_limit_mb, interpreter)
        verdict = classify(result, case.expected_output)
        report.case_verdicts.append(verdict)
        report.max_time_ms = max(report.max_time_ms, result.time_ms)
        if verdict != Verdict.ACCEPTED:
            report.verdict = verdict
            break
    return report
