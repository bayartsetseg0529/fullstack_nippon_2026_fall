"""W12D02 result checks. Never execute submitted HTML or shell commands."""
from html.parser import HTMLParser
from pathlib import Path
import sqlite3
import sys

from feedback import check_filled, compare_rows, compare_sets, show

FILES = ("queries.sql", "catalog.html", "README.md")
SEED = Path(__file__).resolve().parents[1] / "exercises/week12/tuesday/library.sql"


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.opened = []
        self.names, self.headers, self.rows = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("ul", "li", "table", "thead", "tbody", "tr", "th", "td"):
            self.stack.append(tag)
            self.opened.append(self.getpos())
            if tag in ("li", "th", "td"):
                self.value = ""
            if self.stack == ["table", "tbody", "tr"]:
                self.rows.append([])

    def handle_data(self, data):
        if self.stack and self.stack[-1] in ("li", "td", "th"):
            self.value += data

    def handle_endtag(self, tag):
        if tag not in ("ul", "li", "table", "thead", "tbody", "tr", "th", "td"):
            return
        line, column = self.getpos()
        if not self.stack or self.stack[-1] != tag:
            if self.stack:
                opened_line = self.opened[-1][0]
                detail = f"it does not close <{self.stack[-1]}> opened at line {opened_line}"
            else:
                detail = "there is no matching opening tag"
            raise ValueError(f"line {line}, column {column + 1}: closing tag </{tag}> is out of "
                             f"order; {detail}. Check the tags on this line.")
        if self.stack == ["ul", "li"]:
            self.names.append(self.value.strip())
        elif self.stack == ["table", "thead", "tr", "th"]:
            self.headers.append(self.value.strip())
        elif self.stack == ["table", "tbody", "tr", "td"]:
            self.rows[-1].append(self.value.strip())
        self.stack.pop()
        self.opened.pop()


def validate(files):
    check_filled("README.md", files["README.md"])
    if not files["queries.sql"].strip():
        raise ValueError("queries.sql is empty. Write one SELECT of title and year from book.")
    db = sqlite3.connect(":memory:")
    db.executescript(SEED.read_text(encoding="utf8").replace("SERIAL", "INTEGER"))
    names = sorted(row[0] for row in db.execute("SELECT name FROM author"))
    expected = sorted(
        ((title, year) for title, year in db.execute("SELECT title, year FROM book")
         if year is not None and year < 2010), key=lambda row: row[1]
    )
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ}
    db.set_authorizer(lambda op, *_: sqlite3.SQLITE_OK if op in allowed else sqlite3.SQLITE_DENY)
    db.set_progress_handler(lambda: 1, 100000)
    try:
        rows = db.execute(files["queries.sql"]).fetchmany(len(expected) + 1)
    except sqlite3.Error as error:
        raise ValueError("Use one simple SELECT of title and year from book. "
                         f"SQLite reported: {error}") from error
    finally:
        db.close()
    if rows != expected:
        detail = compare_rows(rows, expected, "queries.sql row")
        ordered = sorted(rows, key=lambda row: row[1] if len(row) > 1 else "")
        if rows != ordered and ordered == expected:
            detail = "Rows are not in ascending year order. " + detail
        raise ValueError(detail)
    page = Catalog()
    try:
        page.feed(files["catalog.html"])
        page.close()
    except ValueError as error:
        raise ValueError(f"catalog.html {error}") from error
    if page.stack:
        tag = page.stack[-1]
        line = page.opened[-1][0]
        raise ValueError(f"catalog.html line {line}: opening tag <{tag}> is never closed. "
                         f"Add </{tag}>.")
    if sorted(page.names) != names:
        detail = compare_sets(page.names, names, "Author list <li>")
        if detail is None:
            detail = (f"Author list: expected {len(names)} items, "
                      f"found {len(page.names)}.")
        raise ValueError(f"catalog.html {detail}")
    if page.headers != ["Нэр", "Он"]:
        raise ValueError("catalog.html table headings must be <th>Нэр</th><th>Он</th>; "
                         f"found {show(page.headers)}.")
    if page.rows != [[t, str(y)] for t, y in expected]:
        detail = compare_rows(page.rows, [[t, str(y)] for t, y in expected], "tbody row")
        raise ValueError("catalog.html table body does not match queries.sql results. " + detail)
    print("W12D02 checks passed")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        validate({name: (folder / name).read_text(encoding="utf8") for name in FILES})
    except ValueError as error:
        sys.exit(str(error))
