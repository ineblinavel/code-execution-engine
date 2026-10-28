"""Output comparison used to decide AC vs WA."""


def _normalize(text: str) -> list[str]:
    """Strip trailing whitespace per line and trailing empty lines at EOF.

    Blank lines in the middle of the output are significant and kept.
    """
    lines = [line.rstrip() for line in text.splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def outputs_match(user_output: str, expected_output: str) -> bool:
    """Compare outputs ignoring trailing whitespace on each line and at EOF."""
    return _normalize(user_output) == _normalize(expected_output)
