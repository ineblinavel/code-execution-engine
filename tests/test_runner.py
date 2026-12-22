import shutil

import pytest

from worker.comparator import outputs_match
from worker.judge import TestCaseData as Case
from worker.judge import judge_cpp
from worker.languages import get_language
from worker.runner import CompilationError, compile_source, prepare_workspace, run_binary
from worker.verdict import Verdict

CPP = get_language("cpp")
requires_gpp = pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not installed")

HELLO = '#include <iostream>\nint main() { std::cout << "Hello World" << std::endl; }\n'
ECHO_SUM = (
    "#include <iostream>\n" "int main() { long a, b; std::cin >> a >> b; std::cout << a + b; }\n"
)


@requires_gpp
def test_compile_valid_source_produces_binary():
    workdir = prepare_workspace(HELLO)
    binary = compile_source(CPP, workdir)
    assert binary.exists()


@requires_gpp
def test_compile_invalid_source_raises_with_stderr():
    workdir = prepare_workspace("int main() { return 0 }")
    with pytest.raises(CompilationError) as exc:
        compile_source(CPP, workdir)
    assert "error" in exc.value.message


@requires_gpp
def test_run_binary_feeds_stdin():
    workdir = prepare_workspace(ECHO_SUM)
    binary = compile_source(CPP, workdir)
    result = run_binary(binary, "2 3", timeout_ms=1000)
    assert result.exit_code == 0
    assert result.stdout == "5"


@requires_gpp
def test_judge_accepts_correct_solution():
    report = judge_cpp(ECHO_SUM, [Case("1 2", "3"), Case("10 5", "15")], 1000)
    assert report.verdict == Verdict.ACCEPTED
    assert report.case_verdicts == [Verdict.ACCEPTED, Verdict.ACCEPTED]


@requires_gpp
def test_judge_reports_compilation_error():
    report = judge_cpp("not c++", [Case("", "")], 1000)
    assert report.verdict == Verdict.COMPILATION_ERROR
    assert report.compiler_message


def test_outputs_match_ignores_trailing_whitespace():
    assert outputs_match("10 \n", "10")


def test_outputs_match_detects_wrong_answer():
    assert not outputs_match("9", "10")


def test_outputs_match_normalizes_expected_output():
    assert outputs_match("10", "10\n")
    assert outputs_match("1 2\n3\n", "1 2  \n3\n\n")


@requires_gpp
def test_infinite_loop_is_time_limit_exceeded():
    source = "int main() { volatile int x = 0; while (true) { x++; } }"
    report = judge_cpp(source, [Case("", "")], time_limit_ms=300)
    assert report.verdict == Verdict.TIME_LIMIT_EXCEEDED


def test_build_command_without_sandbox_runs_binary_directly(monkeypatch, tmp_path):
    from worker.sandbox_command import build_command

    monkeypatch.setenv("SANDBOX_ENABLED", "false")
    assert build_command(tmp_path / "main", 1000, 64) == [str(tmp_path / "main")]


def test_build_command_with_sandbox_wraps_in_nsjail(monkeypatch, tmp_path):
    from worker.sandbox_command import build_command

    monkeypatch.setenv("SANDBOX_ENABLED", "true")
    cmd = build_command(tmp_path / "main", 1500, 128)

    assert "--config" in cmd
    assert cmd[cmd.index("--time_limit") + 1] == "2"
    assert cmd[cmd.index("--cgroup_mem_max") + 1] == str(128 * 1024 * 1024)
    assert cmd[-1] == "/box/main"


def test_classify_sigkill_without_timeout_is_memory_limit_exceeded():
    from worker.judge import classify
    from worker.verdict import ExecutionResult

    assert classify(ExecutionResult(137, "", "", 10), "") == Verdict.MEMORY_LIMIT_EXCEEDED
    assert classify(ExecutionResult(-9, "", "", 10), "") == Verdict.MEMORY_LIMIT_EXCEEDED
    assert classify(ExecutionResult(1, "", "", 10), "") == Verdict.RUNTIME_ERROR


def test_judge_python_solution():
    from worker.judge import judge

    source = "a, b = map(int, input().split())\nprint(a + b)\n"
    report = judge("python", source, [Case("1 2", "3"), Case("4 5", "9")], 2000)
    assert report.verdict == Verdict.ACCEPTED


def test_judge_python_exception_is_runtime_error():
    from worker.judge import judge

    report = judge("python", "raise SystemExit(3)", [Case("", "")], 2000)
    assert report.verdict == Verdict.RUNTIME_ERROR


def test_outputs_match_keeps_blank_lines_in_the_middle():
    assert not outputs_match("a\nb\n", "a\n\nb\n")
    assert outputs_match("a\n\nb\n\n\n", "a\n\nb")


@requires_gpp
def test_segfault_is_runtime_error():
    source = "int main() { int *p = nullptr; *p = 1; return 0; }"
    report = judge_cpp(source, [Case("", "")], time_limit_ms=1000)
    assert report.verdict == Verdict.RUNTIME_ERROR


@requires_gpp
def test_judge_stops_at_first_failing_case():
    report = judge_cpp(ECHO_SUM, [Case("1 1", "2"), Case("1 1", "3"), Case("2 2", "4")], 1000)
    assert report.verdict == Verdict.WRONG_ANSWER
    assert report.case_verdicts == [Verdict.ACCEPTED, Verdict.WRONG_ANSWER]


def test_timeout_reports_the_limit_as_execution_time():
    from worker.judge import judge

    report = judge("python", "while True:\n    pass\n", [Case("", "")], time_limit_ms=200)
    assert report.verdict == Verdict.TIME_LIMIT_EXCEEDED
    assert report.max_time_ms == 200


def test_workspace_is_removed_after_judging(monkeypatch):
    from worker import judge as judge_module

    created = []
    original = judge_module.prepare_workspace

    def tracking_prepare(*args, **kwargs):
        workdir = original(*args, **kwargs)
        created.append(workdir)
        return workdir

    monkeypatch.setattr(judge_module, "prepare_workspace", tracking_prepare)
    judge_module.judge("python", "print(1)", [Case("", "1")], 1000)

    assert created and not created[0].exists()


def test_classify_seccomp_kill_is_runtime_error():
    from worker.judge import classify
    from worker.verdict import ExecutionResult

    # SIGSYS (31) from the seccomp filter, as reported by nsjail and by Popen.
    assert classify(ExecutionResult(128 + 31, "", "", 5), "") == Verdict.RUNTIME_ERROR
    assert classify(ExecutionResult(-31, "", "", 5), "") == Verdict.RUNTIME_ERROR


def test_build_command_with_sandbox_uses_absolute_interpreter(monkeypatch, tmp_path):
    import os

    from worker.sandbox_command import build_command

    monkeypatch.setenv("SANDBOX_ENABLED", "true")
    cmd = build_command(tmp_path / "main.py", 1000, 64, interpreter="python3")

    interpreter = cmd[cmd.index("--") + 1]
    assert os.path.isabs(interpreter)
    assert not os.path.islink(interpreter)
    assert cmd[-1] == "/box/main.py"
