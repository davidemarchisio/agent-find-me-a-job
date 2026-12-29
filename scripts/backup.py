#!/usr/bin/env python3
"""A backup of the personal folder: one ZIP file with the date and the time in its name, in the folder that setup saved.

Commands: backup.py          Save the personal folder now, and print the full path of the new file.
          backup.py list     Each backup of the backup folder: the date, the size and the full path.

The backup folder is the value computer.backup_folder: setup asks for it. With "none" or no value, nothing is
made. The daily and the weekly search (scripts/job_run.py) make one backup a day at their end, and a backup
that fails is one line of their report. A scratch copy of the personal folder (scripts/scratch_copy.py) makes none.

What the file holds: the whole personal folder, also the content behind a link. The database of the search is
copied with the backup function of SQLite, so its copy is whole while a search writes. These files stay out,
because they can be made again, or are copies themselves:
- the browser profiles, with their logs, their caches and their logins: you sign in again
- the pages that setup kept, and the output of the installers, in the folder of the logs
- the dated copies of the database

How it is safe:
- The file gets a temporary name first. It gets its name only when it is complete and was read back with no error.
- Only the user can read it, where the file system has modes. A Windows disk has its own rights.
- The newest KEEP (7) backups of this personal folder stay. The name holds a mark of the place of the personal
  folder, so two personal folders can share one backup folder. Only an older file with the name form of this
  tool and with this mark is deleted, and only after the new one is complete.
- The backup folder is never made: when it is not there, its disk can be missing.

The file is not encrypted. It holds the CV and the applications: a folder of a cloud service sends them there.
There is no command that takes a backup back: docs/daily-use.md says how to do it by hand.

Exit: 0 done, or no backup is wanted. 1 failed, with the cause. 2 the arguments are wrong.
Test: python3 scripts/test_backup.py
"""
import contextlib
import datetime as dt
import fnmatch
import hashlib
import os
import re
import sys
import tempfile
import time
import zipfile

sys.dont_write_bytecode = True
import job_state  # noqa: E402
import scratch_copy  # noqa: E402
import settings  # noqa: E402

FOLDER = "computer.backup_folder"
KEEP = 7
NAME = re.compile(r"job-search-backup-([0-9a-f]{8})-(\d{8}-\d{6})\.zip(\.part)?")  # the name form of this tool
PART = ".part"  # the end of the temporary name
DAY = 24 * 3600
LEFT_OUT = ("setup-*-page-*", "install.log")  # in the folder of the logs


class Refused(Exception):
    """The cause for which no backup was made."""


def _off():
    """Why no backup is wanted, or None."""
    if os.path.lexists(os.path.join(settings.path("my"), scratch_copy.MARK)):
        return "this is a scratch copy"
    try:
        return "you chose no backup folder" if settings.get(FOLDER) == "none" else None
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return "no backup folder is saved"


def _folder():
    """The backup folder. Refused when it is not there, or inside the personal folder or the folder of the system."""
    folder = settings.get(FOLDER)
    if not os.path.isdir(folder):
        raise Refused(f"the backup folder is not there: {folder}. Connect its disk, or name another folder with `/setup computer`")
    if any(scratch_copy._inside(os.path.realpath(folder), os.path.realpath(settings.path(name))) for name in ("repo", "my")):
        raise Refused("the backup folder must be outside the folder of the system and outside the personal folder")
    return folder


def _mark():
    """The mark of this personal folder in the name of its backups."""
    return hashlib.sha256(os.path.realpath(settings.path("my")).encode("utf-8", "surrogateescape")).hexdigest()[:8]


def _files(folder, part=False):
    """The names of the backups in the folder as (stamp, mark, name), the oldest first. part: the temporary files."""
    found = ((NAME.fullmatch(name), name) for name in os.listdir(folder))
    return sorted((match.group(2), match.group(1), name) for match, name in found if match and bool(match.group(3)) == part
                  and os.path.isfile(os.path.join(folder, name)) and not os.path.islink(os.path.join(folder, name)))


def _left_out():
    """The full real paths of the folders that stay out."""
    folders = [settings.path("browser-profiles"), os.path.join(os.path.dirname(settings.path("database")), "backups"),
               settings.get(FOLDER)]
    with contextlib.suppress(settings.SettingsError):  # no profile is saved
        folders += settings.get("computer.profiles").values()
    return {os.path.realpath(folder) for folder in folders}


