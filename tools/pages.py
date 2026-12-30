"""Check submitted markup as data. Only the trusted course seed is run."""
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

try:
    import html5lib
except ImportError:
    raise SystemExit("Install html5lib first: python3 -m pip install html5lib")

from feedback import check_filled, compare_rows, compare_sets, require, show

SEED = Path(__file__).resolve().parents[1] / "exercises/week12/library-3.sql"
FILES = {
    "wednesday": ("catalog.html", "book-5.html", "return-book.sql", "README.md"),
    "thursday": ("catalog.html", "book-5.html", "member-form.html", "search.html", "search.sql", "README.md"),
    "friday": ("catalog.html", "book-5.html", "search.html", "join.sql", "README.md"),
}


def text(node):
    return " ".join("".join(node.itertext()).split())


def html_error(lines, line_no, column, code, data):
    """Return a readable ValueError for an html5lib parse error."""
    raw = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
    snippet = raw.strip()
    message = None
    if code == "unexpected-end-tag":
        name = data.get("name", "?")
        found = raw.find(f"</{name}")
        column = found + 1 if found >= 0 else column + 1
        message = (f"line {line_no}, column {column}: closing tag </{name}> has no matching "
                   f"opening tag. Check the tags around: {show(snippet)}")
    elif code == "expected-doctype-but-got-start-tag":
        message = "line 1: missing <!DOCTYPE html> at the top of the file."
    elif code == "unexpected-start-tag":
        message = (f"line {line_no}, column {column + 1}: unexpected <{data.get('name', '?')}> "
                   f"tag. Check tag nesting around: {show(snippet)}")
    elif code in ("eof-in-tag", "expected-closing-tag-but-got-eof"):
        message = f"line {line_no}: a tag is not closed before the end of the file: {show(snippet)}"
    elif code == "duplicate-attribute":
        message = (f"line {line_no}: duplicate attribute {show(data.get('name', ''))} on "
                   f"<{data.get('tag', '?')}>: {show(snippet)}")
    else:
        detail = ", ".join(f"{key}={value}" for key, value in (data or {}).items())
        message = (f"line {line_no}, column {column + 1}: HTML parse error {code}"
                   + (f" ({detail})" if detail else "") + f": {show(snippet)}")
    error = ValueError(message)
    error.line = line_no
    return error


def parse(source):
    source = re.sub(r"<!--.*?-->", lambda match: "\n" * match.group(0).count("\n"),
                    source, flags=re.S)
    parser = html5lib.HTMLParser(namespaceHTMLElements=False)
    doc = parser.parse(source)
    if parser.errors:
        pos, code, data = parser.errors[0]
        raise html_error(source.splitlines(), pos[0], pos[1], code, data)
    ids = [e.get("id") for e in doc.iter() if "id" in e.attrib]
    if len(ids) != len(set(ids)):
        repeated = sorted({value for value in ids if ids.count(value) > 1})
        raise ValueError("Duplicate id: " + ", ".join(show(value) for value in repeated)
                         + ". Every id must be unique.")
    for tag in ("title", "h1"):
        if not any(text(e) for e in doc.iter(tag)):
            raise ValueError(f"Missing <{tag}>: add a non-empty <{tag}> with text.")
    return doc


def link(doc, dest, title=None):
    anchors = [a for a in doc.iter("a") if a.get("href") in (dest, "./" + dest)]
    if not anchors:
        raise ValueError(f"Missing link to {dest}. Add <a href=\"{dest}\">...</a>.")
    if title is None:
        if not any(text(a) for a in anchors):
            raise ValueError(f"Link to {dest} has no text. Put text between <a> and </a>.")
        return
    if not any(text(a) == title for a in anchors):
        found = ", ".join(show(text(a)) for a in anchors)
        raise ValueError(f"Link to {dest} must contain the text {show(title)}; found {found}.")


def table(doc, expected):
    tables = list(doc.iter("table"))
    if not tables:
        raise ValueError("Missing <table>: add <thead><tr><th>Нэр</th><th>Он</th></tr></thead>"
                         " and <tbody> rows.")
    found_headers = []
    matching = []
    for element in tables:
        headers = [text(e) for e in element.findall("./thead/tr/th")]
        found_headers.append(headers)
        if headers == ["Нэр", "Он"]:
            rows = element.findall("./tbody/tr")
            values = [[text(c) for c in row.findall("td")] for row in rows]
            if values == expected:
                return rows
            matching.append(values)
    if not matching:
        headers_text = ", ".join(show(headers) for headers in found_headers)
        raise ValueError("Expected a <table> whose <thead><tr> has <th>Нэр</th><th>Он</th> "
                         f"(in that order); found <th> values: {headers_text}.")
    values = matching[0]
    detail = compare_rows(values, expected, "tbody row")
    if values != sorted(values, key=lambda row: row[1] if len(row) > 1 else "") \
            and sorted(values, key=lambda row: row[1] if len(row) > 1 else "") == expected:
        detail = "tbody rows are not in ascending Он order. " + detail
    raise ValueError("Table rows do not match the expected books. " + detail)


