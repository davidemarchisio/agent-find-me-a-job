#!/usr/bin/env python3
"""Run all tests in the Linux container of scripts/Containerfile.

The command makes a clean copy of the last commit, builds the image from it and
runs scripts/run_tests.py there with no network: the tests of scripts/, then the tests of
each folder of optional/. It reports each test. A change that is
not committed is not in the copy. The first build takes some minutes and loads
about 1 GB of packages.

Run: python3 scripts/container_tests.py
Exit: the result of the tests; 2 when no container program answers.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = "scripts/Containerfile"
IMAGE = "agent-find-me-a-job-tests"
# In this order. The last one is the Docker of Windows, seen from WSL. Podman is not tested.
PROGRAMS = ("docker", "podman", "docker.exe")
# The init process removes a process that was ended: a test that waits for the end of a process needs it.
RUN = ["run", "--rm", "--init", "--network", "none", IMAGE]


def program():
    """The first container program that is installed and whose engine answers, or None."""
    for name in PROGRAMS:
        if shutil.which(name) and subprocess.run([name, "info"], capture_output=True).returncode == 0:
            return name
    return None


def build(tool, root=ROOT):
    """Build the image from a clean copy of the last commit of the repo. True when it is built."""
    with tempfile.TemporaryDirectory() as folder:
        copy = os.path.join(folder, "repo")
        subprocess.run(["git", "clone", "--quiet", "--single-branch", "--no-hardlinks", root, copy], check=True)
        subprocess.run(["git", "remote", "remove", "origin"], cwd=copy, check=True)
        # The copy goes to the engine as one archive, so the engine needs no path of this computer.
        archive = subprocess.Popen(["tar", "-c", "-C", copy, "."], stdout=subprocess.PIPE)
        built = subprocess.run([tool, "build", "--quiet", "--tag", IMAGE, "--file", FILE, "-"],
                               stdin=archive.stdout).returncode
        archive.stdout.close()
        if archive.wait() or built:
            print("The image is not built.", file=sys.stderr)
            return False
    return True


def main():
    tool = program()
    if not tool:
        print("No container program answers. Start Docker or Podman, then run this command again.",
              file=sys.stderr)
        return 2
    if not build(tool):
        return 1
    return subprocess.run([tool, *RUN], stdin=subprocess.DEVNULL).returncode


if __name__ == "__main__":
    sys.exit(main())
