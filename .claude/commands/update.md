---
description: Update. It takes the newest version of this folder with one pull, and then checks the personal folder and the settings.
---

# /update

Run one command from the root of this folder:

```
python3 scripts/update.py
```

The tool does six steps and no more:

1. It stops if a tracked file has a local change, and it names each such file.
2. It notes the present commit.
3. It runs `git pull --ff-only`.
4. It runs the tests of the personal folder: `my/` is ignored, and no file under it is tracked.
5. It runs the check of the settings.
6. If a check fails, it shows what failed and the one command that returns to the commit of step 2.

## Rules

1. **Run no git command by yourself.** Never run `git add`, `git stash`, `git clean`, `git reset`, `git checkout` or `git merge` in this command. The tool runs the one pull.
2. **Write nothing in `my/`.** The update changes no file of the personal folder, and it makes no copy of it.
3. **Never return to the old version by yourself.** The user decides, and the user runs the command that the tool shows.
4. **Repair nothing in this command.** When the tool stops, say why, say the one step that the user must do, and stop.

## What you tell the user

Answer in the language that the user writes in.

- **The tool stopped at a local change.** Name each file. Say: move the change to `my/rules.md`, or undo it, then run `/update` again. Do not undo the change by yourself.
- **The pull failed.** Show the message of git. No file was changed.
- **A check failed.** Show what failed. A line "missing" names a field that the new version needs: `/setup` asks for it. Show the one command that returns to the commit before the update, and say that the user decides if that command runs.
- **The tool printed a notice.** Show it in full, before all other text.
- **Each check passed.** Read the entries of `CHANGELOG.md` that are new, and tell the user the changes and the line "What you must do" of each one. If the tool said "no new version", say so.