def form(doc, fields):
    forms = list(doc.iter("form"))
    require(len(forms) == 1, f"Expected exactly one <form>; found {len(forms)}.")
    node = forms[0]
    method = node.get("method", "get").lower()
    if method != "get" or node.get("action"):
        found = f"method={show(node.get('method', 'get'))}"
        if node.get("action"):
            found += f", action={show(node.get('action'))}"
        raise ValueError(f"Form must use <form method=\"get\"> without an action attribute; "
                         f"found {found}.")
    if not any(b.get("type", "submit").lower() == "submit" and "disabled" not in b.attrib
               for b in node.iter("button")):
        raise ValueError("Missing enabled submit button: add <button type=\"submit\">...</button> "
                         "inside the form.")
    for name, choices in fields.items():
        controls = [e for e in node.iter() if e.get("name") == name]
        if len(controls) != 1:
            raise ValueError(f"Form must have exactly one control with name={show(name)}; "
                             f"found {len(controls)}.")
        field = controls[0]
        if "disabled" in field.attrib:
            raise ValueError(f"Field name={show(name)} must not be disabled.")
        if not field.get("id"):
            raise ValueError(f"Field name={show(name)} needs an id, e.g. id={show(name)}, and a "
                             f"matching <label for={show(name)}>...</label>.")
        if not any(e.get("for") == field.get("id") and text(e) for e in doc.iter("label")):
            raise ValueError(f"Field name={show(name)} needs a non-empty "
                             f"<label for={show(field.get('id'))}>...</label>.")
        if choices is None:
            if field.tag != "input" or field.get("type", "text").lower() != "text":
                found = f"<{field.tag}" + (f" type={show(field.get('type'))}"
                                           if field.get("type") else "") + ">"
                raise ValueError(f"Expected <input type=\"text\" name={show(name)}>; found {found}.")
        else:
            options = [(o.get("value"), text(o)) for o in field.iter("option")]
            if field.tag != "select" or options != choices:
                if field.tag != "select":
                    raise ValueError(f"Expected <select name={show(name)}>; found <{field.tag}>.")
                expected_text = ", ".join(f"{show(value)}→{show(label)}" for value, label in choices)
                found_text = ", ".join(f"{show(value)}→{show(label)}" for value, label in options) or "none"
                raise ValueError(f"Select name={show(name)} options (value→label) must be: "
                                 f"{expected_text}. Found: {found_text}.")


def validate(day, files):
    for name in FILES[day]:
        if not name.endswith(".html"):
            check_filled(name, files[name])
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SEED.read_text().replace("SERIAL", "INTEGER"))
        authors = list(db.execute("SELECT CAST(id AS TEXT), name FROM author ORDER BY id"))
        def books(condition):
            return [list(row) for row in db.execute(
                "SELECT title, CAST(year AS TEXT) FROM book WHERE " + condition + " ORDER BY book.year")]
        catalog = books("year < 2010")
        search = books("title LIKE 'Цагаан%' AND author_id=1")
    for name in FILES[day]:
        if not name.endswith(".html"):
            continue
        try:
            doc = parse(files[name])
            if name == "catalog.html":
                rows = table(doc, catalog)
                expected_names = sorted(author for _, author in authors)
                lists = [sorted(text(li) for li in ul.findall("li")) for ul in doc.iter("ul")]
                if not any(found == expected_names for found in lists):
                    if not lists:
                        raise ValueError(f"Missing author list <ul>: add <li> for each author "
                                         f"{show(expected_names)}.")
                    found = lists[0]
                    detail = compare_sets(found, expected_names, "Author list")
                    if detail is None:
                        detail = (f"Author list has {len(found)} items; "
                                  f"expected {len(expected_names)}.")
                    raise ValueError(f"<ul> author list: {detail}")
                link(rows[0].findall("td")[0], "book-5.html", "Хөх тэнгэр")
                if day != "wednesday":
                    link(doc, "search.html")
            elif name == "book-5.html":
                link(doc, "catalog.html")
                headings = [text(h) for h in doc.iter("h1")]
                require("Хөх тэнгэр" in headings,
                        f"<h1> must be {show('Хөх тэнгэр')}; found {show(headings)}.")
                pairs = {(text(a), text(b)) for dl in doc.iter("dl")
                         for a, b in zip(dl, list(dl)[1:]) if a.tag == "dt" and b.tag == "dd"}
                wanted = {("Зохиолч", "Номин"), ("Он", "1987"), ("Төлөв", "Зээлэгдсэн")}
                if not wanted <= pairs:
                    missing = sorted(wanted - pairs)
                    raise ValueError(f"Missing <dt>/<dd> pair(s) {show(missing)} from <dl>; "
                                     f"found {show(sorted(pairs))}. Expected <dt>Зохиолч</dt>"
                                     f"<dd>Номин</dd>, <dt>Он</dt><dd>1987</dd>, "
                                     f"<dt>Төлөв</dt><dd>Зээлэгдсэн</dd>.")
                if day == "friday":
                    link(doc, "search.html")
            elif name == "member-form.html":
                form(doc, {"name": None, "phone": None})
            else:
                link(doc, "catalog.html")
                if day == "friday":
                    link(doc, "book-5.html")
                form(doc, {"title": None, "author": [("", "Бүгд")] + authors,
                           "status": [("", "Бүгд"), ("available", "Байгаа"), ("borrowed", "Зээлэгдсэн")]})
                table(doc, search)
        except ValueError as error:
            wrapped = ValueError(f"{name}: {error}")
            wrapped.file = name
            wrapped.line = getattr(error, "line", None)
            raise wrapped from error
    print(day, "HTML checks passed. SQL and observations require instructor review.")


USAGE = "Usage: python3 tools/pages.py students/<login>/week12/<day>"


def day_from_folder(folder):
    day = Path(folder).name.lower()
    if day not in FILES:
        sys.exit(USAGE)
    return day


if __name__ == "__main__":
    if len(sys.argv) == 2:
        day, folder = day_from_folder(sys.argv[1]), Path(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] in FILES:
        day, folder = sys.argv[1], Path(sys.argv[2])
    else:
        sys.exit(USAGE)
    try:
        validate(day, {name: (folder / name).read_text(encoding="utf8") for name in FILES[day]})
    except ValueError as error:
        line = getattr(error, "line", None)
        where = f" (line {line})" if line else ""
        sys.exit(f"{error}{where}")
