import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check
import dvdrental

WEDNESDAY = ("catalog.html", "book-5.html", "return-book.sql", "README.md")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


class CheckMessages(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name)
        git(repo, "init", "-q")
        git(repo, "config", "user.email", "test@example.com")
        git(repo, "config", "user.name", "Test")
        self.write(repo, "students/bob/week12/wednesday/README.md", "base\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "base")
        self.base = git(repo, "rev-parse", "HEAD")
        return repo

    def write(self, repo, path, content):
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf8")

    def commit_pr(self, repo, files, deletes=()):
        for path, content in files.items():
            self.write(repo, path, content)
        for path in deletes:
            (repo / path).unlink()
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "submission")
        target = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-q", "--detach", self.base)
        return target

    def run_check(self, repo, target, author="alice", fork="true"):
        env = {"GITHUB_SHA": target, "AUTHOR": author, "FORK": fork, "GITHUB_ACTIONS": "true"}
        output = io.StringIO()
        cwd = os.getcwd()
        try:
            os.chdir(repo)
            with mock.patch.dict(os.environ, env), redirect_stdout(output):
                check.check()
        finally:
            os.chdir(cwd)
        return output.getvalue()

    def failing(self, repo, target, author="alice", fork="true"):
        output = io.StringIO()
        cwd = os.getcwd()
        try:
            os.chdir(repo)
            with mock.patch.dict(os.environ, {"GITHUB_SHA": target, "AUTHOR": author,
                                              "FORK": fork, "GITHUB_ACTIONS": "true"}), \
                    redirect_stdout(output), self.assertRaises(SystemExit) as caught:
                check.check()
        finally:
            os.chdir(cwd)
        return str(caught.exception), output.getvalue()

    def test_unexpected_and_missing_files_are_listed(self):
        repo = self.make_repo()
        files = {f"students/alice/week12/wednesday/{name}": "x\n" for name in WEDNESDAY[:2]}
        files["students/bob/week12/wednesday/README.md"] = "changed\n"
        target = self.commit_pr(repo, files)
        message, output = self.failing(repo, target)
        self.assertIn("Missing files", message)
        self.assertIn("return-book.sql", message)
        self.assertIn("README.md", message)
        self.assertIn("Unexpected changes", message)
        self.assertIn("modified students/bob/week12/wednesday/README.md", message)
        self.assertIn("::error title=Exercise tests", output)

    def test_deleted_other_student_file_is_named(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, {"students/alice/week12/wednesday/catalog.html": "x"},
                                deletes=["students/bob/week12/wednesday/README.md"])
        message, _ = self.failing(repo, target)
        self.assertIn("deleted students/bob/week12/wednesday/README.md", message)

    def test_multiple_days_list_both_days(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, {
            "students/alice/week12/wednesday/catalog.html": "x",
            "students/alice/week12/thursday/catalog.html": "x",
        })
        message, _ = self.failing(repo, target)
        self.assertIn("more than one day", message)
        self.assertIn("week12/wednesday/", message)
        self.assertIn("week12/thursday/", message)
        self.assertIn("students/alice/week12/thursday/catalog.html", message)

    def test_wrong_login_folder_explains_author(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, {"students/bob/week12/wednesday/README.md": "mine\n"})
        message, _ = self.failing(repo, target, author="alice")
        self.assertIn("students/bob/", message)
        self.assertIn("GitHub login is alice", message)

    def test_html_error_annotates_file_and_line(self):
        repo = self.make_repo()
        prefix = "students/alice/week12/wednesday/"
        target = self.commit_pr(repo, {
            prefix + "catalog.html": "<!doctype html>\n<html>\n<head><title>Каталог</title></head>\n"
                                     "<body>\n<h1>Каталог</h1>\n<p>x</a></p>\n</body>\n</html>\n",
            prefix + "book-5.html": "x\n",
            prefix + "return-book.sql": "BEGIN;\nCOMMIT;\n",
            prefix + "README.md": "ok\n",
        })
        message, output = self.failing(repo, target)
        self.assertIn("catalog.html: line 6", message)
        self.assertIn("closing tag </a>", message)
        self.assertIn("::error title=Exercise tests,file=students/alice/week12/wednesday/"
                      "catalog.html,line=6::", output)

    def test_same_repo_maintenance_pr_passes(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, {"docs/note.md": "maintenance\n"})
        output = self.run_check(repo, target, author="khangaikhuu", fork="false")
        self.assertIn("Course maintenance PR", output)

    def test_same_repo_teacher_fix_uses_student_folder(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, {"students/bob/week12/wednesday/README.md": "fixed\n"})
        message, _ = self.failing(repo, target, author="khangaikhuu", fork="false")
        self.assertIn("Missing files", message)
        self.assertIn("students/bob/week12/wednesday/", message)
        self.assertNotIn("khangaikhuu", message)

    def dvd_files(self, folder="students/alice/week13/dvdrental"):
        files = {f"{folder}/{name}.sql": "-- answer\n" for name in ("level-1", "level-2",
                                                                    "level-3", "level-4", "level-5")}
        files[f"{folder}/results.json"] = json.dumps(dvdrental.EXPECTED)
        return files

    def test_week13_dvdrental_submission_passes(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, self.dvd_files())
        output = self.run_check(repo, target)
        self.assertIn("W13DVD: five SQL files and ordered results verified", output)

    def test_week13_dvdrental_wrong_result_is_annotated(self):
        repo = self.make_repo()
        files = self.dvd_files()
        files["students/alice/week13/dvdrental/results.json"] = json.dumps({})
        target = self.commit_pr(repo, files)
        message, output = self.failing(repo, target)
        self.assertIn("include exactly level-1 through level-5", message)
        self.assertIn("::error title=Exercise tests,file=students/alice/week13/dvdrental/"
                      "results.json::", output)

    def test_week13_dvdrental_needs_exact_files(self):
        repo = self.make_repo()
        files = self.dvd_files()
        del files["students/alice/week13/dvdrental/level-5.sql"]
        target = self.commit_pr(repo, files)
        message, _ = self.failing(repo, target)
        self.assertIn("Missing files", message)
        self.assertIn("students/alice/week13/dvdrental/level-5.sql", message)

    def test_dvdrental_is_only_a_week13_submission(self):
        repo = self.make_repo()
        target = self.commit_pr(repo, self.dvd_files("students/alice/week12/dvdrental"))
        message, _ = self.failing(repo, target)
        self.assertIn("students/alice/week13/dvdrental/", message)


if __name__ == "__main__":
    unittest.main()
