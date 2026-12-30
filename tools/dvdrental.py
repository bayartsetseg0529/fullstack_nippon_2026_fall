"""Check ordered PostgreSQL result evidence for the Week 13 DVD Rental PR."""
import json
import sys
from pathlib import Path

LEVELS = tuple(f"level-{number}" for number in range(1, 6))
FILES = (*(f"{level}.sql" for level in LEVELS), "results.json")

EXPECTED = {
    "level-1": [[1, "Academy Dinosaur"], [2, "Ace Goldfinger"], [3, "Adaptation Holes"]],
    "level-2": [["Academy Dinosaur", 86], ["Adaptation Holes", 50]],
    "level-3": [[1, 8], [1, 6]],
    "level-4": [[11496, 155], [11541, 335], [11563, 83]],
    "level-5": [["Action", 64], ["Comedy", 58], ["Drama", 62]],
}
USAGE = "Usage: python3 tools/dvdrental.py students/<login>/week13/dvdrental"


def validate(files):
    for level in LEVELS:
        filename = f"{level}.sql"
        if not files[filename].strip():
            error = ValueError(f"{filename}: add your SQL solution")
            error.file = filename
            raise error

    try:
        actual = json.loads(files["results.json"])
    except ValueError as error:
        wrapped = ValueError(f"results.json: invalid JSON ({error})")
        wrapped.file = "results.json"
        raise wrapped from error
    if not isinstance(actual, dict) or actual.keys() != EXPECTED.keys():
        error = ValueError("results.json: include exactly level-1 through level-5")
        error.file = "results.json"
        raise error

    for level, expected_rows in EXPECTED.items():
        # JSON equality keeps booleans and numbers distinct and preserves row order.
        if json.dumps(actual[level]) != json.dumps(expected_rows):
            error = ValueError(f"results.json: {level} differs from the expected rows")
            error.file = "results.json"
            raise error
    print("W13DVD: five SQL files and ordered results verified. SQL review is required.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(USAGE)
    folder = Path(sys.argv[1])
    parts = folder.as_posix().split("/")
    if len(parts) != 4 or parts[0] != "students" or parts[2:] != ["week13", "dvdrental"]:
        sys.exit(USAGE)
    try:
        missing = [name for name in FILES if not (folder / name).is_file()]
        if missing:
            raise ValueError(f"missing files in {folder.as_posix()}: {', '.join(missing)}")
        validate({name: (folder / name).read_text(encoding="utf8") for name in FILES})
    except ValueError as error:
        sys.exit(str(error))
