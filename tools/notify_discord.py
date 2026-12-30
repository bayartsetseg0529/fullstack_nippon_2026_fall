"""Post student submission results (failed checks / merged PR) to Discord.

Called by .github/workflows/discord-notify.yml. The workflow runs on the
default branch of the base repository with repository secrets, so it can post
to Discord even for pull requests from forks. It never checks out or runs code
from a pull request: it only reads PR metadata, check annotations and logs.

Messages are written in Mongolian. A student is mentioned only when their
Discord user id is listed in tools/discord_users.json:

    {
      "bayaraaaa": "123456789012345678"
    }

To get a Discord user id: Discord Settings -> Advanced -> Developer Mode,
then right-click the student and choose "Copy User ID".
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

DAYS = {
    "monday": "Даваа",
    "tuesday": "Мягмар",
    "wednesday": "Лхагва",
    "thursday": "Пүрэв",
    "friday": "Баасан",
}
LIMIT = 2000
# Discord rejects Python's default "Python-urllib/3.x" User-Agent at its
# Cloudflare layer with HTTP 403 error code 1010, so name this client instead.
USER_AGENT = ("iCode-Course-Notifier/1.0 "
              "(+https://github.com/iCode-Academy/fullstack_nippon_2026_fall)")
FALLBACK = ("Шалгалт амжилтгүй болсон. Дэлгэрэнгүйг PR дээрх "
            "«Course exercises» шалгалтаас үзнэ үү.")
ANSI = re.compile(r"(?:\x1b|\^\[)\[[0-9;]*[A-Za-z]")
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[0-9:.]+Z ?")
PIP_NOISE = (
    "Defaulting to user installation",
    "Collecting ",
    "Downloading ",
    "Requirement already satisfied",
    "Installing collected packages",
    "Successfully installed",
)


def warn(message):
    print(message, file=sys.stderr)


def gh(*args):
    """Run the gh CLI; return stdout, or "" when the lookup fails."""
    try:
        return subprocess.check_output(
            ["gh", *args], text=True, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError) as error:
        warn(f"gh {args[0]} {args[1] if len(args) > 1 else ''} failed: {error}")
        return ""


def gh_json(*args):
    output = gh(*args)
    try:
        return json.loads(output) if output.strip() else None
    except json.JSONDecodeError:
        return None


def unescape(text):
    return text.replace("%0D", "\r").replace("%0A", "\n").replace("%25", "%")


def clean_line(raw):
    """Strip the job/step/timestamp/ANSI prefix from one Actions log line."""
    line = raw.split("\t")[-1]
    line = STAMP.sub("", line)
    line = ANSI.sub("", line)
    return line.rstrip()


def detail_text(message, path=None, line=None):
    """Combine a check message with its file position when it lacks one."""
    message = (message or "").strip()
    if not message:
        return ""
    if path and not _names_file(message, os.path.basename(path)):
        prefix = f"{path}:{line}" if line else path
        return f"{prefix}: {message}"
    return message


def _names_file(message, name):
    return (message.startswith(name) or f"{name}:" in message
            or f"{name} line " in message)


def parse_error_command(line):
    """Parse a workflow command like ::error file=a.html,line=3::message."""
    if not line.startswith("::error "):
        return None
    head, _, message = line[len("::error "):].partition("::")
    props = dict(part.split("=", 1) for part in head.split(",") if "=" in part)
    return detail_text(unescape(message), unescape(props.get("file", "")),
                       props.get("line"))


def parse_failed_log(log_text):
    """Extract the failure message from the Exercise tests job log."""
    lines = [clean_line(raw) for raw in log_text.splitlines()]
    start = 0
    for index, line in enumerate(lines):
        if line == "python3 tools/check.py":
            start = index + 1
    for index in range(start, len(lines)):
        if lines[index] == "##[endgroup]":
            start = index + 1
            break
    collected = []
    for line in lines[start:]:
        if line.startswith("##[error]Process completed") or line.startswith("Cleaning up orphan"):
            break
        stripped = line.strip()
        if not stripped or stripped.startswith(PIP_NOISE) or stripped.startswith("##[error]"):
            continue
        if line.startswith("::error "):
            detail = parse_error_command(line)
            if detail:
                return detail
            continue
        collected.append(line.rstrip())
    return "\n".join(collected).strip() or None


def fetch_annotations(repo, sha, suite_id=None):
    """Return the first failure annotation of the Exercise tests check run."""
    if not sha:
        return ""
    data = gh_json("api", "-H", "Accept: application/vnd.github+json",
                   f"repos/{repo}/commits/{sha}/check-runs?filter=all&per_page=100")
    for run in (data or {}).get("check_runs", []):
        if run.get("name") != "Exercise tests":
            continue
        suite = run.get("check_suite") or {}
        if suite_id and suite.get("id") not in (None, suite_id):
            continue
        annotations = gh_json("api", f"repos/{repo}/check-runs/{run['id']}/annotations")
        for annotation in annotations or []:
            if annotation.get("annotation_level") != "failure":
                continue
            message = annotation.get("message") or ""
            if message.startswith("Process completed with exit code"):
                continue  # added by the runner, not by our tests
            if annotation.get("title") != "Exercise tests" and not annotation.get("title"):
                continue
            text = detail_text(message, annotation.get("path"),
                               annotation.get("start_line"))
            if text:
                return text
    return ""


def failure_from_logs(repo, run_id):
    if not run_id:
        return ""
    data = gh_json("api", f"repos/{repo}/actions/runs/{run_id}/jobs")
    for job in (data or {}).get("jobs", []):
        if job.get("name") == "Exercise tests" and job.get("conclusion") == "failure":
            log = gh("run", "view", str(run_id), "--repo", repo,
                     "--job", str(job["id"]), "--log-failed")
            if log:
                return parse_failed_log(log) or ""
    return ""


def failure_detail(repo, run_id, sha, suite_id=None):
    """Prefer the PR annotation; fall back to parsing the failed job log."""
    return fetch_annotations(repo, sha, suite_id) or failure_from_logs(repo, run_id)


def pr_number_for_run(repo, run):
    pull_requests = run.get("pull_requests") or []
    if pull_requests:
        return pull_requests[0].get("number")
    sha = run.get("head_sha")
    if run.get("event") != "pull_request" or not sha:
        return None
    for pull in gh_json("api", f"repos/{repo}/commits/{sha}/pulls") or []:
        if (pull.get("head") or {}).get("sha") == sha:
            return pull.get("number")
    return None


def student_logins(paths):
    logins = set()
    for path in paths:
        parts = path.split("/")
        if len(parts) >= 2 and parts[0] == "students" and parts[1]:
            logins.add(parts[1])
    return sorted(logins)


def task_label(paths, login):
    for path in paths:
        parts = path.split("/")
        if len(parts) >= 4 and parts[0] == "students" and parts[1] == login:
            week, day = parts[2], parts[3]
            match = re.fullmatch(r"week0*(\d+)", week)
            if match and day in DAYS:
                return f"{match.group(1)}-р долоо хоног · {DAYS[day]}"
    return ""


def student_line(login, discord_ids, task=""):
    user_id = str(discord_ids.get(login, "")).strip()
    if user_id:
        line = f"Оюутан: <@{user_id}> (`{login}`)"
    else:
        line = f"Оюутан: `{login}` (Discord ID бүртгэгдээгүй)"
    if task:
        line += f" — {task}"
    return line, (user_id or None)


def pr_title(pr):
    title = " ".join((pr.get("title") or "").split())[:80]
    return re.sub(r"([\[\]])", r"\\\1", title)


def pr_link(pr):
    title = pr_title(pr)
    label = f"#{pr['number']} {title}".strip()
    return f"PR: [{label}]({pr.get('html_url', '')})"


def fit(text):
    if len(text) <= LIMIT:
        return text
    return text[:LIMIT - 1].rstrip() + "…"


def build_merged(pr, logins, files, discord_ids):
    lines = ["✅ **Даалгавар нэгтгэгдлээ**"]
    mentions = []
    for login in logins:
        line, user_id = student_line(login, discord_ids, task_label(files, login))
        lines.append(line)
        if user_id:
            mentions.append(user_id)
    lines.append(pr_link(pr))
    return fit("\n".join(lines)), mentions


def build_failed(pr, login, files, detail, run_url, discord_ids):
    who, user_id = student_line(login, discord_ids, task_label(files, login))
    mentions = [user_id] if user_id else []
    header = [
        "❌ **Шалгалт амжилтгүй боллоо**",
        who,
        pr_link(pr),
        "",
        "**Алдааны мэдээлэл:**",
        "```",
    ]
    footer = ["```"]
    if run_url:
        footer.append(f"[Шалгалтын лог]({run_url})")
    detail = (detail or FALLBACK).strip().replace("```", "'''")
    head = "\n".join(header) + "\n"
    tail = "\n" + "\n".join(footer)
    room = LIMIT - len(head) - len(tail)
    if len(detail) > room:
        detail = detail[:max(room - 1, 0)].rstrip() + "…"
    return fit(head + detail + tail), mentions


def post(webhook_url, content, mentions):
    payload = {
        "content": content,
        "allowed_mentions": {"parse": [], "users": mentions},
    }
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf8", "replace")[:300]
        raise RuntimeError(f"Discord rejected the message: HTTP {error.code} {body}")


def load_discord_users(path):
    try:
        with open(path, encoding="utf8") as handle:
            users = json.load(handle)
        return users if isinstance(users, dict) else {}
    except (OSError, json.JSONDecodeError) as error:
        warn(f"Cannot read {path}: {error}")
        return {}


def latest_failed_run(repo, sha):
    data = gh_json("api", f"repos/{repo}/actions/workflows/exercises.yml/runs"
                          f"?head_sha={sha}&per_page=20")
    for run in (data or {}).get("workflow_runs", []):
        if run.get("conclusion") == "failure":
            return run
    return {}


def event_name_for(payload, env):
    if env.get("GITHUB_EVENT_NAME"):
        return env["GITHUB_EVENT_NAME"]
    if "workflow_run" in payload:
        return "workflow_run"
    if "pull_request" in payload:
        return "pull_request_target"
    if "inputs" in payload:
        return "workflow_dispatch"
    return ""


def run(argv=None, env=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", help="event payload JSON file (defaults to GITHUB_EVENT_PATH)")
    parser.add_argument("--event-name", help="override the event name")
    parser.add_argument("--repo", help="owner/name (defaults to GITHUB_REPOSITORY)")
    parser.add_argument("--dry-run", action="store_true", help="print instead of posting")
    parser.add_argument("--discord-users", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "discord_users.json"))
    parser.add_argument("--json", dest="print_json", action="store_true",
                        help="print the built message and exit")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env

    event_path = args.event or env.get("GITHUB_EVENT_PATH")
    payload = {}
    if event_path:
        with open(event_path, encoding="utf8") as handle:
            payload = json.load(handle)
    event_name = args.event_name or event_name_for(payload, env)
    repo = args.repo or env.get("GITHUB_REPOSITORY") or (payload.get("repository") or {}).get("full_name", "")
    dry_run = args.dry_run or args.print_json

    inputs = payload.get("inputs") or {}
    dispatch = event_name == "workflow_dispatch"
    run_id = sha = suite_id = run_url = ""
    detail = ""
    if event_name == "workflow_run":
        workflow_run = payload.get("workflow_run") or {}
        if workflow_run.get("conclusion") != "failure":
            print("Workflow run did not fail; nothing to send.")
            return 0
        kind = "failed"
        pr_number = pr_number_for_run(repo, workflow_run)
        run_id = workflow_run.get("id")
        sha = workflow_run.get("head_sha")
        suite_id = workflow_run.get("check_suite_id")
        run_url = workflow_run.get("html_url") or ""
    elif event_name == "pull_request_target":
        pull = payload.get("pull_request") or {}
        if not pull.get("merged"):
            print("Pull request was closed without merging; nothing to send.")
            return 0
        default_branch = (payload.get("repository") or {}).get("default_branch", "main")
        base_ref = (pull.get("base") or {}).get("ref")
        if base_ref and base_ref != default_branch:
            print(f"Pull request was merged into {base_ref}, not {default_branch}; nothing to send.")
            return 0
        kind = "merged"
        pr_number = pull.get("number")
    elif dispatch:
        kind = "failed" if inputs.get("event") == "failed" else "merged"
        pr_number = int(inputs.get("pr") or 0)
        detail = str(inputs.get("detail") or "")
        dry_run = dry_run or str(inputs.get("dry_run")).lower() == "true"
    else:
        print(f"Unsupported event {event_name!r}; nothing to send.")
        return 0

    if not pr_number:
        print("No pull request found for this event; nothing to send.")
        return 0
    pr = gh_json("api", f"repos/{repo}/pulls/{pr_number}")
    if not pr:
        print(f"Cannot read PR #{pr_number}; nothing to send.")
        return 0
    files = [line for line in gh("api", "--paginate",
                                 f"repos/{repo}/pulls/{pr_number}/files",
                                 "--jq", ".[].filename").splitlines() if line.strip()]
    logins = student_logins(files)
    if not logins:
        print(f"PR #{pr_number} does not change a student folder; nothing to send.")
        return 0

    discord_ids = load_discord_users(args.discord_users)
    author = (pr.get("user") or {}).get("login", "")
    if kind == "failed":
        login = author if author in logins else logins[0]
        if not detail:
            if dispatch:
                latest = latest_failed_run(repo, (pr.get("head") or {}).get("sha"))
                run_id = latest.get("id")
                sha = latest.get("head_sha") or (pr.get("head") or {}).get("sha")
                suite_id = latest.get("check_suite_id")
                run_url = latest.get("html_url") or ""
            detail = failure_detail(repo, run_id, sha, suite_id)
        content, mentions = build_failed(pr, login, files, detail, run_url, discord_ids)
        webhook = env.get("DISCORD_WEBHOOK_FAILED", "")
        secret_name = "DISCORD_WEBHOOK_FAILED"
    else:
        content, mentions = build_merged(pr, logins, files, discord_ids)
        webhook = env.get("DISCORD_WEBHOOK_MERGED", "")
        secret_name = "DISCORD_WEBHOOK_MERGED"

    message = {"content": content, "allowed_mentions": {"parse": [], "users": mentions}}
    if dry_run:
        print(json.dumps(message, ensure_ascii=False, indent=2))
        return 0
    if not webhook:
        raise SystemExit(f"Repository secret {secret_name} is not set.")
    post(webhook, content, mentions)
    print(f"Posted PR #{pr_number} ({kind}) to Discord.")
    return 0


def main():
    try:
        return run()
    except RuntimeError as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    sys.exit(main())
