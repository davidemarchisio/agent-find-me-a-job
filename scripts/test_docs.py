#!/usr/bin/env python3
"""Tests of the docs folder: it names each tool, each command and each skill, and each file,
command and skill that it names is there.

A tool is a file of scripts/ with a type of TOOL_TYPES that is no test file, and such a file of the
optional folder when that folder is there. The docs name a tool, a command file and a skill file by
its path from the root of the repo. A command is named also as it is typed: /name.

A named file is a text between two backticks that starts with a folder of SHARED, or a file name
with the type .md and no folder: such a name is a file of docs/ or of the root. A text with a part
in angle brackets or with a star stands for many files and is not tested: each other path of the same text is. A path of the personal
folder is not tested: no shared file holds it. The optional folder can be deleted: then its paths
are not tested.

The install file for an agent (INSTALL) is at the root. It has the same check, and one more: each
sub-command and each option of a command line that it shows is known to its tool.

Run: python3 scripts/test_docs.py
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = "docs"
INSTALL = "INSTALL-FOR-AGENTS.md"  # the install file for an agent, at the root
OPTIONAL = "optional/restricted-sources"
TOOL_TYPES = (".py", ".js", ".sh")
SHARED = ("scripts/", ".claude/", "optional/", "regions/", "latex/", "examples/", ".githooks/", "docs/")
LOCAL = {"runs.md", "SKILL.md", "FILE.md"}  # a file of the personal folder, the file name of each skill, a stand-in
PROGRAM = {"usage", "login"}  # commands of the agent program itself
CODE = re.compile(r"`([^`\n]+)`")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def names(folder, end=""):
    path = os.path.join(ROOT, folder)
    return sorted(name for name in os.listdir(path) if name.endswith(end)) if os.path.isdir(path) else []


def docs():
    """The text of each docs file, by its path."""
    return {f"{DOCS}/{name}": read(f"{DOCS}/{name}") for name in names(DOCS, ".md")}


def tools():
    """The path of each tool: scripts/, and the optional folder when it is there."""
    return [f"{folder}/{name}" for folder in ("scripts", OPTIONAL) for name in names(folder)
            if name.endswith(TOOL_TYPES) and not name.startswith("test_")]


def commands():
    return [name[:-3] for name in names(".claude/commands", ".md")]


def skills():
    return [name for name in names(".claude/skills") if os.path.isfile(os.path.join(ROOT, ".claude/skills", name, "SKILL.md"))]


def not_named(text):
    """Each tool, command and skill that the text does not name."""
    wanted = tools() + [f".claude/commands/{name}.md" for name in commands()] + [f"/{name}" for name in commands()]
    wanted += [f".claude/skills/{name}/SKILL.md" for name in skills()]
    return [name for name in wanted if not re.search(re.escape(f"`{name}") + r"[` ]", text)]


def setup_parts():
    """The words that the setup command takes after its name."""
    return set(re.findall(r"/setup ([a-z]+)", read(".claude/setup-text.md")))


def not_there(text, optional=None):
    """Each file, command and skill that the text names and that is not there."""
    optional = os.path.isdir(os.path.join(ROOT, OPTIONAL)) if optional is None else optional
    found = []
    for code in CODE.findall(text):
        word = code.split()[0]
        if re.fullmatch(r"/[a-z][a-z-]*", word):  # a command as it is typed
            name, rest = word[1:], code.split()[1:]
            if name not in commands() and name not in PROGRAM:
                found.append(code)
            elif name == "setup" and rest and re.fullmatch(r"[a-z]+", rest[0]) and rest[0] not in setup_parts():
                found.append(code)
            continue
        for path in re.findall(r"[\w./<>*-]+", code):
            if "<" in path or "*" in path:  # a stand-in for many files
                continue
            path = path.rstrip(".")
            if path.startswith(SHARED):
                if path.startswith("optional/") and not optional:
                    continue
                if not os.path.exists(os.path.join(ROOT, path)):
                    found.append(path)
            elif re.fullmatch(r"[\w-]+\.md", path) and path not in LOCAL:
                if not any(os.path.isfile(os.path.join(ROOT, folder, path)) for folder in ("", DOCS)):
                    found.append(path)
    found += [name for name in re.findall(r"the skill `([\w-]+)`", text) if name not in skills()]
    return found


class Docs(unittest.TestCase):
    def setUp(self):
        self.docs = docs()
        self.text = "\n".join(self.docs.values())

    def test_the_docs_folder_holds_files(self):
        self.assertGreaterEqual(len(self.docs), 4)

    def test_each_tool_command_and_skill_is_named(self):
        self.assertEqual(not_named(self.text), [])

    def test_each_named_file_command_and_skill_is_there(self):
        for path, text in self.docs.items():
            self.assertEqual(not_there(text), [], path)

    def test_the_readme_links_each_docs_file(self):
        readme = read("README.md")
        for path in self.docs:
            self.assertTrue(f"]({path})" in readme, f"README.md has no link to {path}")

    def test_a_tool_that_is_not_named_is_found(self):
        self.assertIn("scripts/settings.py", not_named("`scripts/setting.py` and `scripts/settings.pyc`"))
        self.assertIn("/apply", not_named("`/apply-email <folder>`"))
        self.assertIn(".claude/skills/job-search/SKILL.md", not_named(""))

    def test_a_named_thing_that_is_not_there_is_found(self):
        text = ("`scripts/no_such_tool.py` `python3 scripts/settings.py get KEY` `/no-such-command` `/setup nosuchpart` "
                "`/setup check` `/usage` `no-such-file.md` `my/no/such.md` `scripts/<name>.py` the skill `no-such-skill` "
                "`optional/no-such-folder/x.py` `regions/de/` "
                "`python3 scripts/no_such.py start <card>` `.githooks/no-such-hook` `.githooks/pre-push`")
        self.assertEqual(not_there(text, optional=True),
                         ["scripts/no_such_tool.py", "/no-such-command", "/setup nosuchpart", "no-such-file.md",
                          "optional/no-such-folder/x.py", "scripts/no_such.py", ".githooks/no-such-hook", "no-such-skill"])
        self.assertNotIn("optional/no-such-folder/x.py", not_there(text, optional=False))


def unknown_commands(text):
    """Each command line of a tool whose sub-command or option the tool does not know.

    A command line is `python3 scripts/NAME.py` with its words. A word in small letters after the
    name is a sub-command, and a word that starts with -- is an option: the text of the tool holds
    it in quotes, or its head names it after the file name. A word in capital letters is a stand-in.
    """
    found = []
    for code in CODE.findall(text):
        match = re.match(r"python3 (scripts/(\w+\.py))((?: \S+)*)$", code)
        if not match or not os.path.isfile(os.path.join(ROOT, match.group(1))):
            continue  # a tool that is not there is a finding of not_there
        source, words = read(match.group(1)), match.group(3).split()
        for word in words[:1] + [word for word in words[1:] if word.startswith("--")]:
            if re.fullmatch(r"--[a-z-]+|[a-z][a-z-]*", word) and f'"{word}"' not in source \
                    and not re.search(rf"{re.escape(match.group(2))} {re.escape(word)}\b", source):
                found.append(code)
                break  # one finding for one command line
    return found


class InstallForAgents(unittest.TestCase):
    """The install file for an agent names only what is there: files, commands, steps, sub-commands."""

    def setUp(self):
        self.text = read(INSTALL)

    def test_each_named_file_and_command_is_there(self):
        self.assertEqual(not_there(self.text), [])
        self.assertEqual(unknown_commands(self.text), [])

    def test_it_names_each_step_of_setup_in_their_order(self):
        steps = re.search(r"STEPS = \(([^)]*)\)", read("scripts/setup_state.py")).group(1)
        steps = re.findall(r'"(\w+)"', steps)
        self.assertEqual(len(steps), 9)
        rows = re.findall(r"^\| `(\w+)` \| .* \| `scripts/", self.text, re.M)
        self.assertEqual(rows, steps)

    def test_it_names_the_setup_file_the_check_and_the_rules(self):
        for name in (".claude/commands/setup.md", "python3 scripts/setup_check.py", "python3 scripts/setup_state.py status",
                     "python3 scripts/setup_start.py login", "AGENTS.md", "docs/install.md"):
            self.assertIn(f"`{name}`", self.text)

    def test_the_readme_and_the_install_file_of_the_user_link_it(self):
        self.assertTrue(f"]({INSTALL})" in read("README.md"), f"README.md has no link to {INSTALL}")
        self.assertTrue(f"](../{INSTALL})" in read("docs/install.md"), f"docs/install.md has no link to {INSTALL}")

    def test_a_sub_command_that_a_tool_does_not_know_is_found(self):
        text = ("`python3 scripts/setup_state.py status` `python3 scripts/setup_state.py nosuch` "
                "`python3 scripts/setup_state.py changed STEP --save` `python3 scripts/setup_state.py changed STEP --nosuch` "
                "`python3 scripts/settings.py set KEY VALUE` `python3 scripts/setup_check.py`")
        self.assertEqual(unknown_commands(text), ["python3 scripts/setup_state.py nosuch",
                                                  "python3 scripts/setup_state.py changed STEP --nosuch"])

    def test_the_docs_name_the_client_forms_of_the_library_and_setup_changes_a_personal_file_with_its_tool_only(self):
        self.assertIn("that library presents itself as the phone app of the site", read("docs/limits-cost-privacy.md"))
        rule = next(line for line in read(".claude/setup-text.md").splitlines() if line.startswith("9. **Setup changes"))
        self.assertIn("is changed with that tool only, never with a command of your own", rule)
        self.assertIn("`python3 scripts/setup_sources.py add` again with the same address", rule)

    def test_the_release_names_the_practice_run_and_the_states_hold_the_day_of_the_last_run(self):
        release = read("docs/developer.md").split("## The release")[1].split("\n## ")[0]
        self.assertIn("the practice run of setup", release)
        self.assertIn("`practice-run.md`", release)
        self.assertIn("`practice-run-answers.md`", release)
        states = read("docs/states.md").split("### The practice run of setup")[1].split("\n### ")[0]
        self.assertRegex(states, r"\| The last run \| \d{4}-\d{2}-\d{2} \|")
        self.assertRegex(states, r"\| Open faults of the run \| \d+ \|")
        day = re.search(r"\| The last run \| (\S+) \|", states).group(1)
        count = re.search(r"\| Open faults of the run \| (\d+) \|", states).group(1)
        if count != "0":  # a release with an open fault of the last run says so in its entry
            self.assertIn(f"The last practice run, on {day}, has {count} open faults.",
                          read("CHANGELOG.md").split("\n## ")[1])
        procedure = read("docs/practice-run.md")
        for needed in ("scripts/scratch_copy.py make", "scripts/scratch_copy.py remove", "practice-run-answers.md",
                       "no email, no form, no application", "a country with no shipped pack"):
            self.assertIn(needed, procedure.replace("A country with no shipped pack", "a country with no shipped pack"))
        answers = read("docs/practice-run-answers.md")
        self.assertIn("NO ANSWER IN THE SCRIPT:", answers)
        self.assertIn("Never invent an answer", answers)


if __name__ == "__main__":
    unittest.main()
