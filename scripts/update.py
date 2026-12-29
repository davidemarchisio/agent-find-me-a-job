#!/usr/bin/env python3
"""The update: take the newest version of this folder. Six steps and no more.

Run: python3 scripts/update.py          take the newest version
     python3 scripts/update.py look     say in one line that a new version is there, or print nothing

The six steps:
1. It stops if a tracked file has a local change, and names each such file.
2. It notes the present commit.
3. It runs `git pull --ff-only`. Then it names each shared file that the new version changed and that the
   user replaced: a file of latex/ with an own file of the same name in the folder latex of the personal
   folder, and a command or a skill with own steps in the folder steps. The own file is still used.
4. It runs the tests of the personal folder: the folder is ignored, and no file under it is tracked.
5. It runs the check of the settings.
6. If a check fails, it shows what failed and the one command that returns to the commit of step 2.

The tool writes nothing in the personal folder, and it makes no copy of it. It never
returns to the old version by itself. A version that carries the notice file gets
that file printed. Exit 0: this folder has the newest version and each check passed.

look: one time a day, it asks the remote of this clone for the newest commit of the branch that the
clone follows. When this folder does not have that commit, it prints one line with the name of the version.
In each other case it prints nothing: no remote, no answer in SECONDS seconds, a remote that wants a login,
the newest version is here, no personal folder. It always ends with exit 0, and it changes no file of this
folder: the commit goes into a new repo in the temporary folder, which is deleted. The day of the last look is
setup-state.update_looked; a look with no answer does not count, and the next session looks again. The user switches the look off:
python3 scripts/settings.py set profile.update_look off
.claude/settings.json runs it at the start of a session. The daily and the weekly search print the same line
(scripts/job_run.py), for an agent program that does not read that file. A session that a script starts has the
variable of NO_LOOK, or it does not read the settings file of this folder (scripts/model_call.py).
Test: python3 scripts/test_update.py
"""
import datetime
import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTICE = os.path.join(ROOT, "scripts", "update-notice.md")
# Each check is a new process after the pull, so it is the code of the new version.
CHECKS = (
    ("the tests of the personal folder", [os.path.join("scripts", "test_ignore.py")]),
    ("the check of the settings", [os.path.join("scripts", "settings.py"), "check"]),
)
SECONDS = 5  # the most time of one look
LOOKED = "setup-state.update_looked"
NO_LOOK = "AFMAJ_NO_LOOK"  # a script that starts a session sets it: no user reads the start of that session
# No question for a login: not in the terminal, not in a window of git, of ssh or of a login helper.
SILENT = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS_REQUIRE": "never", "GCM_INTERACTIVE": "never"}


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True)


def replaced(start):
    """One line for each shared file that this update changed and that the user replaced: an own style or
    template in the folder latex of the personal folder, or own steps for a command or a skill. It reads
    the names of the own files, never their content, and it changes nothing."""
    my = os.environ.get("AFMAJ_MY") or os.path.join(ROOT, "my")

    def names(folder):
        return sorted(os.listdir(os.path.join(my, folder))) if os.path.isdir(os.path.join(my, folder)) else []

    def changed(path):
        return bool(git("diff", "--name-only", start, "HEAD", "--", path).stdout.strip())

    lines = [f"latex/{name} has a new version. Your own file latex/{name} of the personal folder is still used: "
             "compare the two files, and take what you want into your own file."
             for name in names("latex") if changed(f"latex/{name}")]
    for name in names("steps"):
        for shared in (f".claude/commands/{name}", f".claude/skills/{name[:-3]}/SKILL.md"):
            if name.endswith(".md") and changed(shared):
                lines.append(f"{shared} has a new version. Your own steps steps/{name} of the personal folder still hold: "
                             "read them beside the new text.")
    return lines


