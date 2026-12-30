#!/usr/bin/env python3
"""Tests of the state of setup (scripts/setup_state.py) and of the frame of the command file.

Each test works in a copy of the example person, or in an empty personal folder.

Run: python3 scripts/test_setup_state.py
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_state  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
FORM_ANSWERS = ("salary_expectation", "earliest_start", "relocation", "background_check", "travel", "gender",
                "disability", "right_to_work")  # the one screen of the forms step
# The kinds of data that setup never asks for. A salary expectation is not one of them.
SENSITIVE = re.compile(r"gender|disabilit|health|birth|nationalit|marital|religio|criminal|(?:current|past|last|present)(?: or past)? (?:salary|pay)", re.I)


def leaves(data):
    """Each value of a JSON structure, as text."""
    if isinstance(data, (dict, list)):
        return [leaf for one in (data.values() if isinstance(data, dict) else data) for leaf in leaves(one)]
    return [str(data)]


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my = os.path.join(self.top, "my")
        os.mkdir(self.my)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        patch = mock.patch.object(setup_state.system, "language", lambda: None)  # no test asks this computer
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None else os.environ.update({settings.VARIABLE: old}))

    def example(self):
        shutil.rmtree(self.my)
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), self.my)

    def repo(self):
        for args in (["init", "--quiet"], ["config", "user.name", "setup"], ["config", "user.email", "setup@localhost"]):
            subprocess.run(["git", "-C", self.my, *args], check=True, capture_output=True)

    def run_command(self, *args):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_state.main(list(args))
        self.out = out.getvalue()
        return code

    def states(self):
        return {step: state for step, state, _, _ in setup_state.steps()}

    def marks(self):
        with open(settings.path("setup-state"), encoding="utf-8") as f:
            return json.load(f)["steps"]


class Steps(Case):
    def test_an_empty_folder_starts_with_the_first_step(self):
        self.assertEqual(self.run_command("status"), 0)
        self.assertEqual(self.out.splitlines()[0], "start: not started")
        self.assertEqual(self.out.splitlines()[-1], "next: start")
        self.assertFalse(os.listdir(self.my))  # the status writes nothing

    def test_a_step_set_to_later_is_open_and_setup_goes_on(self):
        self.assertEqual(self.run_command("later", "start"), 0)
        self.assertEqual(self.marks(), {"start": "later"})
        self.run_command("status")
        self.assertIn("start: open\n", self.out)
        self.assertEqual(self.out.splitlines()[-1], "next: computer")

    def test_with_the_browser_part_open_the_accounts_step_is_open_and_the_next_line_names_the_command(self):
        settings.set("profile.alerts.reader", "on")  # the mail part is done; the user is not at the computer
        self.run_command("later", "accounts")
        self.assertEqual(self.states()["accounts"], "open")  # not "done": the browser part is open
        self.run_command("status")
        self.assertIn("accounts: open\n  to close it: /setup browser (the browser part: it needs you at this computer)\n", self.out)
        self.assertNotEqual(self.out.splitlines()[-1], "next: accounts")  # setup goes on with the next step
        settings.set("computer.forms", "own browser")  # the browser part saved its answer
        self.run_command("done", "accounts")
        self.assertEqual(self.states()["accounts"], "done")
        # The state of the accounts step names the way in which a form is filled.
        for way, words in (("own browser", "in the browser that you use"), ("browser", "with the browser extension"),
                           ("port", "through the port of the job browser"), ("by hand", "you fill them")):
            settings.set("computer.forms", way)
            self.run_command("status")
            self.assertRegex(self.out, rf"accounts: done\n(  .*\n)*  the forms: .*{words}")
            self.assertEqual("extension" in self.out, way in ("own browser", "browser"))  # the two ways that use one
        # Each other open step names its own command.
        self.run_command("later", "forms")
        self.run_command("status")
        self.assertIn("forms: open\n  to close it: /setup forms\n", self.out)

    def test_after_a_stop_the_status_names_what_was_kept_and_the_step_that_goes_on(self):
        self.example()
        self.repo()
        settings.set("profile.document_language", "German")
        settings.set("profile.chat_language", "German")
        settings.clear("profile.targets.titles")  # the stop came after one part of the targets step
        self.run_command("status")
        self.assertIn("region: done\n", self.out)
        self.assertIn("targets: started\n  kept: titles, scoring-rules\n  missing: profile.targets.titles\n", self.out)
        self.assertEqual(self.out.splitlines()[-1], "next: targets")
        self.assertFalse(os.path.exists(os.path.join(self.my, "setup-state.json")) and self.marks())  # no mark is needed

    def test_the_accept_of_the_cv_does_not_end_the_cv_step(self):
        self.example()
        self.repo()
        settings.set("profile.document_language", "German")
        settings.set("profile.chat_language", "German")
        self.assertEqual(self.states()["cv"], "done")
        settings.clear("setup-state.cv_checked")  # the stop came after the accept: the documents and the check are open
        self.run_command("status")
        self.assertIn("cv: started\n", self.out)
        self.assertIn("  missing: setup-state.cv_checked\n", self.out)
        self.assertEqual(self.out.splitlines()[-1], "next: cv")

    def test_the_start_step_is_not_done_before_the_chat_language_is_saved(self):
        self.example()
        self.repo()
        settings.set("profile.document_language", "German")
        settings.clear("profile.chat_language")  # the example person holds it: this is the state before the save
        self.assertEqual(self.states()["start"], "started")  # each other part of the step is there
        self.run_command("status")
        self.assertIn("  missing: profile.chat_language\n", self.out)
        self.assertEqual(self.out.splitlines()[-1], "next: start")  # a new session goes on there, and saves it
        settings.set("profile.chat_language", "German")
        self.assertEqual(self.states()["start"], "done")
        self.assertEqual(settings.get("profile.chat_language"), "German")  # a new read of the file: the value of a restart

    def test_the_accounts_step_is_not_done_before_the_answer_to_the_mail_question_is_saved(self):
        self.example()
        settings.clear("profile.alerts.reader")
        self.assertTrue(setup_state._kept("computer.forms"))  # the last part of the step is saved
        self.assertEqual(self.states()["accounts"], "started")
        self.run_command("status")
        self.assertIn("  missing: profile.alerts.reader\n", self.out)
        for answer in ("off", "on"):  # a "no" is an answer too: the question is not asked again
            settings.set("profile.alerts.reader", answer)
            self.assertEqual(self.states()["accounts"], "done", answer)

    def test_the_status_says_if_a_chat_language_is_saved_and_never_its_name(self):
        self.run_command("status")
        self.assertIn("chat language: not saved. Write in the language that the user writes in", self.out)
        self.assertIn("write in the language of this computer, and do not save it: English\n", self.out)
        with mock.patch.object(setup_state.system, "language", lambda: "it-IT"):  # the first screen speaks to this user
            self.run_command("status")
        self.assertIn("write in the language of this computer, and do not save it: it-IT\n", self.out)
        self.example()
        settings.set("profile.chat_language", "Plattdeutsch")
        self.run_command("status")
        self.assertIn("chat language: saved. Read it with `python3 scripts/settings.py get profile.chat_language`", self.out)
        self.assertNotIn("Plattdeutsch", self.out)
        self.assertNotIn("the language of this computer", self.out)
        self.assertTrue(self.out.splitlines()[-1].startswith("next: "))

    def test_the_status_holds_no_value_of_the_profile(self):
        self.example()
        self.run_command("status")
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            profile = json.load(f)
        for value in leaves(profile):
            if len(value) > 3:  # a shorter one, like the pack name, is a part of a field name
                self.assertNotIn(value, self.out)

    def test_a_changed_answer_marks_the_steps_that_use_it(self):
        self.example()
        settings.set("sources.%s.run.ended" % settings.get("profile.regions")[0], "2026-12-24")  # the sources step is done when a run of the user ended
        settings.set(setup_state.CHECK_ENDED, "2026-12-24")  # and the score check after it
        self.assertEqual(self.run_command("changed", "region"), 0)
        self.assertEqual(self.out, "repeat needed: sources\n")
        self.assertEqual(self.marks(), {})  # said first, saved only with --save
        self.run_command("changed", "region", "--save")
        self.assertEqual(self.out, "marked repeat needed: sources\n")
        self.assertEqual(self.marks(), {"sources": "repeat needed"})
        self.assertEqual(self.states()["sources"], "repeat needed")
        self.assertIn("sources", [step for step, state, _, _ in setup_state.steps() if state not in ("done", "open")])
        self.run_command("done", "sources")
        self.assertEqual((self.marks(), self.states()["sources"]), ({}, "done"))

    def test_a_setup_that_ended_before_the_score_check_had_a_day_stays_done(self):
        self.example()
        settings.set("sources.%s.run.ended" % settings.get("profile.regions")[0], "2026-12-24")
        self.assertEqual(self.states()["sources"], "started")  # the trial has no end: the score check is still to do
        settings.set("setup-state.trial.limits", "accepted")  # the trial comes after the sources step
        self.assertEqual(self.states()["sources"], "done")
        settings.set(setup_state.CHECK_ENDED, setup_state.RUNS)  # a new run of the sources step began
        self.assertEqual(self.states()["sources"], "started")
        self.run_command("done", "sources")
        self.assertEqual(self.states()["sources"], "done")

    def test_a_step_with_no_kept_part_and_an_open_step_do_not_repeat(self):
        self.run_command("later", "cv")
        self.run_command("changed", "start", "--save")
        self.assertEqual(self.out, "marked repeat needed: no step\n")
        self.assertEqual(self.marks(), {"cv": "later"})

    def test_with_each_step_done_or_open_there_is_no_next_step(self):
        self.example()
        self.repo()
        settings.set("profile.document_language", "German")
        settings.set("profile.chat_language", "German")
        settings.clear("computer.forms")  # the accounts step is not done
        for step, state, _, _ in setup_state.steps():
            if state != "done":
                self.run_command("later", step)
        self.run_command("status")
        self.assertEqual(self.out.splitlines()[-1], "next: none")
        self.assertIn("open", self.states().values())
        for step in self.marks():
            self.run_command("done", step)  # the end of a step removes its mark "later"
        self.assertEqual(self.marks(), {})

    def test_each_step_has_its_parts_and_repeats_only_later_steps(self):
        self.assertEqual(set(setup_state.PARTS), set(setup_state.STEPS))
        for part in (part for parts in setup_state.PARTS.values() for part in parts):  # each part has a known name
            if "." in part:
                settings._split(part.format(pack="de"))
            elif part != "repo":
                settings.path(part)
        for step, names in setup_state.REPEATS.items():
            for name in names:
                self.assertLess(setup_state.STEPS.index(step), setup_state.STEPS.index(name))

    def test_a_wrong_command_changes_nothing(self):
        for args in ((), ("later", "nothing"), ("changed", "start", "--now"), ("done",), ("status", "all")):
            self.assertEqual(self.run_command(*args), 2, args)
        self.assertFalse(os.listdir(self.my))


class Record(Case):
    def test_a_record_holds_the_settings_and_the_named_files_only(self):
        self.example()
        self.repo()
        self.assertEqual(self.run_command("edited", "facts.md"), 1)  # setup did not write it: no record holds it
        self.assertEqual(self.run_command("record", "the facts", "facts.md"), 0)
        self.assertEqual(self.run_command("edited", "facts.md", "profile.json"), 0)
        tracked = subprocess.run(["git", "-C", self.my, "ls-files"], capture_output=True, text=True).stdout.split()
        self.assertIn("facts.md", tracked)
        self.assertIn("region/de/sources.json", tracked)
        self.assertNotIn("rules.md", tracked)
        self.assertEqual(self.run_command("record", "nothing new"), 0)  # no change: no error

    def test_a_file_that_the_user_edited_is_found_with_its_difference(self):
        self.example()
        self.repo()
        self.run_command("record", "the facts", "facts.md", "rules.md")
        with open(os.path.join(self.my, "rules.md"), "a", encoding="utf-8") as f:
            f.write("a line of the user\n")
        self.run_command("record", "another part", "facts.md")  # a record of another file does not hide the edit
        self.assertEqual(self.run_command("edited", "rules.md"), 1)
        self.assertIn("+a line of the user", self.out)
        self.assertEqual(self.run_command("edited", "facts.md"), 0)

    def test_a_repo_that_gives_no_answer_counts_as_edited(self):
        self.example()
        self.repo()
        self.run_command("record", "the facts", "facts.md")
        with open(os.path.join(self.my, ".git", "index"), "w", encoding="utf-8") as f:
            f.write("broken")
        self.assertEqual(self.run_command("edited", "facts.md"), 1)
        self.assertIn("no answer", self.out)

    def test_a_file_name_that_starts_with_two_dots_is_in_the_folder(self):
        self.example()
        self.repo()
        self.assertEqual(self.run_command("record", "a part", "..notes.md"), 0)

    def test_with_no_repo_nothing_is_recorded(self):
        self.example()
        subprocess.run(["git", "-C", self.top, "init", "--quiet"], check=True)  # a repo around the personal folder
        self.assertEqual(self.run_command("record", "a part"), 1)
        self.assertEqual(self.run_command("edited", "facts.md"), 1)
        self.assertIn("/setup start", self.out)
        staged = subprocess.run(["git", "-C", self.top, "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True)
        self.assertEqual(staged.stdout, "")

    def test_a_path_with_my_and_a_full_path_find_the_file(self):
        self.example()
        self.repo()
        forms = ("facts.md", "my/facts.md", os.path.join(self.my, "facts.md"))
        for form in forms:  # a file that setup did not save counts as a file of the user
            self.assertEqual(self.run_command("edited", form), 1, form)
            self.assertIn("facts.md", self.out)
        for number, form in enumerate(forms):
            with open(os.path.join(self.my, "facts.md"), "a", encoding="utf-8") as f:
                f.write(f"line {number}\n")
            self.assertEqual(self.run_command("edited", form), 1, form)
            self.assertEqual(self.run_command("record", "the facts", form), 0, form)
            self.assertEqual(self.run_command("edited", form), 0, form)
            held = subprocess.run(["git", "-C", self.my, "show", "HEAD:facts.md"], capture_output=True, text=True).stdout
            self.assertIn(f"line {number}", held)

    def test_a_path_outside_the_personal_folder_is_refused(self):
        self.example()
        self.repo()
        for path in ("../other.txt", os.path.join(self.top, "other.txt")):
            self.assertEqual(self.run_command("record", "a part", path), 1)
            self.assertEqual(self.run_command("edited", path), 1)


class Faults(Case):
    """A setup session repairs no fault of the system: it notes the fault in one file of the personal folder."""

    def test_a_fault_is_one_note_with_the_step_what_is_wrong_and_the_words_of_the_user(self):
        self.example()
        self.repo()
        self.assertEqual(self.run_command("faults"), 0)
        self.assertIn("notes of faults: 0", self.out)
        with open(os.path.join(self.my, "rules.md"), "a", encoding="utf-8") as f:
            f.write("a line of another part\n")
        subprocess.run(["git", "-C", self.my, "add", "rules.md"], check=True)  # staged for another record
        self.assertEqual(self.run_command("fault", "cv", "The dates of a job break\nacross two lines.", "fix the dates"), 0)
        show = lambda *args: subprocess.run(["git", "-C", self.my, *args], capture_output=True, text=True).stdout  # noqa: E731
        self.assertEqual(show("show", "--name-only", "--format=", "HEAD").split(), ["setup-faults.md"])  # the record holds this file only
        self.assertEqual(show("diff", "--cached", "--name-only").split(), ["rules.md"])  # and the other file is still staged
        self.assertIn(setup_state.SAID, self.out)
        self.assertEqual(setup_state.SAID, "I wrote it down; setup goes on")
        self.assertNotIn("fix the dates", self.out)  # the output holds no word of the user
        self.assertEqual(self.run_command("fault", "other", "A tool has no help text."), 0)
        with open(os.path.join(self.my, "setup-faults.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith(setup_state.FAULTS_HEAD))
        self.assertEqual(len(re.findall(r"^## \d{4}-\d\d-\d\d, step: (?:cv|other)$", text, re.M)), 2)
        self.assertIn("- What: The dates of a job break across two lines.\n- The words of the user: fix the dates\n", text)
        self.assertEqual(text.count("The words of the user"), 1)
        self.assertEqual(self.run_command("faults"), 0)
        self.assertIn("notes of faults: 2", self.out)
        self.assertEqual(self.run_command("status"), 0)
        self.assertIn("notes of faults of the system: 2", self.out)
        tracked = subprocess.run(["git", "-C", self.my, "ls-files"], capture_output=True, text=True).stdout.split()
        self.assertIn("setup-faults.md", tracked)  # the note is recorded: a stop loses nothing
        self.assertEqual(self.run_command("edited", "setup-faults.md"), 0)

    def test_a_note_needs_a_step_and_a_sentence_and_works_with_no_repo(self):
        for args in (("fault",), ("fault", "cv"), ("fault", "kitchen", "words"), ("fault", "cv", " "), ("faults", "all")):
            self.assertEqual(self.run_command(*args), 2, args)
        self.assertFalse(os.listdir(self.my))
        self.assertEqual(self.run_command("fault", "start", "The first command fails."), 0)
        self.assertEqual(os.listdir(self.my), ["setup-faults.md"])
        self.assertEqual(self.run_command("status"), 0)
        self.assertEqual(self.states()["start"], "not started")  # a note is no part of a step


class CommandFile(unittest.TestCase):
    def setUp(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            self.text = f.read()

    def test_a_setup_session_changes_the_personal_folder_only_and_notes_a_fault(self):
        head = self.text[:self.text.index("## First: the kind of login")]
        self.assertIn("Rule 9 holds from the first turn: a setup session changes no file of the system.", head)
        rule = next(line for line in self.text.splitlines() if line.startswith("9. **"))
        for words in ("**Setup changes the personal folder only.**", "You write below `my/`, and nowhere else",
                      "the local git settings of this folder", "`.claude/settings.local.json` after the yes of the user",
                      "Never change, make or delete another file of this folder", "It repairs no fault of the system",
                      "python3 scripts/setup_state.py fault STEP", f'"{setup_state.SAID}"', "`my/setup-faults.md`"):
            self.assertIn(words, rule)
        # The offer to change a file of the system is in the text one time: in the rule that forbids it.
        offers = [line for line in self.text.splitlines() if re.search(r"May I (?:change|fix|repair|edit)", line)]
        self.assertEqual(offers, [rule])

    def test_each_word_of_the_system_has_its_half_sentence_and_the_approval_names_a_size(self):
        self.assertIn("python3 scripts/setup_state.py text words", self.read(".claude/commands/setup.md"))
        table = dict(re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", setup_state.text("words"), re.M))
        glossary = self.read("GLOSSARY.md").casefold()
        for word in ("guard of the personal folder", "script (of a language)", "pack", "shipped pack", "helper", "agent", "token",
                     "context", "hook", "job card", "tracker", "score", "flag", "answer file", "local test form", "portal", "vault"):
            self.assertIn(word, table)
            if word not in ("pack", "agent"):  # "Region pack" is the word of the glossary; the agent is the reader of the text
                self.assertIn(f"**{word}**:", glossary)
        # words of a computer and of other companies, which a user of the last practice run did not know
        for word in ("WSL", "git, a git repo", "plugin", "LaTeX", "venv", "allow rule", "batch", "robots.txt", "page reader", "outside reader",
                     "API key", "usage credits", "cache write", "task board", "scoring rules", "login helper", "captcha", "mail connection"):
            self.assertIn(word, table)
            self.assertLess(len(table[word]), 110)
        self.assertIn('say "three checks of git"', setup_state.text("words"))
        region = self.text[self.text.index("## /setup region"):self.text.index("## /setup targets")]
        self.assertEqual(region.count('<the sentences of the line "the size">'), 1)  # one notice for both ways
        self.assertNotIn("million tokens together", region)  # the command gives the size for the case of the user
        notice = [line for line in region.splitlines() if line.startswith("   > ")]
        for words in ("Your Claude plan covers this", "type `/usage` before and after", '<the sentence of the line "the cost">'):
            self.assertIn(words, "\n".join(notice))
        self.assertIn("30 to 38 US dollars", self.read("docs/states.md"))  # where the number comes from
        # The large job sites are read with no question before: the approval says so, and how to see and switch the sites.
        self.assertIn("sends requests to each job site of its list, the large ones too, before it asks you about them", "\n".join(notice))
        self.assertIn('type "show the job sites"', "\n".join(notice))
        start = self.text[self.text.index("### Step 0. Start"):self.text.index("### Step 1. Search")]
        for words in ('"show the job sites"', "python3 scripts/setup_sources.py screen PACK", "before the first request",
                      "came with the pack"):  # a shipped pack holds old tests: this user has none yet
            self.assertIn(words, start)
        self.assertEqual(self.read("docs/states.md").count("python3 scripts/setup_sources.py switch PACK ADDRESS off"), 1)

    def test_each_case_that_two_sessions_decided_in_two_ways_has_one_fixed_rule(self):
        part = lambda name, end: self.text[self.text.index("## /setup " + name):self.text.index("## /setup " + end)]  # noqa: E731
        start, computer, cv = part("start", "computer"), part("computer", "cv"), part("cv", "region")
        for words in ("A first message that is only a command, such as `/setup`, shows no language: write in the language of this "
                      "computer, and save no language yet", "when it names none, write in English", "in that language and in English", "the first sentence that the user writes", "A name of a place or a path shows no language",
                      '"I go on in English. You can write to me in another language at any time."', '"Write to me in your language, and I go on in it."',
                      'When the line says "not known", read the first ten lines of the text to name the language'):
            self.assertIn(words, start)
        for words in ("First run `claude plugin list`", "When it names `writing-process`", "ask nothing, and go on with part 8",
                      "look for the skill `writing-process:cover-letter` in the list of your skills"):  # the skill of the application command
            self.assertIn(words, computer)
        for words in ("Ask each user this one question", "Do not decide it from your own knowledge", "(no / its name / I do not know)",
                      'For "no" and for "I do not know", save nothing', "Save only a name"):
            self.assertIn(words, cv)
        self.assertNotIn("When you are sure", cv)

    def test_a_message_with_more_than_one_question_has_one_form_and_no_saved_status_word(self):
        rules = {line.split(".")[0]: line for line in self.text.splitlines() if re.match(r"\d+\. \*\*", line)}
        for words in ('starts with the word "Question" and its number: "Question 1:", "Question 2:"',
                      "the terminal can hide a list mark", '"Answer with the number of each question, for example: 1 ok, 2 later."',
                      "The example uses the real answers of these questions", "**One message holds the questions of one part.**",
                      "The next part starts after the answer, unless its text says that it shares the message."):
            self.assertIn(words, rules["14"])
        for words in ("One question asks one thing", "Show no word as a file saves it", "a status word of a source"):
            self.assertIn(words, rules["15"])
        # Each fixed text that asks more than one question has the form of rule 14.
        asked = [quoted for line in self.text.splitlines() if not line.startswith(("14.", "15."))
                 for quoted in re.findall(r'"([^"]*)"', line) if quoted.count("?") > 1]
        self.assertEqual(asked, [])
        targets = self.text[self.text.index("## /setup targets"):self.text.index("## /setup sources")]
        self.assertEqual(re.findall(r'"(Question \d):', targets), ["Question 1", "Question 2", "Question 3"])
        # The screen of the sources is in plain words, and one command shows the quotes.
        screen = self.text[self.text.index("### The screen of the sources"):self.text.index("### The readers of the optional part")]
        for words in ("The lines are in plain words", "The first line is the one count", "Add no text of the terms, no status word of the sources file",
                      "no command line", "show the terms", "screen PACK quotes", "This is the only question about the sources"):
            self.assertIn(words, screen)
        # The long texts of the readers come only when the user asks for them, or before a reader is switched on.
        readers = self.text[self.text.index("### The readers of the optional part"):self.text.index("### The score check")]
        for words in ("Show the user none of its texts, and ask no second question about a switch", "show the text of that reader first, word for word"):
            self.assertIn(words, readers)
        for line in self.text.splitlines():  # a saved status word is named only where the text forbids to show it
            if re.search(r'"(?:unclear|forbidden), (?:on by default|switched on by the user)"', line):
                self.fail(line)
        with open(os.path.join(ROOT, ".claude", "commands", "setup-timer.md"), encoding="utf-8") as f:
            self.assertIn("Tell the user two sentences only, before the proposal", f.read())

    def test_a_session_loads_the_setup_text_one_part_at_a_time(self):
        with open(os.path.join(ROOT, ".claude", "commands", "setup.md"), encoding="utf-8") as f:
            command = f.read()
        self.assertLess(len(command), 3000)  # the file that each session loads is short
        for words in ("Argument: `$ARGUMENTS`", "python3 scripts/setup_state.py text rules", "python3 scripts/setup_state.py text STEP",
                      "Never open the file of the whole text", "runs in a helper",
                      "For the arguments `browser` and `helper`, load `accounts`", "For the argument `permissions`, load `computer`"):
            self.assertIn(words, command)
        # Each part is a part of the whole text, in its words, and no part is as long as the whole text was.
        parts = [setup_state.text("rules")]
        self.assertIn("Each tool prints its form and its examples with `--help`", parts[0])  # so no session opens a script
        for step in (*setup_state.STEPS, "words", "timer", "portfolio", "cowork"):
            first = setup_state.text(step)
            self.assertTrue(first.startswith(f"## /setup {step}\n"), step)
            more = re.findall(rf"`python3 scripts/setup_state\.py text {step} (\d+)`", first)
            parts += [first.split("\nThis step has more parts.")[0], *(setup_state.text(step, n) for n in more)]
        for part in parts:
            self.assertIn(part, self.text)
            self.assertLess(len(part), 16000)
        self.assertGreater(sum(map(len, parts)), 0.98 * len(self.text))  # no step is left out
        self.assertGreater(len(self.text), 5 * max(map(len, parts)))
        self.assertEqual(len(setup_state.text("sizes").splitlines()), 1 + len(setup_state.STEPS) + 4)
        for args in (("text", "kitchen"), ("text", "cv", "9"), ("text", "rules", "1"), ("text",)):
            self.assertEqual(self.run_text(*args), 2, args)
        self.assertEqual(self.run_text("text", "region", "1"), 0)
        # The research of a region with no pack runs in a helper, and its result has a fixed, small form.
        self.assertIn("### A country with no shipped pack", self.out)
        for words in ("The region builder, in a helper", "Your last message is the output of the command "
                      "`python3 scripts/setup_region.py end PACK`", "Give back no text of a page and no text of a rule"):
            self.assertIn(words, self.out)
        self.assertIn("it gives back three lines only", setup_state.text("sources", 4))
        # Three more kinds of source work run in a helper, each with a short result that the text fixes.
        for words in ("**The tests run in a helper.**", "It gives back no ad and no text of a page",
                      "the helper is that agent: give it this section, the pack and the address",
                      "The helper gives back two lines only"):
            self.assertIn(words, setup_state.text("sources", 4))
        for words in ("The read of the ads runs in a helper", "It gives back one line for each ad only",
                      "It gives back no full text of an ad, and it changes no rule"):
            self.assertIn(words, setup_state.text("sources", 9))
        for words in ("the tests of the sources", "the test of a reader in a browser", "the read of the ads of the score check"):
            self.assertIn(words, command)

    def run_text(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_state.main(list(args))
        self.out = out.getvalue()
        return code

    def test_no_step_tells_the_session_to_write_a_tracked_file(self):
        # Each step names the places that it writes. A place is below my/, or it is one of the places that rule 9 names.
        named = [line for line in self.text.splitlines() if re.search(r"The step writes (?:these places only|`)", line)]
        self.assertGreaterEqual(len(named), 6)
        for line in named:
            for place in re.findall(r"`([^`]+)`", line.split("The step writes", 1)[1].split(". ")[0]):
                if re.fullmatch(r"[\w./<>-]+", place) and ("/" in place or "." in place):
                    self.assertTrue(place.startswith("my/") or place == ".claude/settings.local.json", line)
        # No sentence tells the session to edit, to write or to change a file of a tracked folder.
        tracked = r"`(?:scripts|latex|regions|optional|examples|docs|\.claude/(?:commands|skills|agents))/[^`]*`"
        for line in self.text.splitlines():
            for sentence in re.split(r"(?<=[.:;]) ", line):
                if re.search(rf"\b(?:[Ee]dit|[Ww]rite (?:to|into)|[Cc]hange|[Rr]epair|[Cc]orrect) (?:the (?:file|tool|style|text) )?{tracked}", sentence):
                    self.fail(sentence)

    def test_the_steps_have_their_names_in_the_order_of_the_script(self):
        self.assertEqual(tuple(re.findall(r"^## /setup (\w+)$", self.text, re.M)[:9]), setup_state.STEPS)
        for part in ("check", "browser", "permissions", "cowork", "timer"):
            self.assertTrue(f"/setup {part}" in self.text, part)

    def test_the_rules_and_the_four_screens_are_there(self):
        self.assertEqual(len(re.findall(r"^\d+\. \*\*", self.text[self.text.index("## Rules for every step"):self.text.index("## The four screens")], re.M)), 15)
        self.assertEqual(len(re.findall(r"^### Screen: ", self.text, re.M)), 4)
        for words in ("ok / change / later", "repeat needed", "setup_state.py record", "setup_state.py edited"):
            self.assertIn(words, self.text)

    def test_no_question_asks_for_a_sensitive_kind_of_data(self):
        asks = [line for line in self.text.splitlines() if "?" in line or re.search(r"\bAsks?\b", line)]
        self.assertGreater(len(asks), 10)
        for line in asks:
            self.assertIsNone(SENSITIVE.search(line), line)
            self.assertIsNone(re.search(r"password|API key|login code", line), line)
        never = next(line for line in self.text.splitlines() if line.startswith("- **Never asked in setup:**"))
        self.assertEqual(len(SENSITIVE.findall(never)), 7)  # the list names each kind, and it is no question
        self.assertIsNone(re.search("gender|disabilit", never))  # these two have an optional line on one screen
        optional = next(line for line in self.text.splitlines() if line.startswith("- **One optional line in setup"))
        self.assertEqual(len(SENSITIVE.findall(optional)), 2)
        self.assertIn('"prefer not to say" is an answer', optional)

    def test_a_new_session_reads_the_chat_language_and_the_start_step_saves_it(self):
        frame = self.text[:self.text.index("## The steps")]
        self.assertIn('Do what its line "chat language" says before you write the first sentence', frame)
        self.assertIn('python3 scripts/settings.py set profile.chat_language "<the language>"', frame)
        start = self.text[self.text.index("## /setup start"):self.text.index("## /setup computer")]
        self.assertIn("save its name now (rule 11)", start)
        self.assertNotIn("save it only when the user names one", self.text)

    def test_the_questions_of_the_accounts_step_are_plain_and_each_one_asks_one_thing(self):
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        for words in ("Until this part is done, I fill no form", "you sign in to that extension with the account of your agent program",
                      "(a site where you need an account and a login)", "Do you want me to type your logins from that program? (yes / no: I sign in myself)",
                      "A vault is a folder of logins in that program. (its name)", "`/setup helper` runs part 8 alone",
                      "the user answered before: ask nothing. With `/setup helper`, ask again in each case."):
            self.assertIn(words, step)
        self.assertNotIn("the name of that program and the name of the vault", step)
        self.assertIn("`/setup helper`", self.text[:self.text.index("## Rules for every step")])
        self.assertIn("For the arguments `browser` and `helper`, load `accounts`", self.read(".claude/commands/setup.md"))
        mail = self.read(".claude/commands/setup-accounts.md")
        question = mail[mail.index("## Step 2."):mail.index("## Step 3.")]
        for words in ("I open an email only when it is of one of these two kinds", "With this yes I change nothing in your mailbox", "May I read your job mail? (yes / no / later)"):
            self.assertIn(words, question)
        self.assertNotIn("Google", question)
        self.assertIn("Never offer it by yourself", mail)
        self.assertIn("(it is connected now / go on with no mail)", mail)

    def test_the_accounts_step_asks_for_the_job_mail_before_the_step_can_be_done(self):
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        mail, browser = step.index("2. **The job mail.**"), step.index("3. **The job browser: one question.**")
        self.assertLess(mail, browser)  # the step is done with the last part: the mail comes before it
        for words in ("profile.alerts.reader", ".claude/commands/setup-accounts.md", "do not ask again"):
            self.assertIn(words, step[mail:browser])
        self.assertNotIn("not in this order", self.text)
        # No tab and no window before the user said that they are at the computer; "no" leaves the step open.
        asks = step.index("Do you have time for the browser part now, at this computer?")
        self.assertLess(asks, browser)
        self.assertLess(asks, step.index("scripts/form_browser.sh"))
        away = step[asks:browser]
        for words in ("open no tab and no window", 'record no "forms by hand"', "python3 scripts/setup_state.py later accounts",
                      "`/setup browser`"):
            self.assertIn(words, away)
        trial = self.text[self.text.index("## /setup trial"):]
        self.assertIn("the browser part of the accounts step is open", trial)
        start = self.text[self.text.index("## /setup start"):self.text.index("## /setup computer")]
        self.assertIn("part 2 of the accounts step asks before it reads", start)

    def test_the_browser_part_has_two_ways_and_the_one_with_no_extension_names_none_on_the_screen(self):
        first, with_tools, without = (setup_state.text("accounts", *n) for n in ((), (1,), (2,)))
        # The agent finds its way by itself, before the first question of the browser part.
        self.assertIn("Do I have a tool that lists the connected browsers, each with its device ID?", first)
        self.assertIn("load them first, then look again", first)
        self.assertIn("Never ask the user which agent program they use", first)
        # Claude Code gets the offer of its extension also before the user installed it.
        self.assertIn("- Yes, or you are Claude Code: `python3 scripts/setup_state.py text accounts 1`.", first)
        self.assertLess(first.index("each with its device ID?"), first.index("7. **The scheduled tracker update.**"))
        for words in ("Load one of the two, never both", "text accounts 1", "text accounts 2"):
            self.assertIn(words, first)
        # What the agent says at the start of the step (rule 10) holds for each user.
        for line in first.splitlines()[1:6]:
            self.assertNotRegex(line, "extension|device ID")
        # With the tools: the parts as they were. With no such tools: two questions less and no such word on a screen.
        for words in ("Do you have time for the browser part now, at this computer?", "3. **The job browser: one question.**",
                      "6. **The device ID, with a marker tab.**"):
            self.assertIn(words, with_tools)
            self.assertNotIn(words, without)
        self.assertIn("python3 scripts/form_port.py test", with_tools)
        self.assertNotIn("extension", without.lower())
        self.assertEqual(without.count("?"), 1)
        self.assertIn("Do you have time now? (yes / later)", without)
        order = [without.index(words) for words in (
            "Do you have time now?", "python3 scripts/setup_browser.py look", "scripts/form_browser.sh",
            "python3 scripts/form_port.py test", "python3 scripts/setup_browser.py by-hand")]
        self.assertEqual(order, sorted(order))
        for words in ("open no tab and no window", 'record no "forms by hand"', "python3 scripts/setup_state.py later accounts", "`/setup browser`"):
            self.assertIn(words, without)

    def test_on_both_ways_the_user_learns_where_to_sign_in_before_the_first_application(self):
        first, with_tools, without = (setup_state.text("accounts", *n) for n in ((), (1,), (2,)))
        # For each user, before the browser part: the second line of the defaults says who signs in, and where.
        self.assertLess(first.index("python3 scripts/setup_browser.py defaults"), first.index("The parts 3 to 6"))
        self.assertIn("the user signs in to the portals or the login helper does", first)
        self.assertIn("the user signs in to each portal in the job browser", first)
        # In the window of a new profile, on each way, the user signs in by hand.
        self.assertIn("Sign in there to each job portal on which you apply", without)
        by_hand = with_tools[with_tools.index("5. **By hand"):with_tools.index("6. **The device ID")]
        self.assertIn("each portal on which the user applies", by_hand)
        self.assertLess(self.text.index("5. **By hand: the sign-in.**"), self.text.index("## /setup trial"))

    def test_with_no_supported_browser_the_message_comes_before_each_question_that_needs_one(self):
        first = setup_state.text("accounts")
        look = first.index("python3 scripts/setup_browser.py list")
        self.assertLess(first.index("2. **The job mail.**"), look)  # the mail needs no browser
        for later in ("text accounts 1", "text accounts 2", "Do you want me to type your logins"):
            self.assertLess(look, first.index(later))
        none = first[look:first.index("Ask yourself, not the user")]
        for words in ("Exit 1", "say the line, which names the browsers to install", "python3 scripts/setup_state.py later accounts", "Ask no question of the parts 3 to 6 and of part 8",
                      'Record no "forms by hand"'):
            self.assertIn(words, none)
        self.assertIn("it runs part 8 when it was left out", first)  # /setup browser asks it after the install

    def test_a_notice_period_is_saved_under_its_own_name_too(self):
        step = self.text[self.text.index("## /setup forms"):self.text.index("## /setup trial")]
        self.assertIn("apply_form.py remember notice_period '<the notice period>' 'What is your notice period?'", step)
        with open(os.path.join(ROOT, "scripts", "test-form.html"), encoding="utf-8") as f:
            self.assertIn('name="notice_period"', f.read())  # the field of a form that asked the user a second time

    def test_the_card_of_the_trial_is_not_left_as_todo(self):
        step = self.text[self.text.index("## /setup trial"):self.text.index("## /setup timer")]
        for words in ("status `doing`, not `todo`", "python3 scripts/board.py claim <number>",
                      "do not promise the local test form", "list of `/setup check`, with the same count"):
            self.assertIn(words, step)

    def test_the_travel_is_asked_before_the_first_search_and_the_scoring_rules_hold_no_place(self):
        step = self.text[self.text.index("## /setup targets"):self.text.index("## /setup sources")]
        self.assertIn("python3 scripts/apply_form.py remember travel '<the answer>'", step)
        self.assertIn("Write no line about a place or about travel into the scoring rules", step)

    def test_the_cv_is_compiled_again_with_the_rules_of_the_region(self):
        # a rule can ask for the full address: the CV and each letter then print the same lines
        step = self.text[self.text.index("## /setup region"):self.text.index("## /setup targets")]
        for part in step.split("### A country with no shipped pack"):
            self.assertLess(part.index("`python3 scripts/setup_cv.py compile`"), part.index("`python3 scripts/setup_state.py done region`"))

    def test_the_count_of_the_job_cards_is_said_when_they_are_made(self):
        check = self.text[self.text.index("### The score check"):self.text.index("## /setup accounts")]
        self.assertIn("Tell the user the count in your next message, also when another step runs then", check)
        with open(os.path.join(ROOT, ".claude", "skills", "job-search", "SKILL.md"), encoding="utf-8") as f:
            head = " ".join(f.read().split("---")[1].split())
        self.assertIn('"show the jobs to judge"', head)

    def test_the_trial_takes_no_job_with_a_flag_with_no_question(self):
        step = self.text[self.text.index("## /setup trial"):self.text.index("## /setup timer")]
        self.assertIn("python3 scripts/setup_trial.py best", step)
        self.assertIn("When it prints a question, ask it before the application", step)

    def test_the_forms_step_names_its_eight_answers_and_the_lists_are_there(self):
        step = self.text[self.text.index("## /setup forms"):self.text.index("## /setup trial")]
        self.assertEqual(len(FORM_ANSWERS), 8)
        self.assertNotIn("right_to_work", step)  # the right to work has one name, the one of the CV step
        for name in (*FORM_ANSWERS[:-1], "work_permit"):
            self.assertIn(f"`profile.form_answers.{name}`", step)
        # single quotes: the shell changes no sign. Each answer is saved with its question.
        self.assertIn("python3 scripts/apply_form.py remember <name> '<the answer>' '<the line on the screen>'", step)
        self.assertNotIn("settings.py set profile.form_answers", self.text)
        for words in ("setup_state.py later forms", "the command `remember` of `scripts/apply_form.py`",
                      "Sending and submitting", "stays as it is",
                      "Do I search there too? (yes / no)", "Do not send the user to another step for this"):
            self.assertIn(words, step)
        for words in ("- **A clear yes each time:**", "- **Never, with no switch in setup:**", "- **Never asked in the chat:**",
                      "- **One answer in setup, and then no question for each time:**"):
            self.assertIn(words, self.text)

    def test_setup_asks_one_time_for_the_four_switches_of_an_application_with_on_as_the_proposal(self):
        screen = self.text[self.text.index("### Screen: Sending and submitting"):self.text.index("### Screen: Sensitive answers")]
        self.assertIn("python3 scripts/setup_browser.py switches", screen)
        self.assertIn("only the switches that do something in this setup now", screen)
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        # the question comes last: before the way of the forms is known, a switch can do nothing
        self.assertGreater(step.index("9. **Sending and submitting.**"), step.index("8. **The login helper.**"))
        self.assertNotIn("python3 scripts/settings.py set KEY", step[:step.index("9. **Sending and submitting.**")])
        for key in ("profile.apply.submit", "profile.apply.consent", "profile.apply.accounts", "profile.email.send"):
            self.assertIn(f"`{key}`", step)
            self.assertEqual(settings.FIELDS[key], ("switch", False))  # no value is no fault: the default is on
        self.assertIn("A switch with an answer is not asked again", step)
        never = next(line for line in self.text.splitlines() if line.startswith("- **Never, with no switch in setup:**"))
        self.assertIn("solve a captcha, use a proxy or a stealth mode", never)

    def test_the_text_names_the_remote_sources_the_line_of_the_weaker_check_and_the_question_for_the_agent_program(self):
        sources = self.text[self.text.index("### Step 0. Start"):self.text.index("### Step 1. Search")]
        self.assertIn('When `start` names Remote OK, Jobicy or Himalayas in "on by default", these are the sources of the pack '
                      "for remote work. Do no research for remote job boards.", sources)
        region = self.text[self.text.index("## /setup region"):self.text.index("## /setup targets")]
        self.assertIn("When the builder still prints the line after you gave the phrases, tell the user that line.", region)
        self.assertIn("`guard_phrases`", region)
        self.assertNotIn("knows English, German and Portuguese only", self.text)
        computer = self.text[self.text.index("## /setup computer"):self.text.index("## /setup cv")]
        self.assertNotIn("Ask which agent program", self.text)  # rule 1: setup asks for no value that it can find
        self.assertIn("Never ask which agent program the user has: you run in it, and you know its name. For Claude Code, "
                      "say nothing and go on. For OpenCode, run `python3 scripts/model_call.py program opencode`: it needs no "
                      "arguments, and it takes the model that the user has in OpenCode. For another program, run "
                      "`python3 scripts/model_call.py program NAME 'ARGUMENTS' 'AGENT_ARGUMENTS'`. Tell the user its one line.",
                      computer)

    def test_no_screen_of_a_mail_part_says_not_tested_and_a_part_with_no_real_run_is_not_offered(self):
        texts = {name: self.read(name) for name in (".claude/commands/setup-accounts.md", ".claude/commands/setup-timer.md",
                                                    ".claude/skills/label-job-emails/SKILL.md")}
        for name, text in texts.items():
            self.assertNotIn("not tested", text, name)
            self.assertIn("python3 scripts/setup_state.py tested", text, name)
        # The list of the parts: the job mail part had its run, the labels and the timer had none.
        self.assertEqual((setup_state.tested("job-mail"), setup_state.tested("labels"), setup_state.tested("tracker-timer")),
                         ("2026-12-28", None, None))
        case = Case("run_command")
        self.assertEqual(case.run_command("tested", "job-mail"), 0)
        self.assertIn("it ran on a real mailbox on 2026-12-28", case.out)
        for part in ("labels", "tracker-timer"):
            self.assertEqual(case.run_command("tested", part), 1)
            self.assertIn("Setup does not offer this part", case.out)
            self.assertNotIn("not tested", case.out)
        self.assertEqual(case.run_command("tested", "other"), 2)
        # The accounts step asks the list before it offers the timer, and the labels part before its question.
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        timer = step[step.index("7. **The scheduled tracker update.**"):step.index("8. **The login helper.**")]
        self.assertLess(timer.index("python3 scripts/setup_state.py tested tracker-timer"), timer.index("setup-timer.md"))
        self.assertIn("Say nothing about the timer", timer)
        labels = texts[".claude/commands/setup-accounts.md"]
        self.assertLess(labels.index("python3 scripts/setup_state.py tested labels"), labels.index('"Create these labels?"'))
        # The docs hold the date of the run of each part, or say that it had none.
        states = self.read("docs/states.md")
        for words in ("One run on a real mailbox, on 2026-12-28", "Setup does not offer it: `/setup timer` starts it",
                      "Setup does not offer the labels"):
            self.assertIn(words, states)
        # Each text about the timer follows this: the user starts the untested part by name, and no text says that setup offers it.
        for name in (".claude/setup-text.md", "CHANGELOG.md", "docs/daily-use.md", "docs/reference.md",
                     "docs/limits-cost-privacy.md", "docs/install.md"):
            text = self.read(name)
            if name == "CHANGELOG.md":  # the newest entry that names the timer: an older one says what that version did
                text = next(entry for entry in text.split("\n## ")[1:] if "timer" in entry)
            lines = [line for line in text.splitlines() if "timer" in line and "by name" in line]
            self.assertTrue(lines, name)
            for line in text.splitlines():
                self.assertFalse("timer" in line.lower() and 'with "on" as the proposal' in line, f"{name}: {line[:80]}")

    def read(self, name):
        with open(os.path.join(ROOT, *name.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_the_accounts_step_offers_the_timer_in_the_main_order_with_on_as_the_proposal(self):
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        self.assertIn("7. **The scheduled tracker update.**", step)
        self.assertIn(".claude/commands/setup-timer.md", step)
        self.assertIn('Its proposal is "on"', step)
        self.assertNotIn("`/setup timer`, and `/setup portfolio`", self.text)  # the timer is no optional part after the trial
        with open(os.path.join(ROOT, ".claude", "commands", "setup-timer.md"), encoding="utf-8") as f:
            timer = f.read()
        for words in ("The proposal is: on", "friday", "(ok / change / later)"):
            self.assertIn(words, timer)


class FormAnswers(Case):
    def test_the_screen_can_be_skipped_and_the_profile_check_still_passes(self):
        self.example()
        settings.clear("profile.form_answers")
        self.assertEqual(self.run_command("later", "forms"), 0)
        self.assertEqual(self.states()["forms"], "open")
        self.assertEqual(settings.check(), [])
        self.assertNotIn("forms", setup_state.REPEATS)  # no step waits for the form answers

    def test_each_of_the_four_answers_is_saved_alone_and_one_answer_ends_the_step(self):
        self.example()
        for name in set(FORM_ANSWERS) - {"travel"}:
            settings.clear("profile.form_answers")
            self.assertEqual(self.states()["forms"], "not started")
            settings.set(f"profile.form_answers.{name}", 'an answer with $1 and "signs"')
            self.assertEqual(settings.get("profile.form_answers"), {name: 'an answer with $1 and "signs"'})
            self.assertEqual(self.states()["forms"], "done")
            self.assertEqual(settings.check(), [])

    def test_an_answer_of_another_step_does_not_end_the_forms_step(self):
        self.example()
        settings.clear("profile.form_answers")
        settings.set("profile.form_answers.work_permit", "an answer of the CV step")
        settings.set("profile.form_answers.licence_number", "an answer of the CV step")
        settings.set("profile.form_answers.travel", "an answer of the targets step")
        self.assertEqual(self.states()["forms"], "not started")  # the screen of the forms step was not shown yet
        self.assertEqual(setup_state.FORM_ANSWERS, FORM_ANSWERS)

    def test_an_answer_of_the_cv_step_does_not_end_the_forms_step(self):
        self.example()
        settings.clear("profile.form_answers")
        settings.set("profile.form_answers.work_permit", "no")  # the CV step saves these two
        settings.set("profile.form_answers.licence_number", "none")
        self.assertEqual(self.states()["forms"], "not started")
        settings.set("profile.form_answers.relocation", "yes")
        self.assertEqual(self.states()["forms"], "done")

    def test_an_answer_that_the_cv_step_saved_does_not_end_the_step(self):
        self.example()
        settings.clear("profile.form_answers")
        for name in ("work_permit", "licence_number"):  # the CV step asks for these two
            settings.set(f"profile.form_answers.{name}", "an answer")
        self.assertEqual(self.states()["forms"], "not started")
        settings.set("profile.form_answers.relocation", "an answer")
        self.assertEqual(self.states()["forms"], "done")


if __name__ == "__main__":
    unittest.main()
