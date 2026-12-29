"""Check static student output against the trusted Week 13 library.

Each student login has a placement in tools/students.json (tier a/b/c) and a
per-login seed in exercises/week13/seeds/. The seed and tier always come from
the base branch, never from the student's submission.
"""
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from feedback import check_filled, compare_rows, compare_sets, require, show
from pages import parse, table, text

ROOT = Path(__file__).resolve().parents[1]
SEED_DIR = ROOT / "exercises/week13/seeds"
ROSTER = json.loads((ROOT / "tools/students.json").read_text(encoding="utf8"))
TASKS = {
    "monday": ("library-4.sql", "catalog.html", "unique", "check"),
    "tuesday": ("joins.sql", "cards.html", "join", "left join"),
    "wednesday": ("aggregates.sql", "cards.html", "group by", "having"),
    "thursday": ("report.sql", "report.html", "group by", "having"),
    "friday": ("mismatch.sql", "report.html", "select", "is null"),
}
FILES = {day: (*task[:2], "style.css", "README.md") for day, task in TASKS.items()}


def compact(source):
    return " ".join(source.lower().split())


def media_spans(css):
    spans = []
    for match in re.finditer(r"@media([^{]*)\{", css):
        depth, index = 1, match.end()
        while index < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[index], 0)
            index += 1
        if depth == 0:
            spans.append((match.group(1), css[match.end():index - 1], match.start(), index))
    return spans


def media_rules(css, width):
    return " ".join(body for condition, body, _, _ in media_spans(css)
                    if re.search(r"max-width\s*:\s*" + str(width) + r"px\b", condition))


def check_css(day, css, tier):
    css = re.sub(r"/\*.*?\*/", "", css.lower(), flags=re.S)
    require(css.count("{") == css.count("}"),
            f"style.css: check CSS braces. There are {css.count('{')} '{{' and "
            f"{css.count('}')} '}}' characters.")
    base = css
    for _, _, start, end in reversed(media_spans(css)):
        base = base[:start] + base[end:]

    def rule(selector, props, source=base):
        blocks = re.findall(re.escape(selector) + r"\s*\{([^{}]*)\}", source)
        values = {}
        for block in blocks:
            for decl in block.split(";"):
                key, sep, value = decl.partition(":")
                if sep:
                    values[key.strip()] = compact(value)
        for key, expected in props.items():
            actual = values.get(key)
            if not actual:
                wanted = expected or "a value"
                raise ValueError(f"style.css: add {key}: {wanted} inside the {selector} rule.")
            if expected and actual != expected:
                raise ValueError(f"style.css: {selector} {key} must be {show(expected)}; "
                                 f"found {show(actual)}.")

    if day == "monday":
        rule(".borrowed", {"color": None})
        return
    rule(".card", {"padding": "16px"})
    if day != "tuesday":
        rule(".cards", {"display": "flex", "flex-wrap": "wrap", "gap": None})
    if day in ("thursday", "friday"):
        narrow = media_rules(css, 600)
        require(narrow, "style.css: add an @media (max-width: 600px) block with "
                        ".cards { flex-direction: column; }")
        rule(".cards", {"flex-direction": "column"}, narrow)
    if day == "thursday" and tier == "c":
        small = media_rules(css, 360)
        require(small, "style.css: add an @media (max-width: 360px) block with "
                       ".card { padding: 8px; } for your tier")
        rule(".card", {"padding": "8px"}, small)