def newest(url, branch, seconds):
    """(the hash, the first line) of the newest commit of a branch of the remote, or None with no answer in time."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        git("init", "-q", "--bare", "--template=", folder)
        # A session of its own: ssh finds no terminal to ask in, and the stop reaches each helper of git.
        fetch = subprocess.Popen(["git", "--git-dir", folder, "fetch", "-q", "--no-tags", "--depth=1", "--filter=tree:0",
                                  "--", url, branch], cwd=ROOT, env={**os.environ, **SILENT}, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            if fetch.wait(timeout=max(0, seconds)):
                return None
        except subprocess.TimeoutExpired:
            return None
        finally:
            if fetch.poll() is None:
                os.killpg(fetch.pid, signal.SIGKILL)
                fetch.wait()
        commit, _, name = git("--git-dir", folder, "log", "-1", "--format=%H %s", "FETCH_HEAD").stdout.strip().partition(" ")
        return (commit, name) if commit else None


def look():
    """The line that says that a new version is there, or None. One request a day, and one more at the next session when no answer came."""
    import settings  # here: the update itself works with no settings
    start = time.monotonic()
    if os.environ.get(NO_LOOK) or not os.path.isdir(settings.path("my")) or settings.get("profile.update_look") == "off":
        return None
    here = git("rev-parse", "--symbolic-full-name", "HEAD").stdout.strip()  # with no branch: HEAD, which follows nothing
    follows = git("for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)", here).stdout.split()
    url = git("remote", "get-url", follows[0]).stdout.strip() if len(follows) == 2 else ""
    if not url:
        return None
    today = datetime.date.today().isoformat()
    try:
        if settings.get(LOOKED) == today:
            return None
    except settings.SettingsError:
        pass  # no look yet. A file that cannot be read stops the next line, so there is no request that no day counts
    found = newest(url, follows[1], SECONDS - (time.monotonic() - start))
    if not found:
        return None  # no answer: the next session of the day looks again
    settings.set(LOOKED, today)
    if git("merge-base", "--is-ancestor", found[0], "HEAD").returncode == 0:
        return None
    name = textwrap.shorten("".join(sign for sign in found[1] if sign.isprintable()), 100, placeholder=" …")
    return f'A new version is there: "{name}". Type /update to take it.'


def say_look(hook=False):
    """Print the line of look(), or nothing. A look never stops the work that comes after it. hook: print it as the
    answer of a hook of Claude Code, which shows systemMessage to the user itself and gives the other field to the model."""
    try:
        line = look()
    except Exception:  # no git, a settings file that cannot be read: a user who wants the version types /update
        return
    if line and hook:
        line = json.dumps({"systemMessage": line, "hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": line}}, ensure_ascii=False)
    if line:
        print(line)


def main():
    status = git("status", "--porcelain", "--untracked-files=no")
    start = git("rev-parse", "HEAD")
    if status.returncode or start.returncode:
        print("update: stopped. Git cannot read this folder.")
        return 1
    if status.stdout.strip():
        print("update: stopped. A tracked file has a local change:")
        for line in status.stdout.splitlines():
            print("  " + line[3:])
        print("Move the change to its place in the personal folder (docs/daily-use.md, \"Your own changes\"), or undo it. "
              "Then run the update again.")
        return 1
    start = start.stdout.strip()
    print(f"the commit before the update: {start}")

    pull = git("pull", "--ff-only")
    if pull.returncode:
        print("update: the pull failed. No file was changed.")
        print((pull.stdout + pull.stderr).strip())
        return 1
    same = git("rev-parse", "HEAD").stdout.strip() == start
    print("no new version: this folder has the newest version" if same else "the new version is here")

    for line in () if same else replaced(start):
        print(line)

    failed = []
    for name, command in CHECKS:
        done = subprocess.run([sys.executable, "-B", *command], cwd=ROOT, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)
        if done.returncode:
            failed.append((name, (done.stdout + done.stderr).strip()))
    if os.path.isfile(NOTICE):
        with open(NOTICE, encoding="utf-8") as f:
            print("\n" + f.read().strip() + "\n")
    if failed:
        for name, text in failed:
            print(f"update: failed: {name}")
            print(text)
        print("No file of the personal folder was changed. The one command that returns to the commit before the update:")
        print(f"  git reset --hard {start}")
        return 1
    print("each check passed. The changes are in CHANGELOG.md: read the line \"What you must do\" of each new version.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] in (["look"], ["look", "--hook"]):
        say_look("--hook" in sys.argv)
    elif sys.argv[1:]:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    else:
        sys.exit(main())
