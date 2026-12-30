"""Shared wording for specific, actionable course-check failures."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def show(value, limit=80):
    """Format a value so the student sees what was expected or found."""
    if isinstance(value, (list, tuple)):
        rendered = "[" + ", ".join(show(item, limit) for item in value) + "]"
    else:
        rendered = str(value)
        if not rendered.strip() or rendered != rendered.strip():
            rendered = repr(rendered)
    return rendered if len(rendered) <= limit else rendered[:limit - 1] + "…"


def compare_rows(actual, expected, what="Row"):
    """Return the first difference between two row lists, or None when equal."""
    actual = [list(row) for row in actual]
    expected = [list(row) for row in expected]
    if actual == expected:
        return None
    for index, (got, want) in enumerate(zip(actual, expected), 1):
        if got != want:
            return f"{what} {index}: expected {show(want)}, found {show(got)}."
    if len(actual) < len(expected):
        return (f"{what}: expected {len(expected)} rows, found {len(actual)}. "
                f"Row {len(actual) + 1} should be {show(expected[len(actual)])}.")
    return (f"{what}: expected {len(expected)} rows, found {len(actual)}. "
            f"Remove extra row {len(expected) + 1}: {show(actual[len(expected)])}.")


def compare_sets(actual, expected, what="Items"):
    """Describe missing and unexpected values between two collections."""
    actual, expected = set(actual), set(expected)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    parts = []
    if missing:
        parts.append("missing " + ", ".join(show(item) for item in missing))
    if extra:
        parts.append("unexpected " + ", ".join(show(item) for item in extra))
    if not parts:
        return None
    return f"{what}: " + "; ".join(parts) + "."


def check_filled(name, content):
    """Require a submitted file to be non-empty and free of TODO markers."""
    if not content.strip():
        raise ValueError(f"{name} is empty. Complete the exercise in this file.")
    for number, line in enumerate(content.splitlines(), 1):
        if "TODO" in line:
            raise ValueError(f"{name} line {number} still contains TODO: {show(line.strip())}. "
                             "Replace the TODO with your answer.")
