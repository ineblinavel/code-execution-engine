"""Static checks on the nsjail configuration shipped with the worker."""

import re
from pathlib import Path

import pytest

CONFIG = Path(__file__).resolve().parent.parent / "worker" / "sandbox" / "nsjail.cfg"


def _seccomp_policy() -> str:
    lines = re.findall(r'^seccomp_string:\s*"(.*)"\s*$', CONFIG.read_text(), re.MULTILINE)
    return "\n".join(lines)


def _syscalls_in_block(policy: str, action: str) -> set[str]:
    match = re.search(re.escape(action) + r"\s*\{([^}]*)\}", policy)
    assert match, f"no {action} block in seccomp policy"
    return {name.strip() for name in match.group(1).split(",") if name.strip()}


def test_policy_is_applied_with_default_allow():
    assert "USE judge DEFAULT ALLOW" in _seccomp_policy()


@pytest.mark.parametrize("syscall", ["ptrace", "mount", "reboot", "kexec_load", "unshare", "bpf"])
def test_dangerous_syscalls_kill_the_process(syscall):
    assert syscall in _syscalls_in_block(_seccomp_policy(), "KILL")


@pytest.mark.parametrize("syscall", ["socket", "connect", "bind"])
def test_network_syscalls_are_denied(syscall):
    assert syscall in _syscalls_in_block(_seccomp_policy(), "ERRNO(1)")


def test_fork_bomb_and_memory_limits_are_configured():
    text = CONFIG.read_text()
    assert re.search(r"^cgroup_pids_max:\s*10$", text, re.MULTILINE)
    assert re.search(r"^cgroup_mem_max:\s*67108864$", text, re.MULTILINE)
    assert re.search(r"^clone_newnet:\s*true$", text, re.MULTILINE)
