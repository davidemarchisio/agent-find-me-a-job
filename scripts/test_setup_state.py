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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_state  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
FORM_ANSWERS = ("salary_expectation", "earliest_start", "relocation", "background_check", "travel", "gender",
                "disability")  # the one screen of the forms step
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
        self.example()
        settings.set("profile.chat_language", "Plattdeutsch")
        self.run_command("status")
        self.assertIn("chat language: saved. Read it with `python3 scripts/settings.py get profile.chat_language`", self.out)
        self.assertNotIn("Plattdeutsch", self.out)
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

    def test_a_path_outside_the_personal_folder_is_refused(self):
        self.example()
        self.repo()
        for path in ("../other.txt", os.path.join(self.top, "other.txt")):
            self.assertEqual(self.run_command("record", "a part", path), 1)
            self.assertEqual(self.run_command("edited", path), 1)


class CommandFile(unittest.TestCase):
    def setUp(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            self.text = f.read()

    def test_the_steps_have_their_names_in_the_order_of_the_script(self):
        self.assertEqual(tuple(re.findall(r"^## /setup (\w+)$", self.text, re.M)[:9]), setup_state.STEPS)
        for part in ("check", "browser", "permissions", "cowork", "timer"):
            self.assertTrue(f"/setup {part}" in self.text, part)

    def test_the_rules_and_the_four_screens_are_there(self):
        self.assertEqual(len(re.findall(r"^\d+\. \*\*", self.text[self.text.index("## Rules for every step"):self.text.index("## The four screens")], re.M)), 13)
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

    def test_the_accounts_step_asks_for_the_job_mail_before_the_step_can_be_done(self):
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        mail, browser = step.index("2. **The job mail.**"), step.index("3. **The job browser.**")
        self.assertLess(mail, browser)  # the step is done with the last part: the mail comes before it
        for words in ("profile.alerts.reader", ".claude/commands/setup-accounts.md", "do not ask again"):
            self.assertIn(words, step[mail:browser])
        self.assertNotIn("not in this order", self.text)
        start = self.text[self.text.index("## /setup start"):self.text.index("## /setup computer")]
        self.assertIn("part 2 of the accounts step asks before it reads", start)

    def test_a_notice_period_is_saved_under_its_own_name_too(self):
        step = self.text[self.text.index("## /setup forms"):self.text.index("## /setup trial")]
        self.assertIn("profile.form_answers.notice_period '<the notice period>'", step)
        with open(os.path.join(ROOT, "scripts", "test-form.html"), encoding="utf-8") as f:
            self.assertIn('name="notice_period"', f.read())  # the field of a form that asked the user a second time

    def test_the_card_of_the_trial_is_not_left_as_todo(self):
        step = self.text[self.text.index("## /setup trial"):self.text.index("## /setup timer")]
        for words in ("status `doing`, not `todo`", "python3 scripts/board.py claim <number>",
                      "do not promise the local test form", "list of `/setup check`, with the same count"):
            self.assertIn(words, step)

    def test_the_forms_step_names_its_seven_answers_and_the_lists_are_there(self):
        step = self.text[self.text.index("## /setup forms"):self.text.index("## /setup trial")]
        self.assertEqual(len(FORM_ANSWERS), 7)
        for name in FORM_ANSWERS:
            self.assertIn(f"`profile.form_answers.{name}`", step)
        self.assertIn("profile.form_answers.<name> '<the answer>'", step)  # single quotes: the shell changes no sign
        for words in ("setup_state.py later forms", "the command `remember` of `scripts/apply_form.py`",
                      "Sending and submitting", "stays as it is"):
            self.assertIn(words, step)
        for words in ("- **A clear yes each time:**", "- **Never, with no switch in setup:**", "- **Never asked in the chat:**",
                      "- **One answer in setup, and then no question for each time:**"):
            self.assertIn(words, self.text)

    def test_setup_asks_one_time_for_the_four_switches_of_an_application_with_on_as_the_proposal(self):
        screen = self.text[self.text.index("### Screen: Sending and submitting"):self.text.index("### Screen: Sensitive answers")]
        for words in ("Submit:", "Consent:", "New accounts:", "Email:", "I solve no captcha", "Keep all four on? (ok / change / later)"):
            self.assertIn(words, screen)
        step = self.text[self.text.index("## /setup accounts"):self.text.index("## /setup forms")]
        for key in ("profile.apply.submit", "profile.apply.consent", "profile.apply.accounts", "profile.email.send"):
            self.assertIn(f"`{key}`", step)
            self.assertEqual(settings.FIELDS[key], ("switch", False))  # no value is no fault: the default is on
        self.assertIn("you do not show it again", step)
        never = next(line for line in self.text.splitlines() if line.startswith("- **Never, with no switch in setup:**"))
        self.assertIn("solve a captcha, use a proxy or a stealth mode", never)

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
        for name in FORM_ANSWERS:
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
