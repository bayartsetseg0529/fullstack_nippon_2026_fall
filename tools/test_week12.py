import unittest

from week12 import Catalog, validate


class Tuesday(unittest.TestCase):
    def test_unclosed_tag_reports_line(self):
        files = {"queries.sql": "SELECT title, year FROM book WHERE year < 2010 ORDER BY year",
                 "catalog.html": "<ul><li>a</li>", "README.md": "ok"}
        with self.assertRaises(ValueError) as caught:
            validate(files)
        message = str(caught.exception)
        self.assertIn("line 1", message)
        self.assertIn("opening tag <ul> is never closed", message)

    def test_closing_tag_mismatch_reports_line(self):
        page = Catalog()
        with self.assertRaises(ValueError) as caught:
            page.feed("<ul>\n<li>a</td></li>\n</ul>")
        message = str(caught.exception)
        self.assertIn("line 2", message)
        self.assertIn("</td>", message)
        self.assertIn("<li>", message)

    def test_sql_error_keeps_sqlite_message(self):
        files = {"queries.sql": "SELECT nope FROM book", "catalog.html": "<p>x</p>", "README.md": "ok"}
        with self.assertRaises(ValueError) as caught:
            validate(files)
        self.assertIn("no such column: nope", str(caught.exception))

    def test_sql_rows_show_expected_and_found(self):
        files = {"queries.sql": "SELECT title FROM book WHERE year < 2010 ORDER BY year",
                 "catalog.html": "<p>x</p>", "README.md": "ok"}
        with self.assertRaises(ValueError) as caught:
            validate(files)
        message = str(caught.exception)
        self.assertIn("queries.sql row 1", message)
        self.assertIn("expected", message)
        self.assertIn("found", message)
