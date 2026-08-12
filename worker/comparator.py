"""Output comparison used to decide AC vs WA."""


def _normalize(text: str) -> list[str]:
    """Strip trailing whitespace per line and drop empty lines."""
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def outputs_match(user_output: str, expected_output: str) -> bool:
    """Compare outputs ignoring trailing whitespace on each line and at EOF."""
    return _normalize(user_output) == _normalize(expected_output)
