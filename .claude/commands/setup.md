---
description: Setup. With no argument it continues where it stopped. With the name of a step it runs that step.
argument-hint: "[start | computer | cv | region | targets | sources | accounts | forms | trial | check]"
---

# /setup

Argument: `$ARGUMENTS`

The text of setup is long: a whole setup run must fit into one session. So you load the text in parts, each part when you need it. The tool prints one part. Run each command as one plain command from the root of the repo.

1. **The argument `check`:** run `python3 scripts/setup_check.py`, show its output as it is, and stop. This argument needs no part of the text.
2. **First, one time in a session:** run `python3 scripts/setup_state.py text rules`, and read its output in full. It holds the kind of login, what the argument does, the rules for every step, the four screens, and what setup never asks. Run `python3 scripts/setup_state.py text words` too: the half sentence that explains each word of the system to the user. Then do what the rules say for the argument above.
3. **Before a step:** run `python3 scripts/setup_state.py text STEP`, with the name of the step: `start`, `computer`, `cv`, `region`, `targets`, `sources`, `accounts`, `forms`, `trial`. The parts that run alone have a text too: `timer`, `portfolio`, `cowork`. For the arguments `browser` and `helper`, load `accounts`. For the argument `permissions`, load `computer`. A long step has more parts: the last lines of the output name each one with its command. Load such a part when you reach it, not before.
4. **Load no step before its turn.** Never open the file of the whole text, `.claude/setup-text.md`, with a read tool: it fills the session.
5. **After the session lost a part of its context:** run `python3 scripts/setup_state.py status`, then load the text of the step of the line "next", and the part of it that you work on. Load the rules again only when you do not have them.
6. **Work that reads many pages runs in a helper,** when your agent program can start one (a subagent): the research of a region with no shipped pack, the check of one job source, the tests of the sources, the test of a reader in a browser, and the read of the ads of the score check. The helper works in its own context and gives back only the short result that the step names: never the text of a page.
