"""Builds the command line that wraps a user binary in nsjail."""

import math
import os
from pathlib import Path

NSJAIL_BIN = os.getenv("NSJAIL_BIN", "/usr/bin/nsjail")
NSJAIL_CONFIG = Path(os.getenv("NSJAIL_CONFIG", Path(__file__).parent / "sandbox" / "nsjail.cfg"))


def sandbox_enabled() -> bool:
    return os.getenv("SANDBOX_ENABLED", "false").lower() in {"1", "true", "yes"}


def build_command(
    bin_path: Path, time_limit_ms: int, memory_limit_mb: int, interpreter: str | None = None
) -> list[str]:
    """Return the argv used to execute ``bin_path``, sandboxed when enabled."""
    prefix = [interpreter] if interpreter else []
    if not sandbox_enabled():
        return prefix + [str(bin_path)]

    # nsjail only accepts whole seconds; the precise limit is enforced by the runner.
    time_limit_s = max(1, math.ceil(time_limit_ms / 1000))
    return [
        NSJAIL_BIN,
        "--config",
        str(NSJAIL_CONFIG),
        "--time_limit",
        str(time_limit_s),
        "--cgroup_mem_max",
        str(memory_limit_mb * 1024 * 1024),
        "--bindmount_ro",
        f"{bin_path.parent}:/box",
        "--quiet",
        "--",
        *prefix,
        f"/box/{bin_path.name}",
    ]
