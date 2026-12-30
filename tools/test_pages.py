import unittest

from feedback import check_filled
from pages import day_from_folder, form, link, parse, table


class MarkupTests(unittest.TestCase):
    def page(self, content):
        return parse('<!doctype html><title>Test</title><h1>Test</h1>' + content)

    def test_field(self):
        field = '<form><label for="x">X</label><input id="x" name="q"><button>Go</button></form>'
        form(self.page(field), {"q": None})
        for bad in (field.replace('for="x"', 'for="y"'), field.replace('<form>', '<form method="post">')):
            with self.assertRaises(ValueError):
                form(self.page(bad), {"q": None})

    def test_table(self):
        doc = self.page('<table><thead><tr><th>Нэр</th><th>Он</th></tr></thead>'
                        '<tbody><tr><td>A</td><td>2000</td></tr></tbody></table>')
        table(doc, [["A", "2000"]])
        with self.assertRaises(ValueError):
            table(doc, [["A", "2001"]])

    def test_table_message_shows_expected_and_found(self):
        doc = self.page('<table><thead><tr><th>Нэр</th><th>Он</th></tr></thead>'
                        '<tbody><tr><td>A</td><td>2000</td></tr></tbody></table>')
        with self.assertRaises(ValueError) as caught:
            table(doc, [["A", "1999"]])
        message = str(caught.exception)
        self.assertIn("tbody row 1", message)
        self.assertIn("1999", message)
        self.assertIn("2000", message)

    def test_parse_error_reports_line_and_source(self):
        with self.assertRaises(ValueError) as caught:
            parse('<!doctype html>\n<title>T</title>\n<h1>T</h1>\n<!-- a\nb -->\n<p>x</a></p>')
        message = str(caught.exception)
        self.assertEqual(caught.exception.line, 6)
        self.assertIn("line 6", message)
        self.assertIn("</a>", message)
        self.assertIn("<p>x</a></p>", message)

    def test_day_from_folder(self):
        self.assertEqual(day_from_folder("students/bayaraaaa/week12/wednesday"), "wednesday")
        self.assertEqual(day_from_folder("students/x/week12/thursday/"), "thursday")
        for bad in ("students/x/week12/monday", "students/x/week12/tuesday", "notaday"):
            with self.assertRaises(SystemExit):
                day_from_folder(bad)

    def test_comments_are_ignored(self):
        doc = self.page('<!-- -- name |\n -- ---+ --><table><thead><tr><th>Нэр</th><th>Он</th></tr></thead>'
                        '<tbody><tr><td>A</td><td>2000</td></tr></tbody></table>')
        table(doc, [["A", "2000"]])
        with self.assertRaises(ValueError):
            self.page('<!-- unclosed comment')

    def test_links_and_ids(self):
        doc = self.page('<a href="./a.html">A</a>')
        link(doc, "a.html")
        with self.assertRaises(ValueError):
            link(doc, "b.html")
        with self.assertRaises(ValueError):
            self.page('<p id="a">A</p><p id="a">B</p>')

    def test_link_message_shows_found_text(self):
        doc = self.page('<a href="a.html">B</a>')
        with self.assertRaises(ValueError) as caught:
            link(doc, "a.html", "A")
        message = str(caught.exception)
        self.assertIn("A", message)
        self.assertIn("B", message)

    def test_select_message_lists_options(self):
        field = ('<form><label for="q">Q</label><select id="q" name="q">'
                 '<option value="1">A</option></select><button>Go</button></form>')
        with self.assertRaises(ValueError) as caught:
            form(self.page(field), {"q": [("", "Бүгд"), ("2", "B")]})
        message = str(caught.exception)
        self.assertIn("value→label", message)
        self.assertIn("2", message)
        self.assertIn("A", message)

    def test_todo_message_names_line(self):
        with self.assertRaises(ValueError) as caught:
            check_filled("README.md", "fine\n-- TODO: бичих\n")
        message = str(caught.exception)
        self.assertIn("README.md line 2", message)
        self.assertIn("TODO: бичих", message)
