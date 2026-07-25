"""Output comparison used to decide AC vs WA."""


def _normalize(text: str) -> str:
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(lines).rstrip("\n")


def outputs_match(user_output: str, expected_output: str) -> bool:
    """Compare outputs ignoring trailing whitespace on each line and at EOF."""
    return _normalize(user_output) == expected_output
