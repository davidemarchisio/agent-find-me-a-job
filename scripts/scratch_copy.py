#!/usr/bin/env python3
"""A scratch copy of the personal folder: a test on it changes no file of the real one.

Commands: scratch_copy.py make          Copy the personal folder. Line 1 of the output: the full path of the copy.
                                        Line 2: the line that sets AFMAJ_MY to it, for the tools.
          scratch_copy.py list          The copies that exist, each with a date and a full path.
          scratch_copy.py remove PATH   Delete a copy. PATH: the full path from line 1 of make.

The scratch root (settings.path("scratch")) holds the copies. Only the user can read it.
Each copy gets a mark file from make. The command remove needs five things, and deletes nothing when one
is missing:
- PATH is a full path.
- PATH is a folder of the scratch root.
- PATH is no link.
- The folder has the mark file.
- The folder is not the personal folder, not a part of it, and the personal folder is not in it.
A link of the personal folder becomes a file or a folder of the copy, and a copy that fails is deleted.
The data of the user is in each copy: remove a copy after its test, and only with this command.

Exit: 0 done. 1 refused or failed, with the cause. 2 the arguments are wrong.
Test: python3 scripts/test_scratch_copy.py
"""
import os
import shutil
import stat
import sys
import tempfile
import time

sys.dont_write_bytecode = True
import settings  # noqa: E402

MARK = ".scratch-copy"  # the file that make writes into each copy


class Refused(Exception):
    """The cause for which nothing was made or deleted."""


def _inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def make():
    """Copy the personal folder into a new folder of the scratch root. The full path of the copy."""
    source, root = settings.path("my"), settings.path("scratch")
    if not os.path.isdir(source):
        raise Refused("no personal folder to copy")
    if _inside(os.path.realpath(root), os.path.realpath(source)):
        raise Refused("the scratch root is in the personal folder")
    os.makedirs(root, mode=0o700, exist_ok=True)
    state = os.lstat(root)  # another user of the computer can make this name first
    if not stat.S_ISDIR(state.st_mode) or state.st_uid != os.getuid():
        raise Refused(f"the scratch root is a link or a folder of another user: {root}")
    os.chmod(root, 0o700)
    copy = tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=root)
    try:
        with open(os.path.join(copy, MARK), "w", encoding="utf-8") as f:  # the mark first: a part of a copy is a copy
            f.write("a scratch copy of the personal folder, from scripts/scratch_copy.py\n")
        # A link becomes a file or a folder of the copy: no change in the copy reaches the real folder through it.
        shutil.copytree(source, copy, symlinks=False, ignore_dangling_symlinks=True, dirs_exist_ok=True)
    except OSError:
        remove(copy)  # no part of the data stays behind
        raise
    return copy


def copies():
    """Each copy of the scratch root as (date, full path)."""
    root, found = settings.path("scratch"), []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else ():
        mark = os.path.join(root, name, MARK)
        if os.path.isfile(mark):
            found.append((time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(mark))),
                          os.path.join(root, name)))
    return found


def remove(path):
    """Delete one copy. Each path that is not a copy of make is refused."""
    if not os.path.isabs(path):
        raise Refused("not a full path: give the full path that make printed")
    path, root, real = path.rstrip(os.sep), settings.path("scratch"), os.path.realpath(path)
    for my in (settings.path("my"), os.path.join(settings.ROOT, "my")):
        my = os.path.realpath(my)
        if _inside(real, my) or _inside(my, real):
            raise Refused("this is the personal folder, a part of it or a folder that holds it")
    if os.path.dirname(path) != root:
        raise Refused(f"not a folder of the scratch root: {root}")
    if os.path.islink(path) or real != os.path.join(os.path.realpath(root), os.path.basename(path)):
        raise Refused("this is a link, not a copy")
    if os.path.islink(os.path.join(path, MARK)) or not os.path.isfile(os.path.join(path, MARK)):
        raise Refused("no mark file of this command: not a copy that make made")
    shutil.rmtree(path)


def main(args):
    try:
        if args == ["make"]:
            copy = make()
            print(f"{copy}\nexport {settings.VARIABLE}={copy}")
            print(f"after the test: python3 scripts/scratch_copy.py remove {copy}")
        elif args == ["list"]:
            print("\n".join(f"{date}  {path}" for date, path in copies()) or "no scratch copy")
        elif args[:1] == ["remove"] and len(args) == 2:
            remove(args[1])
            print(f"removed: {args[1]}")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except Refused as error:
        print(f"scratch copy: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"scratch copy: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
