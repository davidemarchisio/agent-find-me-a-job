#!/usr/bin/env python3
"""The one command that runs all tests: python3 -B scripts/run_tests.py [-v] [--jobs N]

It runs each file test_*.py of scripts/, and then of each folder of optional/ that is there.
Each test file runs in a process of its own, and N files run at the same time. With no --jobs,
N is the half of the processors, so that the computer stays free for other work. The files of
ALONE start terminal sessions or a whole test run of their own: they run one after the other,
when the others are done. The push hook calls this command, and so does the container of
scripts/Containerfile.

The output is one line for each test file, and the whole report of a file that failed. With -v
it is the whole report of each file, with one line for each test. The last lines give the number
of tests and OK, or FAILED with the names of the files. No failed file is tried again.
Exit 0: each test passed. Exit 1: a test failed. Exit 2: a wrong call.
"""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALONE = ("test_batch.py", "test_batch_herdr.py", "test_base_install.py")
JOBS = "AFMAJ_TEST_JOBS"  # the number of --jobs, for a test file that starts this command again
RAN = re.compile(r"^Ran (\d+) tests? in", re.M)


def folders(root=ROOT):
    """The folders with tests: scripts/, then each folder of optional/ that holds a test file."""
    optional = os.path.join(root, "optional")
    parts = sorted(os.listdir(optional)) if os.path.isdir(optional) else []
    found = [os.path.join("optional", part) for part in parts
             if os.path.isdir(os.path.join(optional, part)) and _files(root, os.path.join("optional", part))]
    return ["scripts", *found]


def _files(root, folder):
    return sorted(name for name in os.listdir(os.path.join(root, folder))
                  if name.startswith("test_") and name.endswith(".py"))


def _run(root, folder, name, verbose):
    """Run one test file in its own process: its exit code, its report and its seconds."""
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", folder, "-p", name, *(["-v"] if verbose else [])]
    start = time.monotonic()
    done = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    return done.returncode, str(done.stdout), time.monotonic() - start


def main(root=ROOT, verbose=False, jobs=None):
    jobs = jobs or int(os.environ.get(JOBS) or max(1, (os.cpu_count() or 1) // 2))
    os.environ[JOBS] = str(jobs)
    start = time.monotonic()
    listed = [(folder, name) for folder in folders(root) for name in _files(root, folder)]
    listed.sort(key=lambda file: file[1] in ALONE)  # the files of ALONE last, the others in their order
    together = [file for file in listed if file[1] not in ALONE]
    failed, tests = [], 0
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        side_by_side = pool.map(lambda file: _run(root, *file, verbose), together)
        for number, (folder, name) in enumerate(listed):
            code, report, seconds = next(side_by_side) if number < len(together) else _run(root, folder, name, verbose)
            count = sum(map(int, RAN.findall(report)))
            tests += count
            if code:
                failed.append(f"{folder}/{name}")
            if code or verbose:
                sys.stderr.write(report)
            result = f"FAILED (exit {code})" if code else (report.splitlines() or [""])[-1]
            print(f"{folder}/{name}: {count} tests, {seconds:.1f} s, {result}", file=sys.stderr, flush=True)
    print(f"\nRan {tests} tests of {len(listed)} files in {time.monotonic() - start:.0f} s", file=sys.stderr)
    print(f"FAILED: {', '.join(failed)}" if failed else "OK", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run all tests, some test files at the same time.")
    parser.add_argument("-v", action="store_true", help="the whole report of each file, one line for each test")
    parser.add_argument("--jobs", type=int, choices=range(1, 65), metavar="N",
                        help="the number of test files at the same time (1 to 64)")
    given = parser.parse_args()
    sys.exit(main(verbose=given.v, jobs=given.jobs))