def check_page(day, doc, db, tier):
    if not any(e.get("href") in ("style.css", "./style.css") and
               "stylesheet" in e.get("rel", "").lower().split() for e in doc.iter("link")):
        found = [(e.get("rel"), e.get("href")) for e in doc.iter("link")]
        raise ValueError("Missing stylesheet link: add <link rel=\"stylesheet\" "
                         f"href=\"style.css\"> in <head>; found {show(found) if found else 'no <link>'}.")
    if day == "monday":
        books = list(db.execute("SELECT title, year, borrowed FROM book WHERE year < 2010 ORDER BY year"))
        rows = table(doc, [[t, str(y)] for t, y, _ in books])
        for row, (title, _, borrowed) in zip(rows, books):
            has_class = "borrowed" in row.get("class", "").split()
            if has_class != bool(borrowed):
                expected = 'class="borrowed"' if borrowed else "no borrowed class"
                raise ValueError(f"Row for {show(title)} must have {expected} because the seed "
                                 f"has borrowed={int(bool(borrowed))}.")
        return

    cards = [e for e in doc.iter("article") if "card" in e.get("class", "").split()]
    if not cards:
        raise ValueError("No <article class=\"card\"> elements found. Build one card per row "
                         "from your query using <article class=\"card\">.")
    if day != "tuesday":
        groups = [[c for c in parent if c in cards] for parent in doc.iter()
                  if "cards" in parent.get("class", "").split()]
        expected_groups = [cards[:3], cards[3:]] if day == "wednesday" else [cards]
        if groups != expected_groups:
            expected_sizes = [len(group) for group in expected_groups]
            found_sizes = [len(group) for group in groups]
            raise ValueError("<div class=\"cards\"> must contain the cards as direct children: "
                             f"expected {len(expected_groups)} group(s) of {expected_sizes} cards; "
                             f"found {len(groups)} group(s) of {found_sizes} "
                             f"({len(cards)} cards total).")
    actual = [[text(child) for child in card if child.tag in ("h3", "p")] for card in cards]
    if day in ("tuesday", "wednesday"):
        rows = db.execute("""SELECT b.title, a.name, c.name FROM book b
            JOIN author a ON b.author_id=a.id JOIN category c ON b.category_id=c.id
            WHERE b.borrowed ORDER BY b.title""")
        expected = [[t, f"Зохиолч: {a}", f"Ангилал: {c}"] for t, a, c in rows]
        if day == "wednesday":
            categories = db.execute("""SELECT c.name, COUNT(*), SUM(b.pages),
                CAST(AVG(b.pages) AS INTEGER) FROM book b
                JOIN category c ON b.category_id=c.id GROUP BY c.id ORDER BY c.name""")
            for name, n, total, avg in categories:
                card = [name, f"Ном: {n}", f"Нийт хуудас: {total}"]
                if tier == "c":
                    card.append(f"Дундаж: {avg}")
                expected.append(card)
    else:
        rows = db.execute("""SELECT a.name, COUNT(*), SUM(b.pages), CAST(AVG(b.pages) AS INTEGER)
            FROM book b JOIN author a ON b.author_id=a.id GROUP BY a.id ORDER BY a.name""")
        expected = [[a, f"Ном: {n}", f"Нийт хуудас: {s}", f"Дундаж: {avg}"] for a, n, s, avg in rows]
    if actual != expected:
        detail = compare_rows(actual, expected, "Card")
        raise ValueError("Card <h3> and <p> text must match the query result in order. " + detail)
    if day == "tuesday" and tier == "c":
        section = next((e for e in doc.iter("section") if e.get("id") == "no-borrowed"), None)
        require(section is not None,
                "Add <section id=\"no-borrowed\"> for the authors with no borrowed books.")
        listing = next((e for e in section.iter("ul")), None)
        require(listing is not None,
                "Add a <ul> with one <li> per author inside <section id=\"no-borrowed\">.")
        found = [text(li) for li in listing if li.tag == "li"]
        expected_names = [name for (name,) in db.execute("""SELECT a.name FROM author a
            LEFT JOIN book b ON b.author_id=a.id AND b.borrowed
            GROUP BY a.id HAVING COUNT(b.id)=0 ORDER BY a.name""")]
        if found != expected_names:
            detail = compare_sets(found, expected_names, "no-borrowed authors")
            if detail is None:
                detail = (f"no-borrowed authors: expected {len(expected_names)} items, "
                          f"found {len(found)}.")
            raise ValueError(f"<section id=\"no-borrowed\"> list does not match the LEFT JOIN "
                             f"result: {detail}")


def check_extra(day, files, tier, sql):
    if tier != "c":
        return
    if day == "monday":
        require(re.search(r"check\s*\(\s*year\s+between\s+1900\s+and\s+2026\s*\)", sql),
                "library-4.sql: add CHECK (year BETWEEN 1900 AND 2026) to the year column.")
    elif day == "wednesday":
        require(re.search(r"\bavg\b", sql),
                "aggregates.sql: include an AVG(...) calculation in the query.")
    elif day == "friday":
        require(re.search(r"\bbegin\b", sql) and re.search(r"\brollback\b", sql),
                "mismatch.sql: add a BEGIN ... ROLLBACK transaction test.")


def validate(day, files, author):
    require(author in ROSTER,
            f"Unknown student login {show(author)}. Known logins in tools/students.json: "
            + ", ".join(sorted(ROSTER)) + ".")
    tier = ROSTER[author]["tier"]
    seed_path = ROOT / ROSTER[author]["seed"]
    sql_file, html_file, *keywords = TASKS[day]
    for name in FILES[day]:
        check_filled(name, files[name])
    sql = compact(re.sub(r"--[^\n]*|/\*.*?\*/", "", files[sql_file], flags=re.S))
    for keyword in keywords:
        if not re.search(r"\b" + keyword + r"\b", sql):
            error = ValueError(f"{sql_file}: query must contain {keyword.upper()}.")
            error.file = sql_file
            raise error
    try:
        check_extra(day, files, tier, sql)
    except ValueError as error:
        error.file = sql_file
        raise
    try:
        check_css(day, files["style.css"], tier)
    except ValueError as error:
        error.file = "style.css"
        raise
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(seed_path.read_text(encoding="utf8").replace("SERIAL", "INTEGER"))
        try:
            check_page(day, parse(files[html_file]), db, tier)
        except ValueError as error:
            wrapped = ValueError(f"{html_file}: {error}")
            wrapped.file = html_file
            wrapped.line = getattr(error, "line", None)
            raise wrapped from error
    print("HTML, CSS and SQL keyword checks passed. Teacher reviews SQL results and layout.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 tools/week13.py <day> students/<login>/week13/<day>")
    day = sys.argv[1]
    folder = Path(sys.argv[2])
    parts = folder.as_posix().split("/")
    if day not in FILES or len(parts) != 4 or parts[0] != "students" or parts[2] != "week13":
        sys.exit("Usage: python3 tools/week13.py <day> students/<login>/week13/<day>")
    try:
        validate(day, {name: (folder / name).read_text(encoding="utf8") for name in FILES[day]},
                 parts[1])
    except ValueError as error:
        sys.exit(str(error))
