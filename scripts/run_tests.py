#!/usr/bin/env python3
"""The one command that runs all tests: python3 -B scripts/run_tests.py

It runs each file test_*.py of scripts/, and then of each folder of optional/ that is there.
With the one option -v it prints one line for each test. The push hook calls it, and so does
the container of scripts/Containerfile. Exit 0: each test passed. Exit 1: a test failed.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def folders(root=ROOT):
    """The folders with tests: scripts/, then each folder of optional/ that holds a test file."""
    optional = os.path.join(root, "optional")
    parts = sorted(os.listdir(optional)) if os.path.isdir(optional) else []
    found = [os.path.join("optional", part) for part in parts
             if os.path.isdir(os.path.join(optional, part))
             and any(name.startswith("test_") and name.endswith(".py")
                     for name in os.listdir(os.path.join(optional, part)))]
    return ["scripts", *found]


def main(root=ROOT, verbose=False):
    for folder in folders(root):
        command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", folder, "-p", "test_*.py", *(["-v"] if verbose else [])]
        if subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL).returncode:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(verbose=sys.argv[1:] == ["-v"]))
