import json
import unittest
from pathlib import Path

import dvdrental

ROOT = Path(__file__).resolve().parents[1]


def submission():
    files = {f"{level}.sql": "-- answer\n" for level in dvdrental.LEVELS}
    files["results.json"] = json.dumps(dvdrental.EXPECTED)
    return files


class DvdRental(unittest.TestCase):
    def test_valid_submission_passes(self):
        files = submission()
        dvdrental.validate(files)

    def test_rejects_empty_sql_file(self):
        files = submission()
        files["level-3.sql"] = "  \n"
        with self.assertRaises(ValueError) as caught:
            dvdrental.validate(files)
        self.assertIn("level-3.sql: add your SQL solution", str(caught.exception))

    def test_rejects_invalid_json(self):
        files = submission()
        files["results.json"] = "{not json"
        with self.assertRaises(ValueError) as caught:
            dvdrental.validate(files)
        self.assertIn("results.json: invalid JSON", str(caught.exception))

    def test_rejects_wrong_keys(self):
        files = submission()
        data = json.loads(files["results.json"])
        del data["level-5"]
        files["results.json"] = json.dumps(data)
        with self.assertRaises(ValueError) as caught:
            dvdrental.validate(files)
        self.assertIn("include exactly level-1 through level-5", str(caught.exception))

    def test_rejects_wrong_rows(self):
        files = submission()
        data = json.loads(files["results.json"])
        data["level-2"] = list(reversed(data["level-2"]))
        files["results.json"] = json.dumps(data)
        with self.assertRaises(ValueError) as caught:
            dvdrental.validate(files)
        self.assertIn("results.json: level-2 differs from the expected rows", str(caught.exception))

    def test_rejects_boolean_instead_of_number(self):
        files = submission()
        data = json.loads(files["results.json"])
        data["level-3"] = [[1, 8], [True, 6]]
        files["results.json"] = json.dumps(data)
        with self.assertRaises(ValueError):
            dvdrental.validate(files)


if __name__ == "__main__":
    unittest.main()
