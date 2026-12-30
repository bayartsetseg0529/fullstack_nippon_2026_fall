import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notify_discord as notify

DISCORD_ID = "123456789012345678"
PR = {
    "number": 42,
    "title": "W12D05 Friday",
    "html_url": "https://github.com/iCode-Academy/fullstack_nippon_2026_fall/pull/42",
    "user": {"login": "bayaraaaa"},
}
WEDNESDAY = [
    "students/bayaraaaa/week12/wednesday/catalog.html",
    "students/bayaraaaa/week12/wednesday/README.md",
]
LOG = "\n".join([
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:49.7375339Z \x1b[36;1mpython3 tools/check.py\x1b[0m",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:49.7402968Z shell: /usr/bin/bash -e {0}",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:49.7404142Z ##[endgroup]",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:50.5042500Z Defaulting to user installation because normal site-packages is not writeable",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:51.1527371Z Collecting html5lib==1.1",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:51.1655424Z   Downloading html5lib-1.1-py2.py3-none-any.whl.metadata (16 kB)",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:51.1693002Z Requirement already satisfied: six==1.17.0 in /usr/lib/python3/dist-packages (1.17.0)",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:52.1934437Z Successfully installed html5lib-1.1 webencodings-0.5.1",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:52.2672605Z Submit only catalog.html, README.md in students/bayaraaaa/week12/wednesday/.",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:52.2672605Z Missing files (add them and commit):",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:52.2672605Z   students/bayaraaaa/week12/wednesday/README.md",
    "Exercise tests\tUNKNOWN STEP\t2026-12-29T10:07:52.2715342Z ##[error]Process completed with exit code 1.",
])


class Helpers(unittest.TestCase):
    def test_logins_and_task(self):
        self.assertEqual(notify.student_logins(WEDNESDAY + ["README.md", "tools/check.py"]),
                         ["bayaraaaa"])
        self.assertEqual(notify.task_label(WEDNESDAY, "bayaraaaa"), "12-р долоо хоног · Лхагва")
        self.assertEqual(notify.task_label(["students/bob/week13/friday/x.sql"], "bob"),
                         "13-р долоо хоног · Баасан")
        self.assertEqual(notify.task_label(["students/bob/README.md"], "bob"), "")

    def test_detail_text_only_prefixes_when_file_missing(self):
        self.assertEqual(notify.detail_text("Complete return-book.sql", "students/a/week12/wednesday/return-book.sql"),
                         "students/a/week12/wednesday/return-book.sql: Complete return-book.sql")
        html = "catalog.html: line 25, column 24: closing tag </a> has no matching opening tag."
        self.assertEqual(notify.detail_text(html, "students/a/week12/wednesday/catalog.html", 25), html)
        self.assertEqual(notify.detail_text("", "a.html", 1), "")

    def test_parse_failed_log_skips_pip_noise(self):
        detail = notify.parse_failed_log(LOG)
        self.assertEqual(detail, "\n".join([
            "Submit only catalog.html, README.md in students/bayaraaaa/week12/wednesday/.",
            "Missing files (add them and commit):",
            "  students/bayaraaaa/week12/wednesday/README.md",
        ]))

    def test_parse_failed_log_reads_error_command(self):
        log = "\n".join([
            "Exercise tests\tstep\t2026-12-29T10:07:49.7375339Z python3 tools/check.py",
            "Exercise tests\tstep\t2026-12-29T10:07:49.7404142Z ##[endgroup]",
            "Exercise tests\tstep\t2026-12-29T10:07:52.2672605Z ::error title=Exercise tests,"
            "file=students/bob/week12/wednesday/return-book.sql,line=1::"
            "return-book.sql line 1 still contains TODO: \"-- TODO\".%0AReplace it.",
            "Exercise tests\tstep\t2026-12-29T10:07:52.2715342Z ##[error]Process completed with exit code 1.",
        ])
        self.assertEqual(
            notify.parse_failed_log(log),
            'return-book.sql line 1 still contains TODO: "-- TODO".\nReplace it.')

    def test_parse_failed_log_empty_when_no_message(self):
        self.assertIsNone(notify.parse_failed_log(
            "Exercise tests\tstep\t2026-12-29T10:07:52.2715342Z ##[error]Process completed with exit code 1."))


class Messages(unittest.TestCase):
    def test_failed_message_with_mention_and_detail(self):
        content, mentions = notify.build_failed(
            PR, "bayaraaaa", WEDNESDAY, "Missing files:\n  a.html", "https://example.com/run",
            {"bayaraaaa": DISCORD_ID})
        self.assertEqual(mentions, [DISCORD_ID])
        self.assertIn(f"<@{DISCORD_ID}>", content)
        self.assertIn("(`bayaraaaa`)", content)
        self.assertIn("❌ **Шалгалт амжилтгүй боллоо**", content)
        self.assertIn("12-р долоо хоног · Лхагва", content)
        self.assertIn("[#42 W12D05 Friday](https://github.com/iCode-Academy/fullstack_nippon_2026_fall/pull/42)", content)
        self.assertIn("Missing files:\n  a.html", content)
        self.assertIn("[Шалгалтын лог](https://example.com/run)", content)
        self.assertLessEqual(len(content), notify.LIMIT)

    def test_failed_message_without_discord_id_is_not_a_ping(self):
        content, mentions = notify.build_failed(PR, "bayaraaaa", WEDNESDAY, "", "", {})
        self.assertEqual(mentions, [])
        self.assertIn("`bayaraaaa` (Discord ID бүртгэгдээгүй)", content)
        self.assertIn(notify.FALLBACK, content)
        self.assertNotIn("<@", content)

    def test_failed_message_truncates_long_detail(self):
        content, _ = notify.build_failed(PR, "bayaraaaa", WEDNESDAY, "x" * 5000, "", {})
        self.assertLessEqual(len(content), notify.LIMIT)
        self.assertIn("…", content)
        self.assertTrue(content.endswith("```"))

    def test_merged_message_mentions_each_student(self):
        content, mentions = notify.build_merged(PR, ["bayaraaaa"], WEDNESDAY,
                                                {"bayaraaaa": DISCORD_ID})
        self.assertEqual(mentions, [DISCORD_ID])
        self.assertIn("✅ **Даалгавар нэгтгэгдлээ**", content)
        self.assertIn(f"<@{DISCORD_ID}> (`bayaraaaa`) — 12-р долоо хоног · Лхагва", content)
        self.assertIn("PR: [#42 W12D05 Friday]", content)

    def test_title_markdown_is_escaped(self):
        pr = dict(PR, title="Fix [x] (y)")
        content, _ = notify.build_merged(pr, ["bayaraaaa"], WEDNESDAY, {})
        self.assertIn("[#42 Fix \\[x\\] (y)]", content)


class FailureLookup(unittest.TestCase):
    def test_prefers_exercise_tests_annotation(self):
        annotation = {"annotation_level": "failure", "title": "Exercise tests",
                      "path": "students/a/week12/wednesday/catalog.html", "start_line": 25,
                      "message": "closing tag </a> has no matching opening tag."}
        responses = {
            "check-runs": {"check_runs": [
                {"id": 1, "name": "Exercise tests", "check_suite": {"id": 7}},
            ]},
            "check-runs/1/annotations": [annotation],
        }

        def fake_gh_json(*args):
            query = args[-1]
            if query.endswith("/annotations"):
                return responses["check-runs/1/annotations"]
            if "check-runs?" in query:
                return responses["check-runs"]
            return None

        with mock.patch.object(notify, "gh_json", side_effect=fake_gh_json), \
                mock.patch.object(notify, "failure_from_logs") as logs:
            detail = notify.failure_detail("o/r", 99, "abc", 7)
        logs.assert_not_called()
        self.assertEqual(
            detail,
            "students/a/week12/wednesday/catalog.html:25: closing tag </a> has no matching opening tag.")

    def test_ignores_runner_error_annotation_and_uses_logs(self):
        runner = {"annotation_level": "failure", "title": "", "path": ".github", "start_line": 24,
                  "message": "Process completed with exit code 1."}
        responses = [
            {"check_runs": [{"id": 1, "name": "Exercise tests", "check_suite": {"id": 7}}]},
            [runner],
        ]
        with mock.patch.object(notify, "gh_json", side_effect=responses):
            self.assertEqual(notify.fetch_annotations("o/r", "abc", 7), "")
        with mock.patch.object(notify, "fetch_annotations", return_value=""), \
                mock.patch.object(notify, "failure_from_logs", return_value="Submit exactly one day"):
            self.assertEqual(notify.failure_detail("o/r", 99, "abc", 7), "Submit exactly one day")

    def test_pr_number_falls_back_to_head_sha_lookup(self):
        run = {"event": "pull_request", "head_sha": "abc", "pull_requests": []}
        pulls = [{"number": 5, "head": {"sha": "abc"}}, {"number": 6, "head": {"sha": "zzz"}}]
        with mock.patch.object(notify, "gh_json", return_value=pulls):
            self.assertEqual(notify.pr_number_for_run("o/r", run), 5)
        self.assertEqual(notify.pr_number_for_run("o/r", {"event": "pull_request", "head_sha": "abc", "pull_requests": [{"number": 3}]}), 3)


class Run(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.users = self.dir / "discord_users.json"
        self.users.write_text(json.dumps({"bayaraaaa": DISCORD_ID}), encoding="utf8")

    def event(self, payload):
        path = self.dir / "event.json"
        path.write_text(json.dumps(payload), encoding="utf8")
        return str(path)

    def fake_gh(self, *args):
        joined = " ".join(args)
        if "pulls/42/files" in joined:
            return "\n".join(WEDNESDAY) + "\n"
        if "pulls/42" in joined:
            return json.dumps(PR)
        if "actions/runs" in joined and "/jobs" in joined:
            return json.dumps({"jobs": [{"id": 5, "name": "Exercise tests", "conclusion": "failure"}]})
        return ""

    def run_notify(self, event_path, extra=()):
        out = io.StringIO()
        with mock.patch.object(notify, "gh", side_effect=self.fake_gh), \
                mock.patch.object(notify, "post") as post, \
                redirect_stdout(out):
            code = notify.run(["--event", event_path, "--repo", "o/r",
                               "--discord-users", str(self.users), *extra],
                              env={"GITHUB_EVENT_NAME": ""})
        return code, out.getvalue(), post

    def test_dispatch_dry_run_failed(self):
        path = self.event({"inputs": {"event": "failed", "pr": "42", "detail": "catalog.html: line 25: bad tag"}})
        code, output, post = self.run_notify(path, ["--event-name", "workflow_dispatch", "--dry-run"])
        post.assert_not_called()
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertIn(f"<@{DISCORD_ID}> (`bayaraaaa`)", payload["content"])
        self.assertIn("catalog.html: line 25: bad tag", payload["content"])
        self.assertEqual(payload["allowed_mentions"], {"parse": [], "users": [DISCORD_ID]})

    def test_dispatch_posts_to_merged_webhook(self):
        path = self.event({"inputs": {"event": "merged", "pr": "42"}})
        out = io.StringIO()
        with mock.patch.object(notify, "gh", side_effect=self.fake_gh), \
                mock.patch.object(notify, "gh_json", return_value=PR), \
                mock.patch.object(notify, "post") as post, \
                redirect_stdout(out):
            code = notify.run(["--event", path, "--event-name", "workflow_dispatch",
                               "--repo", "o/r", "--discord-users", str(self.users)],
                              env={"GITHUB_EVENT_NAME": "workflow_dispatch",
                                   "DISCORD_WEBHOOK_MERGED": "https://discord.example/merged"})
        self.assertEqual(code, 0)
        post.assert_called_once()
        webhook, content, mentions = post.call_args[0]
        self.assertEqual(webhook, "https://discord.example/merged")
        self.assertIn("Даалгавар нэгтгэгдлээ", content)
        self.assertEqual(mentions, [DISCORD_ID])

    def test_workflow_run_success_is_skipped(self):
        path = self.event({"workflow_run": {"conclusion": "success", "id": 1}})
        code, output, post = self.run_notify(path, ["--event-name", "workflow_run"])
        post.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("nothing to send", output)

    def test_workflow_run_failure_uses_annotation(self):
        path = self.event({
            "workflow_run": {
                "conclusion": "failure", "id": 9, "head_sha": "abc",
                "check_suite_id": 7, "pull_requests": [{"number": 42}],
                "html_url": "https://github.com/o/r/actions/runs/9",
                "head_repository": {"full_name": "o/r"},
            },
        })
        with mock.patch.object(notify, "gh", side_effect=self.fake_gh), \
                mock.patch.object(notify, "gh_json") as gh_json, \
                mock.patch.object(notify, "post") as post, \
                mock.patch.object(notify, "failure_from_logs") as logs, \
                mock.patch.object(notify, "fetch_annotations", return_value="Missing README.md"), \
                redirect_stdout(io.StringIO()):
            gh_json.side_effect = [PR, {"jobs": []}, []]
            code = notify.run(["--event", path, "--event-name", "workflow_run",
                               "--repo", "o/r", "--discord-users", str(self.users)],
                              env={"GITHUB_EVENT_NAME": "workflow_run",
                                   "DISCORD_WEBHOOK_FAILED": "https://discord.example/failed"})
        self.assertEqual(code, 0)
        logs.assert_not_called()
        webhook, content, mentions = post.call_args[0]
        self.assertEqual(webhook, "https://discord.example/failed")
        self.assertIn("Missing README.md", content)
        self.assertIn("[Шалгалтын лог](https://github.com/o/r/actions/runs/9)", content)
        self.assertEqual(mentions, [DISCORD_ID])

    def test_pull_request_closed_without_merge_is_skipped(self):
        path = self.event({"pull_request": {"number": 42, "merged": False}})
        code, output, post = self.run_notify(path, ["--event-name", "pull_request_target"])
        post.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("without merging", output)

    def test_merge_into_other_branch_is_skipped(self):
        path = self.event({"pull_request": {"number": 42, "merged": True,
                                            "base": {"ref": "dev"}},
                           "repository": {"default_branch": "main"}})
        code, output, post = self.run_notify(path, ["--event-name", "pull_request_target"])
        post.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("not main", output)

    def test_maintenance_pr_is_skipped(self):
        path = self.event({"inputs": {"event": "merged", "pr": "42"}})
        files = "tools/check.py\nREADME.md\n"
        with mock.patch.object(notify, "gh", side_effect=self.fake_gh), \
                mock.patch.object(notify, "gh_json", return_value=PR), \
                mock.patch.object(notify, "gh", return_value=files), \
                mock.patch.object(notify, "post") as post, \
                redirect_stdout(io.StringIO()):
            code = notify.run(["--event", path, "--event-name", "workflow_dispatch",
                               "--repo", "o/r", "--discord-users", str(self.users)],
                              env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
        post.assert_not_called()
        self.assertEqual(code, 0)

    def test_missing_secret_fails_with_secret_name(self):
        path = self.event({"inputs": {"event": "merged", "pr": "42"}})
        with mock.patch.object(notify, "gh", return_value="\n".join(WEDNESDAY) + "\n"), \
                mock.patch.object(notify, "gh_json", return_value=PR), \
                redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as caught:
            notify.run(["--event", path, "--event-name", "workflow_dispatch",
                        "--repo", "o/r", "--discord-users", str(self.users)],
                       env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
        self.assertIn("DISCORD_WEBHOOK_MERGED", str(caught.exception))

    def test_post_sets_allowed_mentions(self):
        captured = {}

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["body"] = json.loads(request.data.decode("utf8"))
            return Response(b"")

        with mock.patch.object(notify.urllib.request, "urlopen", side_effect=fake_urlopen):
            notify.post("https://discord.example/hook", "hello", [DISCORD_ID])
        self.assertEqual(captured["url"], "https://discord.example/hook")
        self.assertEqual(captured["body"],
                         {"content": "hello",
                          "allowed_mentions": {"parse": [], "users": [DISCORD_ID]}})

    def test_post_names_a_client_user_agent(self):
        # Discord's Cloudflare returns HTTP 403 error 1010 for Python-urllib's
        # default User-Agent, so the post request must send our own.
        captured = {}

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout=None):
            captured.update({k.lower(): v for k, v in request.header_items()})
            return Response(b"")

        with mock.patch.object(notify.urllib.request, "urlopen", side_effect=fake_urlopen):
            notify.post("https://discord.example/hook", "hello", [])
        self.assertEqual(captured.get("user-agent"), notify.USER_AGENT)
        self.assertNotIn("python-urllib", captured.get("user-agent", "").lower())
        self.assertEqual(captured.get("content-type"), "application/json")


if __name__ == "__main__":
    unittest.main()
