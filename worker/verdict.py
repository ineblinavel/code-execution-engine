"""Domain types shared by the judging pipeline."""

from dataclasses import dataclass
from enum import Enum


class Verdict(str, Enum):
    PENDING = "PENDING"
    ACCEPTED = "AC"
    WRONG_ANSWER = "WA"
    COMPILATION_ERROR = "CE"
    RUNTIME_ERROR = "RE"
    TIME_LIMIT_EXCEEDED = "TLE"
    MEMORY_LIMIT_EXCEEDED = "MLE"
    INTERNAL_ERROR = "IE"


@dataclass(frozen=True)
class ExecutionResult:
    """Raw outcome of running a binary once."""

    exit_code: int
    stdout: str
    stderr: str
    time_ms: int
    timed_out: bool = False
