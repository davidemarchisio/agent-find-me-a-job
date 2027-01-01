#!/usr/bin/env python3
"""The test of the rule files: each path that a rule file names exists.

The rule files are RULE_FILES. The same check reads each text file of a skill, each command and
each agent file: instructions() finds them in the folders of INSTRUCTIONS, so a new one is read
with no change here. texts() finds each file of one of these folders for the other tests.
A path is a text with a slash between two names or after a name, or a
file name with a type of TYPES. A part in angle brackets stands for one name: <pack>.
A name of WEB_FILES is a file of a web site, not a path of this folder. A name of LOCAL_FILES is a
file that setup writes on the computer of the user: the ignore file of the repo names it. A folder of
OPTIONAL is a part that an install can leave out: each text that names it says what holds without it. A text of CITATION is the number of a directive or of a court file, not a path.
A file of a skill other than its skill file can name no path: a case or a reference text.
A path of the personal folder (it starts with "my") is good when the example person
has it, or when scripts/settings.py names the place. Each other path is good when it is
a shared file, or a folder of one. A file of a skill can also name a path from the folder
of its skill. An address of the web is no path, and a name of WEB_FILES is a file of a host.

Run: python3 scripts/test_rules.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import apply_email  # noqa: E402
import job_alerts  # noqa: E402
import settings  # noqa: E402
import setup_cowork  # noqa: E402
import setup_portfolio  # noqa: E402
import tracker  # noqa: E402
import verify_application  # noqa: E402

RULE_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "GLOSSARY.md", "INSTALL-FOR-AGENTS.md", "README.md")
POINTERS = ("CLAUDE.md", "GEMINI.md")
SKILLS = (".claude/skills/application-tailor/SKILL.md", ".claude/skills/application-verifier/SKILL.md",
          ".claude/skills/german-labour-law/SKILL.md", ".claude/skills/positioning/SKILL.md",
          ".claude/skills/positioning/email-patterns.md")
SETUP_TEXT = ".claude/setup-text.md"  # the whole setup text: the setup command loads it in parts
COMMANDS = (".claude/commands/apply.md", ".claude/commands/setup.md", SETUP_TEXT)
SKILL_ROOT, COMMAND_ROOT, AGENT_ROOT = ".claude/skills/", ".claude/commands/", ".claude/agents/"
INSTRUCTIONS = (SKILL_ROOT, COMMAND_ROOT, AGENT_ROOT, SETUP_TEXT)  # each .md file below them is read
WEB_FILES = ("robots.txt",)  # a file of a web host, not of this folder
OTHER_PROGRAM = ".opencode"  # OpenCode reads AGENTS.md and the skills by itself: it gets no copy
README = RULE_FILES[-1]
with open(os.path.join(ROOT, "scripts", "write-places.json"), encoding="utf-8") as _f:  # the folder is in the home folder
    SECRETS = next(p["path"] for p in json.load(_f)["places"] if p["place"] == "the secrets of the user").rstrip("/")
# setup writes the first after a yes of the user; the user saves the client file of the mail login in the folder
# for secrets. None of them is ever shared.
LOCAL_FILES = (".claude/settings.local.json", SECRETS, job_alerts.CLIENT)
# The files that a tool writes when it runs, so the example person has none: the application email, in the folder
# of its application, and the two work files of the tracker update. The names are the names of the tools.
RUN_FILES = (apply_email.TEXT, apply_email.RECORD, f"my/applications/<folder>/{apply_email.TEXT}",
             *(f"my/{settings.PLACES['tracker-files']}/{name}" for name in (tracker.CONTEXT, tracker.UPDATES)),
             # the two optional parts of setup: the main file and one project file of the portfolio, and the
             # skill text for Cowork with its packed file
             *(f"my/{settings.PLACES['portfolio']}/{name}" for name in (setup_portfolio.MAIN, "projects/NAME.tex")),
             *(f"my/{settings.PLACES['cowork']}/{name}" for name in (f"{setup_cowork.NAME}/SKILL.md",
                                                                       f"{setup_cowork.NAME}.zip")),
             # the two work files of the interview skill: the pasted profile of an interviewer and the research
             "my/applications/<folder>/interviewer-<n>.md", "my/applications/<folder>/research-<date>.md",
             # the record of the check rounds of an application: the check of an application writes it
             f"my/applications/<folder>/{verify_application.ROUNDS}",
             # the PDF of the CV that setup makes: the compile writes it beside the CV file
             f"my/{settings.PLACES['cv'][:-4]}.pdf")
MAIL_LABEL = re.compile(r"`Job applications/[^`/]+`")  # the name of a mail label below another label, not a path
OPTIONAL = ("optional/restricted-sources/",)  # the texts say what holds when the folder is not there
CITATION = re.compile(r"(?:C-)?[\dN]+/[\dY]+(?:/EG)?")  # N and Y stand for a digit in the pattern of a citation
AGENTS = {".claude/agents/application-verifier.md": SKILLS[1]}  # an agent file and the skill that holds its text
PERSON = "examples/person-de"  # it has the shape of the personal folder
CLAUDE_SETTINGS = ".claude/settings.json"
TYPES = ("csv", "html", "js", "json", "jsonl", "md", "py", "sh", "sty", "tex", "txt")
_WORD, _TAG = r"[\w.-]*\w", r"<[\w-]+>"  # the full stop of a sentence is no part of a name
# a name can hold a part in angle brackets: interview-guide-<date>.md
PART = rf"(?:{_WORD}|{_TAG}(?:{_WORD})?)(?:[.-]?{_TAG}(?:{_WORD})?)*"
PATH = re.compile(rf"(?<![\w/.<>~$:-])(?:{PART}(?:/{PART})+/?|{PART}/(?![\w<]))")
FILE = re.compile(rf"(?<![\w/.<>-])[\w.-]+\.(?:{'|'.join(TYPES)})\b(?![/\w])")


def shared():
    """Each shared file, and each folder of one."""
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True)
    if listed.returncode:
        raise RuntimeError("git cannot list the shared files")
    known = set()
    for path in filter(None, listed.stdout.decode().split("\0")):
        if os.path.isfile(os.path.join(ROOT, path)):  # a deleted file is still in the index
            parts = path.split("/")
            known.update("/".join(parts[:count]) for count in range(1, len(parts) + 1))
    return known


def named(text):
    """Each path that the text names."""
    found = {match.group(0) for pattern in (PATH, FILE) for match in pattern.finditer(MAIL_LABEL.sub("", text))}
    return sorted(path for path in found - {*WEB_FILES, *LOCAL_FILES, *RUN_FILES, *OPTIONAL} if not CITATION.fullmatch(path))


def instructions(known):
    """Each text file of a skill, each command and each agent file among the shared files."""
    return sorted(path for path in known if path.startswith(INSTRUCTIONS) and path.endswith(".md"))


def texts(known, root):
    """Each text file below the root: a new skill, command or agent file is found with no change here."""
    return sorted(path for path in known if path.startswith(root) and path.rsplit(".", 1)[-1] in TYPES)


def skill_folder(name):
    """The folder of the skill that the file belongs to, or nothing."""
    return "/".join(name.split("/")[:3]) if name.startswith(SKILL_ROOT) else ""


def header(text):
    """The fields of the header of a skill or agent file. A folded value is joined to one line."""
    fields, key = {}, None
    for line in text.split("---", 2)[1].splitlines():
        if line[:1].isspace() and key:
            fields[key] = f"{fields[key]} {line.strip()}".strip()
        elif ":" in line:
            key, value = line.split(":", 1)
            fields[key] = value.strip().lstrip(">|-").strip()
    return fields


def repo_name():
    """The name of the repo on its host, owner and repo, from the first line of the licence. It is no path."""
    return re.search(r"\(https://[^/\s]+/(\S+)\)", read("LICENSE").splitlines()[0]).group(1)


def exists(path, known, folder=""):
    if folder and exists(f"{folder}/{path}", known):
        return True
    if path in WEB_FILES or path == repo_name():
        return True
    places = [place for place in (*settings.FILES.values(), *settings.PLACES.values())]
    path = path.rstrip("/")
    if path == "my":
        return True
    if path.startswith("my/"):
        rest = path[3:]
        if rest in places:
            return True
        path = f"{PERSON}/{rest}"
    pattern = re.compile("[^/]+".join(map(re.escape, re.split(r"<[\w-]+>", path))))
    return any(pattern.fullmatch(entry) for entry in known)


def missing(text, known, folder=""):
    return [path for path in named(text) if not exists(path, known, folder)]


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


class RulesTest(unittest.TestCase):
    def test_the_writer_and_the_verifier_keep_a_licence_of_the_same_field_of_work(self):
        for name in SKILLS[:2]:
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            self.assertRegex(text, "of the same field of work as the role stays|belongs to the same field of work as the role stays", name)
            self.assertIn("also when the ad does not name it", text, name)

    def test_each_path_of_a_rule_file_exists(self):
        known = shared()
        found = instructions(known)
        self.assertLessEqual({*SKILLS, *AGENTS, *COMMANDS}, set(found))  # the search for the files finds each known one
        for root in INSTRUCTIONS:
            self.assertTrue([name for name in found if name.startswith(root)],
                            "a folder of skills, commands or agent files is empty: the check reads nothing")
        for name in (*RULE_FILES, *found):
            with self.subTest(file=name):
                text = read(name)
                if not skill_folder(name) or name.endswith("/SKILL.md"):
                    self.assertTrue(named(text), "the file names no path: the check reads nothing")
                self.assertEqual(missing(text, known, skill_folder(name)), [])

    def test_a_skill_file_names_a_text_of_its_own_folder(self):
        known = {".claude/skills/one/SKILL.md", ".claude/skills/one/references/tone.md", ".claude/skills/two/SKILL.md"}
        self.assertEqual(missing("Read references/tone.md.", known, ".claude/skills/one"), [])
        self.assertEqual(missing("Read references/tone.md.", known, ".claude/skills/two"), ["references/tone.md"])
        self.assertEqual(missing("Read references/tone.md.", known), ["references/tone.md"])

    def test_each_skill_has_the_header_that_an_agent_program_needs(self):
        skills = [name for name in texts(shared(), SKILL_ROOT) if name.endswith("/SKILL.md")]
        self.assertTrue(skills)
        for name in skills:
            with self.subTest(file=name):
                fields = header(read(name))
                self.assertEqual(fields.get("name"), name.split("/")[2])  # the name is the folder
                self.assertRegex(fields["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertTrue(20 <= len(fields.get("description", "")) <= 1024)

    def test_each_folder_of_a_skill_has_its_skill_file(self):
        known = shared()
        folders = {skill_folder(name) for name in known if name.startswith(SKILL_ROOT) and name.count("/") > 2}
        self.assertEqual([folder for folder in sorted(folders) if f"{folder}/SKILL.md" not in known], [])

    def test_no_copy_for_another_agent_program_is_in_the_repo(self):
        self.assertEqual([path for path in shared() if path.split("/")[0].startswith(OTHER_PROGRAM)], [])

    def test_the_details_give_the_state_of_the_other_agent_program(self):
        lines = [line for line in read("docs/details.md").splitlines() if "OpenCode" in line]
        self.assertTrue(lines)
        self.assertTrue(any("built, not tested" in line for line in lines))

    def test_a_new_skill_command_or_agent_file_is_read_with_no_change_of_the_test(self):
        read_files = [".claude/agents/new.md", ".claude/commands/new.md", ".claude/skills/new/SKILL.md",
                      ".claude/skills/new/references/tone.md"]
        other = [".claude/settings.json", ".claude/skills/new/tool.py", "scripts/new.md", "AGENTS.md"]
        self.assertEqual(instructions({*read_files, *other}), read_files)

    def test_each_script_that_a_skill_runs_exists(self):
        for name in (name for name in texts(shared(), SKILL_ROOT) if name.endswith("/SKILL.md")):
            with self.subTest(file=name):
                scripts = re.findall(r"python3 (scripts/\w+\.py)", read(name))
                self.assertTrue(scripts)
                self.assertEqual([path for path in scripts if not os.path.isfile(os.path.join(ROOT, path))], [])

    def test_an_agent_file_only_points_to_its_skill(self):
        known = shared()
        for name in texts(known, AGENT_ROOT):
            with self.subTest(file=name):
                body = read(name).split("---", 2)[2]
                skill = f"{SKILL_ROOT}{header(read(name))['name']}/SKILL.md"  # the skill of the same name holds the text
                self.assertIn(skill, known)
                self.assertIn(skill, body)
                self.assertLessEqual(len(body.split()), 60)

    def test_a_skill_holds_no_fixed_limit_of_a_letter(self):
        with open(os.path.join(ROOT, "regions", "de", "region.json"), encoding="utf-8") as f:
            numbers = json.load(f)["rules"]["letter_counts"]["values"].values()
        # a case of a skill is a story of an invented person: a number in it is a pay or a date, not a limit
        for name in (name for name in texts(shared(), SKILL_ROOT) if "/cases/" not in name):
            with self.subTest(file=name):
                self.assertEqual([n for n in numbers if int(n) > 9 and re.search(rf"\b{n}\b", read(name))], [])

    def test_the_check_finds_a_path_that_does_not_exist(self):
        known = shared()
        good = ("Run `python3 scripts/settings.py check`.", "Read my/rules.md last.", "See AGENTS.md.",
                "@AGENTS.md", "The file my/region/<pack>/region.json holds it.", "The folder scripts/ and my/.",
                "The runs are in my/search/runs.", "Read https://www.example/docs/page.html first.",
                "The key profile.limits.applications_week is a number.", "Read the file robots.txt of the host.",
                "Its robots.txt permits the path. Read https://<host>/robots.txt first.",
                "The rules go into .claude/settings.local.json.", "The folder optional/restricted-sources/ can be missing.",
                "EuGH 27.01.2005, C-188/03, the RL 2000/78/EG and BAG 10.06.2010, 2 AZR 541/09, in the form NNN/YY.",
                "The file `gmail-client.json` is in the folder `.config/agent-find-me-a-job` of the home folder.",
                "The folder holds `email.txt` and `email.json`. Read my/applications/<folder>/email.txt.",
                "It writes my/tracker/run-context.json, and you write my/tracker/updates.json.",
                "Open my/portfolio/portfolio.tex and my/portfolio/projects/NAME.tex.",
                "It writes my/cowork/job-application-tracker/SKILL.md and my/cowork/job-application-tracker.zip.",
                "The label `Job applications/Action needed` goes on such a mail.")
        for text in good:
            with self.subTest(text=text):
                self.assertEqual(missing(text, known), [])
        bad = {"Run `python3 scripts/no_such_tool.py`.": ["scripts/no_such_tool.py"],
               "Read my/lessons.md.": ["my/lessons.md"],
               "The file my/region/<pack>/regions.json and my/search/scoring-rule.md.":
                   ["my/region/<pack>/regions.json", "my/search/scoring-rule.md"],
               "See references/tone.md and README-old.md.": ["README-old.md", "references/tone.md"],
               "The file regions/<pack>/no-such-file.json.": ["regions/<pack>/no-such-file.json"],
               "The folder assets/.": ["assets/"], "The folder optional/other/.": ["optional/other/"],
               "The files my/tracker/other.json and my/applications/<folder>/email.json.":
                   ["my/applications/<folder>/email.json", "my/tracker/other.json"],
               "The files my/portfolio/other.tex and my/cowork/other/SKILL.md.":
                   ["my/cowork/other/SKILL.md", "my/portfolio/other.tex"],
               "The label `Job applications/Action needed/now.md` and the folder `Other label/Action`.":
                   ["applications/Action", "label/Action", "needed/now.md"],
               "Run optional/restricted-sources/no_such_tool.py.": ["optional/restricted-sources/no_such_tool.py"]}
        for text, paths in bad.items():
            with self.subTest(text=text):
                self.assertEqual(missing(text, known), paths)

    def test_the_ignore_file_of_the_repo_ignores_each_local_file(self):
        with tempfile.TemporaryDirectory() as repo:  # a new repo: no ignore rule of this computer counts
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            shutil.copy(os.path.join(ROOT, ".gitignore"), repo)
            for path in LOCAL_FILES:
                with self.subTest(path=path):
                    code = subprocess.run(["git", "-c", "core.excludesFile=", "check-ignore", "-q", path], cwd=repo)
                    self.assertEqual(code.returncode, 0, "a local file that the ignore file does not name can be shared")

    def test_each_optional_folder_is_a_shared_place_and_its_text_says_what_holds_without_it(self):
        allowed = read(".gitignore").splitlines()
        texts = {name: read(name) for name in (*RULE_FILES, *instructions(shared()))}
        for folder in OPTIONAL:
            with self.subTest(folder=folder):
                self.assertIn(f"!/{folder}", allowed)
                naming = [name for name, text in texts.items() if folder in text]
                self.assertTrue(naming, "no text names the folder: remove it from the list")
                self.assertEqual([name for name in naming if "When the folder is not there" not in texts[name]], [])

    def test_a_pointer_file_is_short_and_loads_the_rules(self):
        for name in POINTERS:
            with self.subTest(file=name):
                lines = read(name).splitlines()
                self.assertLessEqual(len(lines), 10)
                self.assertIn("@AGENTS.md", lines)

    def test_the_rules_name_the_rules_of_the_user_last(self):
        sections = re.split(r"(?m)^## ", read("AGENTS.md"))
        self.assertIn("my/rules.md", sections[-1])
        self.assertNotIn("my/rules.md", "".join(sections[1:-1]))

    def test_a_refusal_is_final_for_its_address_and_one_reader_has_a_named_fallback(self):
        part = next(s for s in re.split(r"(?m)^## ", read("AGENTS.md")) if s.startswith("6. "))
        for words in ("A refusal is final for its address", "try no other tool, no other client name and no other way",
                      "One reader has a second way, by design: the reader for LinkedIn.",
                      "also after a refusal, it runs one guest search of the same site itself, with the client name of this system",
                      "No other reader asks for a search in a second way, and you add none."):
            self.assertIn(words, part)
        # Each text of the readers names that fallback, and none says that there is no second way at all.
        for name in ("GLOSSARY.md", "docs/details.md", "docs/developer.md", "docs/sources-and-regions.md", "docs/when-a-step-fails.md"):
            with self.subTest(file=name):
                self.assertRegex(read(name), r"[^\n]*also (?:after|when)[^\n]*refus[^\n]*one guest search of the same site")
        for name in ("AGENTS.md", "GLOSSARY.md", "README.md", "docs/details.md", "docs/developer.md", "docs/sources-and-regions.md"):
            for old in ("no way around a refusal", "has no way around it", "nothing goes around it"):
                self.assertNotIn(old, read(name), name)

    def test_the_system_does_not_change_the_setup_of_the_agent_program_of_the_user(self):
        # The settings file of the system holds its three hooks and nothing else: no switch of the memory,
        # no permission rule, no plugin, no environment value.
        self.assertEqual(list(json.loads(read(CLAUDE_SETTINGS))), ["hooks"])
        part = next(s for s in re.split(r"(?m)^## ", read("AGENTS.md")) if s.startswith("9. "))
        for words in ("are the setup of the user", "The system switches none of them off",
                      "no rule of this file is stronger than an instruction of the user about them",
                      "no personal value of the user goes into a tracked file or into a commit",
                      "a memory tool that shares its notes with other people"):
            self.assertIn(words, part)
        # No text forbids a memory tool or says that the memory is off.
        for name in ("AGENTS.md", "INSTALL-FOR-AGENTS.md", "README.md", "docs/install.md", "docs/limits-cost-privacy.md",
                     ".claude/commands/setup.md", SETUP_TEXT):
            for old in ("Use no memory tool", "Leave it off", "memory of Claude Code is off", "turn memory tools off"):
                self.assertNotIn(old, read(name), name)
        for name in ("INSTALL-FOR-AGENTS.md", "docs/limits-cost-privacy.md"):
            self.assertIn("switches none of them off", read(name), name)


if __name__ == "__main__":
    unittest.main()
