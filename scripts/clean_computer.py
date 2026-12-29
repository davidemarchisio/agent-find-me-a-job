#!/usr/bin/env python3
"""The clean-computer test: a fresh clone under an empty home folder.

The command clones a repo into a new folder and makes a new, empty home folder
beside it. In the clone it runs the parts of setup that need no agent, for the
example person of examples/person-de/. Then it runs the check of setup, the
install of the reader library with an empty stand-in package, and all tests.
Each command gets two variables only: the program path and the new home
folder. The install gets two more, which name the folder of the stand-in. So no
setting of the home folder of this computer reaches the clone.

Run: python3 scripts/clean_computer.py [--container] [REPO]

REPO is the repo to clone. With no REPO it is this folder. A change that is not
committed is not in the clone.

With --container the same test runs in the Linux container of
scripts/Containerfile, with no network. The image is built from a clone of
REPO, so the container holds no other file of this computer. The parts that
need a desktop browser are not tested there.

Exit 0: each step passed. Exit 1: a step failed. Exit 2: the arguments are
wrong, or no container program answers.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True  # a command writes nothing in this folder
PERSON = os.path.join("examples", "person-de")
# The file of the computer is not copied: the two steps after the copy find the values of this computer.
NOT_COPIED = "computer.json"
PERSONAL = "my"
LIBRARY = os.path.join("optional", "restricted-sources")  # the readers with a library of their own, and its install
# In this order. A step is a script of scripts/ with its arguments, or the word "copy" or "library".
STEPS = (
    ("setup_start.py", "repo"),
    ("copy",),
    ("setup_start.py", "system"),
    ("setup_computer.py", "look"),
    ("setup_computer.py", "hooks"),
    ("setup_state.py", "record", "the example person"),
    ("setup_check.py",),
    ("setup_sources.py", "start"),
    ("library",),
    ("run_tests.py",),
)


def copy(repo):
    """Copy the files of the example person into the personal folder of the clone."""
    for name in sorted(os.listdir(os.path.join(repo, PERSON))):
        source, target = os.path.join(repo, PERSON, name), os.path.join(repo, PERSONAL, name)
        if name == NOT_COPIED:
            continue
        if os.path.isdir(source):
            shutil.copytree(source, target)
        else:
            shutil.copy(source, target)
    return 0


def library(repo, folder, env):
    """Install the library of the readers of the optional part with the one install command of setup, run with
    the Python of the system, which can refuse each package. An empty package of the same name and version
    takes the place of the library, so the step needs no network. The install command ends with exit 0 only
    when the Python of a search sees the package."""
    if not os.path.isdir(os.path.join(repo, LIBRARY)):
        return 0
    with open(os.path.join(repo, LIBRARY, "script-reader-requirements.txt"), encoding="utf-8") as f:
        name, version = next(line for line in f if "==" in line and not line.startswith("#")).strip().split("==")
    packages = os.path.join(folder, "packages")
    os.mkdir(packages)
    stem = f"{name.replace('-', '_')}-{version}"
    with zipfile.ZipFile(os.path.join(packages, f"{stem}-py3-none-any.whl"), "w") as wheel:
        wheel.writestr(f"{stem}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
        wheel.writestr(f"{stem}.dist-info/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        wheel.writestr(f"{stem}.dist-info/RECORD", "")
    return subprocess.run([sys.executable, "-B", os.path.join(LIBRARY, "install_script_reader.py"), "run"], cwd=repo,
                          env={**env, "PIP_NO_INDEX": "1", "PIP_FIND_LINKS": packages}, stdin=subprocess.DEVNULL).returncode


def run(source, folder):
    """Clone the source into the folder and run each step there. The exit code: 0 or 1."""
    home, repo = os.path.join(folder, "home"), os.path.join(folder, "repo")
    os.mkdir(home)
    env = {"PATH": os.environ["PATH"], "HOME": home}
    cloned = subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", source, repo], env=env).returncode
    if cloned or subprocess.run(["git", "remote", "remove", "origin"], cwd=repo, env=env).returncode:
        print("FAILED: the clone", flush=True)
        return 1
    if os.path.lexists(os.path.join(repo, PERSONAL)):
        print("FAILED: the clone holds a personal folder", flush=True)
        return 1
    for step in STEPS:
        print(f"step: {' '.join(step)}", flush=True)
        if step == ("copy",):
            code = copy(repo)
        elif step == ("library",):
            code = library(repo, folder, env)
        else:
            command = [sys.executable, "-B", os.path.join("scripts", step[0]), *step[1:]]
            code = subprocess.run(command, cwd=repo, env=env, stdin=subprocess.DEVNULL).returncode
        if code:
            print(f"FAILED: {' '.join(step)}: exit {code}", flush=True)
            return 1
    print("PASS: the clean-computer test", flush=True)
    return 0


def container(source):
    """Run this file in the container, on the copy of the source that the image holds. The exit code."""
    import container_tests
    tool = container_tests.program()
    if not tool:
        print("No container program answers. Start Docker or Podman, then run this command again.",
              file=sys.stderr)
        return 2
    if not container_tests.build(tool, source):
        return 1
    # This file goes in as text: the test also runs on a repo that does not hold it yet.
    with open(os.path.abspath(__file__), "rb") as text:
        code = subprocess.run([tool, "run", "--interactive", *container_tests.RUN[1:], "python3", "-B", "-", "."],
                              stdin=text).returncode
    return 1 if code else 0  # also for an exit code of the container program itself


def main(args):
    inside = "--container" in args
    rest = [arg for arg in args if arg != "--container"]
    if len(rest) > 1 or any(arg.startswith("-") for arg in rest):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    source = os.path.abspath(rest[0]) if rest else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if inside:
        return container(source)
    with tempfile.TemporaryDirectory() as folder:
        return run(source, folder)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
