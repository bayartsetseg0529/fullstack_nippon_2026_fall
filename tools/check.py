"""Validate the PR merge tree using tests from the base branch."""
import os
import subprocess
import sys

WEEKS = ("week12", "week13")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")
# Extra single submissions that are not weekdays (week13/dvdrental is one PR).
EXTRA = (("week13", "dvdrental"),)
STATUS = {"A": "added", "M": "modified", "D": "deleted", "T": "type changed"}


def git(*args):
    return subprocess.check_output(["git", *args])


def escape_annotation(text):
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotate(message, path=None, line=None):
    """Show the failure on the PR check when running in GitHub Actions."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    props = ["title=Exercise tests"]
    if path:
        props.append("file=" + escape_annotation(path))
    if line:
        props.append("line=" + str(line))
    print("::error " + ",".join(props) + "::" + escape_annotation(message))


def fail(message, path=None, line=None):
    annotate(message, path, line)
    sys.exit(message)


def changed_files(base, target):
    """Return {path: status letter} for files changed between two commits."""
    fields = [part.decode("utf8", "replace")
              for part in git("diff", "--no-renames", "--name-status", "-z", base, target).split(b"\0")
              if part]
    changes = {}
    for index in range(0, len(fields) - 1, 2):
        state, path = fields[index], fields[index + 1]
        if path.rsplit("/", 1)[-1] == ".DS_Store":
            continue
        changes[path] = state[:1]
    return changes


def describe(changes, paths):
    return "\n".join(f"  {STATUS.get(changes[path], changes[path])} {path}" for path in paths)


def check():
    target = os.environ["GITHUB_SHA"]
    author = os.environ["AUTHOR"]
    fork = os.environ["FORK"] != "false"
    changes = changed_files("HEAD", target)

    student_paths = [path for path in changes if path.startswith("students/")]
    if not fork and not student_paths:
        print("Course maintenance PR. No student submissions changed.")
        return
    if not changes:
        fail("The PR has no changed files compared with the base branch. Commit and push "
             "your files under students/<your-login>/weekNN/<day>/.")

    if fork:
        login = author
        own = [path for path in changes if path.startswith(f"students/{login}/")]
        if not own:
            if not student_paths:
                fail("Submit your files inside students/" + login + "/weekNN/<day>/. Changed "
                     "files:\n" + describe(changes, sorted(changes))
                     + "\nOnly files inside your own folder may be changed.")
            logins = sorted({path.split("/")[1] for path in student_paths if len(path.split("/")) > 1})
            folded = [name for name in logins if name.lower() == login.lower()]
            if folded:
                fail(f"Your folder is students/{folded[0]}/ but GitHub login {author} must be "
                     f"used as the exact folder name: rename it to students/{login}/.")
            fail(f"Your PR changes students/{', students/'.join(logins)}/, but your GitHub login "
                 f"is {author}. Put your files under students/{author}/weekNN/<day>/ only. "
                 "Changed files:\n" + describe(changes, sorted(changes)))
    else:
        logins = sorted({path.split("/")[1] for path in student_paths if len(path.split("/")) > 1})
        if len(logins) != 1:
            fail("This PR changes submissions for more than one student ("
                 + ", ".join(logins) + "). Submit one student's day per PR. Changed files:\n"
                 + describe(changes, sorted(student_paths)))
        login = logins[0]
    prefix = f"students/{login}/"

    outside = sorted(path for path in changes if not path.startswith(prefix))
    day_paths = {}
    malformed = []
    for path in changes:
        if not path.startswith(prefix):
            continue
        parts = path[len(prefix):].split("/")
        if len(parts) >= 3 and ((parts[0] in WEEKS and parts[1] in DAYS)
                                or (parts[0], parts[1]) in EXTRA):
            day_paths.setdefault((parts[0], parts[1]), []).append(path)
        else:
            malformed.append(path)

    if len(day_paths) != 1:
        lines = []
        if len(day_paths) > 1:
            lines.append(f"Submit exactly one week and day under {prefix}, but this PR changes "
                         "more than one day:")
            for week, day in sorted(day_paths):
                lines.append(f"  {week}/{day}/")
                listing = describe(changes, sorted(day_paths[(week, day)])).splitlines()
                lines.extend("  " + line for line in listing)
            lines.append("Each day goes in its own PR from a new branch off main.")
        if malformed:
            lines.append(f"These changed paths are not in {prefix}week12/<day>/, "
                         f"{prefix}week13/<day>/ or {prefix}week13/dvdrental/ "
                         f"(day names: {', '.join(DAYS)}):")
            lines.append(describe(changes, sorted(malformed)))
        if outside:
            lines.append("These changed files are outside " + prefix + ":")
            lines.append(describe(changes, outside))
            lines.append("Only files under your day folder may change.")
        if not lines:
            lines.append(f"No files changed under {prefix}. Submit your day's files there.")
        fail("\n".join(lines))

    week, day = next(iter(day_paths))
    if (week, day) == ("week13", "dvdrental"):
        import dvdrental
        FILES = dvdrental.FILES
        def validate(files):
            dvdrental.validate(files)
    elif week == "week13":
        import week13
        FILES = week13.FILES[day]
        def validate(files):
            week13.validate(day, files, login)
    elif day == "monday":
        from monday import FILES, validate
    elif day == "tuesday":
        from week12 import FILES, validate
    else:
        import pages
        FILES = pages.FILES[day]
        def validate(files):
            pages.validate(day, files)

    folder = f"{prefix}{week}/{day}/"
    expected = {folder + name for name in FILES}
    missing = sorted(expected - set(changes))
    extra = sorted(set(changes) - expected)
    if missing or extra:
        lines = [f"Submit only {', '.join(FILES)} in {folder}."]
        if missing:
            lines.append("Missing files (add them and commit):")
            lines.extend(f"  {path}" for path in missing)
        if extra:
            lines.append("Unexpected changes (remove them from the PR):")
            lines.append(describe(changes, extra))
            lines.append("Restore unrelated files from main or delete accidental ones, "
                         "then push to this branch.")
        fail("\n".join(lines), path=extra[0] if extra else missing[0])

    files = {}
    for name in FILES:
        path = folder + name
        obj = f"{target}:{path}"
        limit = 2097152 if name.endswith(".png") else 65536
        entry = git("ls-tree", target, "--", path).decode().strip()
        mode = entry.split(None, 1)[0] if entry else ""
        kind = entry.split(None, 2)[1] if entry else ""
        if mode != "100644" or kind != "blob":
            modes = {"100755": "an executable file", "120000": "a symbolic link",
                     "040000": "a directory", "160000": "a submodule"}
            found = modes.get(mode, f"a {kind or 'missing entry'} ({mode or 'absent'})")
            fail(f"{path} must be a regular file, not {found}.", path)
        size = int(git("cat-file", "-s", obj))
        if size > limit:
            limit_text = "2 MiB" if name.endswith(".png") else "64 KiB"
            fail(f"{path} is {size} bytes; the limit is {limit} bytes ({limit_text}). "
                 + ("Shrink the screenshot." if name.endswith(".png") else
                    "Remove extra content so the file fits."), path)
        data = git("show", obj)
        if name.endswith(".png"):
            files[name] = data
        else:
            try:
                files[name] = data.decode("utf8")
            except UnicodeDecodeError:
                fail(f"{path} must be saved as UTF-8 text, but it contains non-UTF-8 bytes.", path)

    try:
        validate(files)
    except ValueError as error:
        message = str(error)
        file_name = getattr(error, "file", None)
        if not file_name:
            file_name = next((name for name in sorted(FILES, key=len, reverse=True)
                              if message.startswith(name)), None)
        path = folder + file_name if file_name else None
        fail(message, path, getattr(error, "line", None))


if __name__ == "__main__":
    check()
