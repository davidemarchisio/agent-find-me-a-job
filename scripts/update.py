#!/usr/bin/env python3
"""The update: take the newest version of this folder. Six steps and no more.

Run: python3 scripts/update.py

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
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTICE = os.path.join(ROOT, "scripts", "update-notice.md")
# Each check is a new process after the pull, so it is the code of the new version.
CHECKS = (
    ("the tests of the personal folder", [os.path.join("scripts", "test_ignore.py")]),
    ("the check of the settings", [os.path.join("scripts", "settings.py"), "check"]),
)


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
    sys.exit(main())