def _content(my):
    """Each folder and each file of the backup, as (full path, name in the backup). The database is not one of them."""
    def fails(error):
        if not isinstance(error, FileNotFoundError):  # a folder that is gone since the look at its parent
            raise error
    out, above, logs, database = _left_out(), {}, settings.path("logs"), settings.path("database")
    for folder, folders, names in os.walk(my, onerror=fails, followlinks=True):
        real, parents = os.path.realpath(folder), above.get(os.path.dirname(folder), frozenset())
        if real in out or real in parents:  # it stays out, or a link leads back to a folder that holds it
            folders.clear()
            continue
        above[folder] = parents | {real}
        if folder != my:
            yield folder, os.path.relpath(folder, my)
        for name in names:
            path = os.path.join(folder, name)
            if folder == logs and any(fnmatch.fnmatch(name, form) for form in LEFT_OUT):
                continue
            if path.startswith(database) and path[len(database):] in ("", "-wal", "-shm", "-journal"):
                continue
            if os.path.isfile(path):  # no dead link, and no socket of a program
                yield path, os.path.relpath(path, my)


def _write(part, my, now):
    """Write the backup under its temporary name, and read it back."""
    names = []
    with os.fdopen(os.open(part, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600), "w+b") as f, tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for path, name in _content(my):
                with contextlib.suppress(FileNotFoundError):  # a program deleted it in this moment
                    z.write(path, name)
            database = job_state.backup(settings.path("database"), temp, now)
            if database:
                z.write(database, os.path.relpath(settings.path("database"), my))
            names = z.namelist()
        f.flush()
        os.fsync(f.fileno())
    with zipfile.ZipFile(part) as z:
        if z.testzip() is not None or z.namelist() != names:
            raise Refused("the file was written, but its content cannot be read back. The disk of the backup folder can be broken")


def _prune(folder, made):
    """Delete the backups of this personal folder that are older than the newest KEEP, and the rest of a stopped backup."""
    mine = [name for _, mark, name in _files(folder) if mark == _mark() and name != made]  # the new one always stays
    rest = [name for _, mark, name in _files(folder, part=True)
            if mark == _mark() and os.path.getmtime(os.path.join(folder, name)) < time.time() - DAY]
    for name in mine[:-(KEEP - 1)] + rest:
        os.remove(os.path.join(folder, name))


def make(now=None):
    """Make one backup. It gives the full path of the file. Refused when no file was made."""
    now, my = now or dt.datetime.now(), settings.path("my")
    folder = _folder()
    if not os.path.isdir(my):
        raise Refused("there is no personal folder")
    path = os.path.join(folder, f"job-search-backup-{_mark()}-{now:%Y%m%d-%H%M%S}.zip")
    try:
        _write(path + PART, my, now)
        os.replace(path + PART, path)
    except BaseException as error:  # also Ctrl-C: no part of the data stays behind
        with contextlib.suppress(OSError):
            os.remove(path + PART)
        if isinstance(error, Refused) or not isinstance(error, Exception):
            raise
        place = getattr(error, "filename", None)
        if isinstance(place, str) and scratch_copy._inside(place, my):
            raise Refused(f"this file or folder of the personal folder cannot be read: {os.path.relpath(place, my)}") from error
        raise Refused(f"no file was made ({getattr(error, 'strerror', None) or type(error).__name__})") from error
    try:
        _prune(folder, os.path.basename(path))
    except OSError as error:  # the new backup is there
        print(f"backup: an old backup was not deleted ({type(error).__name__})", file=sys.stderr)
    return path


def daily(now=None):
    """The backup of a search: one a day. The line for the report, or None when there is nothing to say. It never
    raises an error: the search is done, and its result stays."""
    now = now or dt.datetime.now()
    try:
        if _off() or any(mark == _mark() and stamp.startswith(f"{now:%Y%m%d}") for stamp, mark, _ in _files(_folder())):
            return None
        return f"Backup: made in your backup folder, {os.path.basename(make(now))}"
    except Exception as error:
        cause = error if isinstance(error, (Refused, settings.SettingsError)) else type(error).__name__
        return f"Backup failed: {cause}"


def listed():
    """The lines of the command list."""
    folder, lines = _folder(), []
    for stamp, mark, name in _files(folder):
        path = os.path.join(folder, name)
        date = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}"
        lines.append(f"{date}  {os.path.getsize(path) / 1e6:.1f} MB  {path}"
                     + ("" if mark == _mark() else "  (of another personal folder)"))
    return lines or ["no backup in the backup folder yet"]


def main(args):
    if args not in ([], ["list"]):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        off = _off()
        if off:
            print(f"no backup: {off}")
        else:
            print("\n".join(listed()) if args else f"backup made: {make()}")
    except (Refused, settings.SettingsError) as error:
        print(f"backup: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"backup: the backup folder cannot be read ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
