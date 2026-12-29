#!/usr/bin/env python3
"""Tests of the CV step of setup (scripts/setup_cv.py).

Each test works in an empty personal folder inside a new outer repo. The CV file is the invented CV
of the example person, made as a PDF from its text. The read is what an agent gives after it read
that file: each value in it is a value of the example person.

Run: python3 scripts/test_setup_cv.py
"""
import contextlib
import datetime
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import documents  # noqa: E402
import latex_build  # noqa: E402
import make_cv_file  # noqa: E402
import settings  # noqa: E402
import setup_cv  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
PACK = "de"  # the shipped pack of the country of the example person
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext"))
BIRTH, STATUS = "01.02.1980", "ledig"  # invented sensitive values of an old CV
NO_NUMBER = "Wareneingang, Kommissionierung und Verladung"


def example(*parts):
    with open(os.path.join(PERSON, *parts), encoding="utf-8") as f:
        return f.read()


def the_read():
    """The read of the CV of the example person."""
    person = json.loads(example("profile.json"))["person"]
    return {
        "origin": "cv.pdf",
        "person": {name: value for name, value in person.items() if name != "country"},
        "languages": {"Deutsch": "Muttersprache", "Englisch": "gut"},
        "sections": [
            {"name": "experience", "heading": "Berufserfahrung", "entries": [
                {"title": "Lagerleiter", "where": "Musterlager GmbH, Musterstadt", "dates": "seit 2019", "lines": [
                    "Leitung des Lagers mit 25 Mitarbeitenden in zwei Schichten",
                    {"text": "Weniger Fehler in der Kommissionierung durch Kontrolle mit Scanner"}]},
                {"title": "Schichtführer Lager", "where": "Probe Spedition KG, Musterstadt", "dates": "2014 bis 2019",
                 "flag": "unclear", "lines": [
                     {"text": "Führung einer Schicht mit 10 Mitarbeitenden", "flag": ""},
                     NO_NUMBER]}]},
            {"name": "education", "heading": "Ausbildung", "entries": [
                {"title": "Ausbildung zur Fachkraft für Lagerlogistik", "where": "Berufskolleg Musterstadt", "dates": "2009 bis 2012"}]},
            {"name": "skills", "heading": "Kenntnisse", "entries": [
                {"lines": ["Lagerverwaltungssystem, Tabellenkalkulation", "Staplerschein & Ausbildereignung"]}]},
        ],
    }


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.mkdir(self.outer)
        subprocess.run(["git", "-C", self.outer, "init", "--quiet"], capture_output=True)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        setup_start.repo()
        settings.set("profile.person.country", "DE")
        settings.set("profile.document_language", "Deutsch")
        os.mkdir(os.path.join(self.my, "documents"))
        self.cv = os.path.join(self.my, "documents", "cv.pdf")
        with open(self.cv, "wb") as f:
            f.write(make_cv_file.pdf(example("documents", "cv.txt")))

    def run_command(self, *args, stdin=None):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(stdin))):
            code = setup_cv.main(list(args))
        self.out = out.getvalue()
        return code

    def ok(self, *args, **more):
        self.assertEqual(self.run_command(*args, **more), 0, self.out)

    def file(self, *parts):
        with open(os.path.join(self.my, *parts), encoding="utf-8") as f:
            return f.read()

    def written(self, read=None):
        """The step from the read to the written files, with each missing number skipped."""
        self.ok("read", stdin=read or the_read())
        self.ok("contact")
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        self.ok("write")

    def texts(self):
        """The text of each file of the personal folder that the tool can write, and of each record."""
        found = [subprocess.run(["git", "-C", self.my, "log", "-p", "--all"], capture_output=True, text=True).stdout]
        for base, folders, names in os.walk(self.my):
            folders[:] = [name for name in folders if name != ".git"]
            for name in names:
                if os.path.join(base, name) != self.cv and not name.endswith(".pdf"):
                    found.append(self.file(base, name))
        return "\n".join(found)


class Read(Case):
    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_the_text_of_a_pdf_is_printed(self):
        self.ok("text", self.cv)
        self.assertIn("Musterlager GmbH", self.out)

    def test_the_form_of_the_read_is_printed_with_exit_0(self):
        self.ok()  # the step tells the session to run the tool with no argument
        self.assertIn("The read is one JSON object", self.out)
        self.assertEqual(self.run_command("nothing"), 2)

    def test_the_help_holds_one_full_read_and_each_example_command_works_with_it(self):
        head = setup_cv.__doc__.split("One full read, with invented values:\n")[1]
        read, rest = head.split("\n\n", 1)
        shutil.copy(self.cv, os.path.join(self.my, "documents", "lebenslauf.pdf"))
        self.ok("read", stdin=json.loads(read))
        self.ok("contact")
        commands = [shlex.split(line.split("   (")[0])[1:] for line in rest.split("\n\n")[0].splitlines()[1:]]
        self.assertEqual([words[0] for words in commands], ["answer"] * 3 + ["add", "fact"] + ["line"] * 3)
        for words in commands:
            if words[0] != "fact":  # it needs an accepted CV: the tests of the command fact have one
                self.ok(*words)

    def test_a_file_with_no_text_asks_for_pasted_text(self):
        empty = os.path.join(self.my, "documents", "scan.txt")
        with open(empty, "w", encoding="utf-8") as f:
            f.write("12 34\n")
        self.assertEqual(self.run_command("text", empty), 1)
        self.assertIn("pasted text", self.out)

    def test_the_read_is_saved_and_the_report_holds_no_text_of_a_fact(self):
        self.ok("read", stdin=the_read())
        # The rule that decides a flag: unclear, or inferred. A line with no number is no flagged fact:
        # the example person has 4 such lines and 1 flagged fact.
        self.assertEqual(setup_cv.FLAGS, ("unclear", "inferred"))
        self.assertIn("saved: 3 sections, 10 facts, 1 flagged", self.out)  # with the line of the languages
        self.assertIn("1.2: unclear", self.out)
        self.assertNotIn("no number", self.out)
        for number in ("1.1.2", "1.2.1", "1.2.2"):
            self.assertNotIn(number, self.out)
        self.assertNotIn("Lagerleiter", self.out)
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain"], capture_output=True, text=True).stdout,
                         "?? documents/\n")  # the draft is recorded; the CV file is the file of the user

    def test_a_language_that_no_section_holds_gets_a_line_so_that_the_cv_prints_it(self):
        self.ok("read", stdin=the_read())
        self.assertIn("added: one line with the languages to section 3: no section of the read held them", self.out)
        self.assertNotIn("Muttersprache", self.out)
        with open(settings.path("cv-read"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["sections"][2]["entries"][-1]["lines"], [{"text": "Deutsch: Muttersprache. Englisch: gut."}])
        # one language is on a line already: only the other one is added. Both on a line: nothing is added
        read = the_read()
        read["sections"][2]["entries"][0]["lines"].append("Deutsch als Muttersprache")
        self.ok("read", stdin=read)
        with open(settings.path("cv-read"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["sections"][2]["entries"][-1]["lines"], [{"text": "Englisch: gut."}])
        read["sections"][2]["entries"][0]["lines"].append("Gutes Englisch")
        self.ok("read", stdin=read)
        self.assertNotIn("added", self.out)
        # an own section for them is taken first. A read that has no place for the line is refused
        first, rest = {"name": "languages", "heading": "Sprachkenntnisse", "entries": []}, the_read()["sections"]
        self.ok("read", stdin={**the_read(), "sections": [first, *rest]})
        with open(settings.path("cv-read"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["sections"][0]["entries"]), 1)
        self.assertEqual(self.run_command("read", stdin={**the_read(), "sections": rest[:2]}), 1)
        self.assertIn("and no section `skills` that prints them", self.out)

    def test_a_read_of_another_form_is_refused_and_nothing_is_saved(self):
        wrong = [{}, {"sections": [{"name": "Experience", "heading": "x", "entries": []}]},
                 {"sections": [], "person": {"age": "40"}},
                 {"sections": [], "sensitive": [{"kind": "shoe size", "text": "44"}]},
                 {"sections": [{"name": "skills", "heading": "x", "entries": [{"lines": ["a"], "flag": "unclear"}]}]},
                 {"sections": [{"name": "skills", "heading": "x", "entries": [{"title": "a", "flag": "wrong"}]}]},
                 {"sections": [], "origin": "../profile.json"}, {"sections": [], "origin": "not-there.pdf"}]
        for read in wrong:
            self.assertEqual(self.run_command("read", stdin=read), 1, read)
        self.assertFalse(os.path.exists(settings.path("cv-read")))

    def test_a_refused_read_names_the_wrong_part_and_no_value(self):
        def broken(change):
            read = the_read()
            change(read)
            return read
        secret = "Geheimer Wert 77"
        cases = (
            (lambda r: r.update(person=[secret]), "`person` is not one object"),
            (lambda r: r["person"].update(age=secret), "`person` holds a field that is not one of: name, street"),
            (lambda r: r["person"].update(phone=[secret]), "person.phone is not a text"),
            (lambda r: r["person"].update(linkedin=secret), "person.linkedin must be a web address"),
            (lambda r: r["person"].update(website="https://" + secret), "person.website must be a web address"),
            (lambda r: r["person"].update(extra=secret), "person.extra must be a list"),
            (lambda r: r["person"].update(extra=[[secret]]), "an entry in person.extra is not a text"),
            (lambda r: r.update(languages=[secret]), "`languages` is not one object"),
            (lambda r: r["languages"].update(Deutsch=[secret]), "the level of a language is not a text"),
            (lambda r: r.update(origin="../" + secret), "`origin` is not the name of a file"),
            (lambda r: r["sections"][1].update(name="Aus Bildung"), "the name of section 2 is not a file name"),
            (lambda r: r["sections"][2].update(heading=""), "the heading of section 3 is not a text"),
            (lambda r: r["sections"][0].update(entries=secret), "is not an object with a list `entries`"),
            (lambda r: r["sections"][0]["entries"][1].update(dates=[secret]), "dates of entry 1.2 is not a text"),
            (lambda r: r["sections"][0]["entries"][1].update(flag=secret), "the flag of entry 1.2 is not one of: unclear"),
            (lambda r: r["sections"][2]["entries"][0].update(flag="unclear"), "entry 3.1 has a flag and no title"),
            (lambda r: r["sections"][0]["entries"][0]["lines"].append({"text": ""}), "line 1.1.3 is not a text"),
            (lambda r: r["sections"][0]["entries"][0]["lines"].append([secret]), "line 1.1.3 is not a text and not an object"),
            (lambda r: r.update(sensitive=[{"kind": secret, "text": "x"}]), "the kind of entry 1 of `sensitive` is not one of: gender"),
            (lambda r: r.update(sensitive=[{"kind": "health"}]), "the text of entry 1 of `sensitive` is not a text"),
            # a field that the tool does not know, at each level: its value is not taken with no word
            (lambda r: r.update(hobbies=[secret]), "the read holds a field that is not one of: origin, person"),
            (lambda r: r["sections"][0].update(remark=secret), "section %d holds a field that is not one of: name, heading" % 1),
            (lambda r: r["sections"][0]["entries"][1].update(company=secret), "entry 1.2 holds a field that is not one of: title, where"),
            (lambda r: r["sections"][0]["entries"][0]["lines"].append({"text": "x", "source": secret}),
             "line 1.1.3 holds a field that is not one of: text, flag"),
            (lambda r: r.update(sensitive=[{"kind": "health", "text": "x", "where": secret}]),
             "entry 1 of `sensitive` holds a field that is not one of: kind, text"),
        )
        for change, words in cases:
            self.assertEqual(self.run_command("read", stdin=broken(change)), 1, words)
            self.assertIn("does not have the form that the head of this tool names: ", self.out)
            self.assertIn(words, self.out)
            self.assertNotIn(secret, self.out)
        self.assertFalse(os.path.exists(settings.path("cv-read")))


class Parts(Case):
    def test_after_a_restart_the_tool_names_each_saved_part_and_the_part_to_go_on_with(self):
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[0], "part 3, the read of the CV: not saved")
        self.assertEqual(self.out.splitlines()[-1], "go on with part 3")
        self.ok("read", stdin=the_read())
        self.ok("parts")
        self.assertIn("part 8, the flagged facts: with no answer: 1", self.out)
        self.assertEqual(self.out.splitlines()[-1], "go on with part 5")
        self.ok("contact")
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[-1], "go on with part 6")
        settings.set("profile.form_answers.work_permit", "nein, kein Visum")
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        self.ok("parts")
        self.assertIn("part 6, the work permit: answered", self.out)
        self.assertIn("part 8, the flagged facts: answered", self.out)
        self.assertIn("part 11, the documents: each file has a label", self.out)  # the CV file that was read needs none
        self.assertEqual(self.out.splitlines()[-1], "go on with part 9")
        for value in ("nein, kein Visum", the_read()["person"]["name"], "cv.pdf"):
            self.assertNotIn(value, self.out)  # counts and names of parts only

    def test_a_stop_before_the_screen_of_the_sensitive_data_comes_back_to_it(self):
        read = the_read()
        read["sensitive"] = [{"kind": "date of birth", "text": BIRTH}]
        self.ok("read", stdin=read)
        self.ok("parts")
        self.assertIn("part 4, the sensitive data of the old CV: kinds that are listed and not saved: 1. Show the screen", self.out)
        self.assertEqual(self.out.splitlines()[-1], "go on with part 4")
        self.assertNotIn(BIRTH, self.out)
        self.ok("contact")
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[-1], "go on with part 6")


class Answers(Case):
    def test_the_user_says_keep_all_as_they_are_one_time_and_a_line_with_no_number_stays_as_it_is(self):
        read = the_read()
        read["sections"][0]["entries"][0]["lines"][1]["flag"] = "inferred"
        self.ok("read", stdin=read)
        self.ok("contact")
        self.assertEqual(self.run_command("write"), 1)  # a flagged fact has no answer yet
        self.assertIn("2 flagged facts", self.out)
        self.ok("skip")  # one answer for each flagged fact: "keep all as they are"
        self.assertIn("kept: 2 flagged facts", self.out)
        self.ok("flagged")
        self.assertIn("no flagged fact is open", self.out)
        self.ok("write")
        read["sections"][0]["entries"][0]["lines"][1]["flag"] = "no number"  # no flag of this tool
        self.assertEqual(self.run_command("read", stdin=read), 1)
        self.assertIn("  \\item \\textbf{Wareneingang}, Kommissionierung und Verladung\n", self.file("sections", "experience.tex"))
        self.assertIn("| " + NO_NUMBER + " | CV file, `documents/cv.pdf` |", self.file("facts.md"))

    def test_an_answer_gives_a_new_text_and_the_origin_is_the_person(self):
        self.ok("read", stdin=the_read())
        self.ok("contact")
        self.ok("answer", "1.2.2", "Wareneingang für 40 Lkw am Tag")
        self.ok("answer", "1.2", "dates", "2015 bis 2019")
        self.ok("answer", "1.1.2", "--drop")
        self.ok("flagged")
        self.assertEqual(self.out, "no flagged fact is open\n")
        self.ok("add", "1.1", "Budget von 100 % eingehalten")
        self.assertIn("line 1.1.3", self.out)  # a removed fact keeps its number
        self.ok("write")
        experience, facts = self.file("sections", "experience.tex"), self.file("facts.md")
        self.assertIn("{Probe Spedition KG, Musterstadt}{2015 bis 2019}", experience)
        self.assertIn("  \\item \\textbf{Budget} von 100 \\% eingehalten\n", experience)
        self.assertNotIn("Scanner", experience + facts)
        self.assertIn("| Wareneingang für 40 Lkw am Tag | said by the person in setup |", facts)
        self.assertIn("| Schichtführer Lager, Probe Spedition KG, Musterstadt, 2015 bis 2019 | said by the person in setup |", facts)

    def test_the_flagged_facts_come_with_the_count_of_years_that_the_dates_of_the_jobs_give(self):
        read = the_read()
        read["sections"][0]["entries"][0]["lines"].append({"text": "Zwölf Jahre Erfahrung im Lager", "flag": "unclear"})
        self.ok("read", stdin=read)
        years = datetime.date.today().year - 2014  # the oldest job started in 2014, and the newest one has no end
        self.ok("flagged")
        self.assertEqual(self.out.splitlines()[-1], f"for a question about a count of years: the jobs of the CV run from 2014 to "
                         f"today, that is about {years} years. The years of a training are not in this count")
        self.ok("skip")
        self.ok("flagged")
        self.assertEqual(self.out, "no flagged fact is open\n")  # no question: no count
        jobs = lambda *dates: {"sections": [{"name": "experience", "entries": [{"dates": text} for text in dates]},  # noqa: E731
                                            {"name": "education", "entries": [{"dates": "1999 bis 2002"}]}]}
        today = datetime.date(2030, 3, 1)
        for dates, found in ((("seit 2019", "2014 bis 2019"), (2014, "today", 16)), (("03/2019 – heute",), (2019, "today", 11)),
                             (("2019 to present",), (2019, "today", 11)), (("2021 -", "2012 - 2014"), (2012, "today", 18)),
                             (("2016 bis 2020", "2012 bis 2014"), (2012, 2020, 8)), (("Mai 2019", "2017"), (2017, 2019, 2)),
                             (("2012–14", "2014-19"), (2012, 2019, 7)), (("2010/12",), (2010, 2012, 2)),  # an end of two digits
                             (("2010-05 – 2012-08",), (2010, 2012, 2)), (("2015 Vollzeit", "2012"), (2012, 2015, 3)),
                             (("",), None)):
            self.assertEqual(setup_cv.job_years(jobs(*dates), today), found, dates)
        gone = jobs("seit 2019", "1990 bis 1995")
        gone["sections"][0]["entries"][1]["dropped"] = True  # a job that the user removed is not counted
        self.assertEqual(setup_cv.job_years(gone, today), (2019, "today", 11))

    def test_a_wrong_number_or_a_wrong_answer_changes_nothing(self):
        self.ok("read", stdin=the_read())
        before = self.file("cv-read.json")
        for args in (("answer", "9.9", "--keep"), ("answer", "1.0.1", "--keep"), ("answer", "1.1", "a text"),
                     ("answer", "1.1.1", "dates", "x"), ("answer", "1.1", "lines", "x"), ("add", "1.1.1", "x"), ("add", "1.1", " ")):
            self.assertEqual(self.run_command(*args), 1, args)
        self.assertEqual(self.file("cv-read.json"), before)
        self.ok("answer", "1.2", "--drop")
        self.assertEqual(self.run_command("add", "1.2", "a line"), 1)  # a removed job takes no new line
        with open(settings.path("cv-read"), "w", encoding="utf-8") as f:
            f.write('{"sections": [{}]}')
        self.assertEqual(self.run_command("flagged"), 1)
        self.assertIn("does not have its form", self.out)


class Sensitive(Case):
    def read(self):
        read = the_read()
        read["sensitive"] = [{"kind": "date of birth", "text": BIRTH}, {"kind": "marital status", "text": STATUS}]
        read["sections"][0]["entries"][0]["lines"].append(f"Geboren am {BIRTH} in Musterstadt, {STATUS}")
        return read

    def test_sensitive_data_of_the_cv_is_in_no_file_without_a_yes(self):
        self.ok("read", stdin=self.read())
        for line in ("sensitive, listed and not saved: date of birth", "sensitive, listed and not saved: marital status",
                     "left out: lines of entry 1.1: 1, kind date of birth"):
            self.assertIn(line, self.out)
        self.assertNotIn(BIRTH, self.out)
        self.ok("contact")
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        self.ok("write")
        texts = self.texts()
        self.assertIn("Musterlager GmbH", texts)
        for value in (BIRTH, STATUS):
            self.assertNotIn(value, texts)

    def test_a_field_with_a_sensitive_value_stops_the_read(self):
        read = self.read()
        read["person"]["city"] = f"Musterstadt, geb. {BIRTH}"
        self.assertEqual(self.run_command("read", stdin=read), 1)
        self.assertIn("person.city holds data of the kind date of birth", self.out)
        self.assertFalse(os.path.exists(settings.path("cv-read")))

    def test_the_name_of_a_language_is_not_compared(self):
        read = the_read()
        read["sensitive"] = [{"kind": "nationality", "text": "deutsch"}]
        self.ok("read", stdin=read)
        self.assertNotIn("left out", self.out)

    def test_after_a_yes_the_user_adds_the_line(self):
        self.written(self.read())
        self.ok("read", stdin=self.read())
        self.ok("add", "1.1", f"Geboren am {BIRTH}")
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        self.ok("write")
        self.assertIn(f"| Geboren am {BIRTH} | said by the person in setup |", self.file("facts.md"))


class Files(Case):
    def test_the_contact_data_goes_to_the_profile_and_identity_is_made_from_it(self):
        read = the_read()
        read["tagline"] = "Lager & Versand"
        self.ok("read", stdin=read)
        self.ok("contact")
        self.assertEqual(settings.get("profile.languages"), read["languages"])
        self.assertEqual(self.file("identity.tex"),
                         example("identity.tex").replace("Mustermann}\n", "Mustermann}\n\\newcommand{\\persontagline}{Lager \\& Versand}\n", 1))
        settings.set("profile.person.phone", "+49 30 23125 000")
        self.ok("identity")
        self.assertIn("{+49 30 23125 000}", self.file("identity.tex"))

    def test_the_addresses_and_the_other_lines_of_the_cv_go_to_the_profile_and_to_identity(self):
        read = the_read()
        read["person"].update(linkedin="https://www.linkedin.com/in/max-mustermann-example/",
                              github="github.com/max_mustermann-example",
                              website="www.mustermann.example/lager?a=1&b=2#top",
                              extra=["Portfolio: mustermann.example/lager_100%", "+49 30 23125 000"])
        self.ok("read", stdin=read)
        self.ok("contact")
        for name in ("linkedin", "github", "website", "extra"):
            self.assertEqual(settings.get(f"profile.person.{name}"), read["person"][name])
        identity = self.file("identity.tex")
        lines = ["\\newcommand{\\personemail}{max.mustermann@mustermann.example}",
                 # the header shows a short text, and the link keeps the address as the person wrote it
                 "\\newcommand{\\personlinkedin}{linkedin.com/in/max-mustermann-example}",
                 "\\newcommand{\\personlinkedinurl}{https://www.linkedin.com/in/max-mustermann-example/}",
                 "\\newcommand{\\persongithub}{github.com/max\\_mustermann-example}",
                 "\\newcommand{\\persongithuburl}{https://github.com/max\\_mustermann-example}",
                 "\\newcommand{\\personwebsite}{mustermann.example/lager?a=1\\&b=2\\#top}",
                 "\\newcommand{\\personwebsiteurl}{https://www.mustermann.example/lager?a=1\\&b=2\\#top}",
                 "\\newcommand{\\personextra}{Portfolio: mustermann.example/lager\\_100\\%\\\\+49 30 23125 000}",
                 "\\newcommand{\\personcountry}{Deutschland}"]  # the name of the pack, in the language of its documents
        self.assertTrue(identity.endswith("\n".join(lines) + "\n"), identity)
        # after setup: the user changes one line and removes two, and one command makes the file again
        settings.set("profile.person.website", "mustermann.example")
        settings.clear("profile.person.github")
        settings.clear("profile.person.extra")
        self.assertIn("identity.tex is not made from the profile: run `identity`", setup_cv.check())
        self.ok("identity")
        identity = self.file("identity.tex")
        self.assertIn("\\newcommand{\\personwebsiteurl}{https://mustermann.example}\n", identity)
        for name in ("github", "extra"):
            self.assertNotIn("\\person" + name, identity)
        self.assertNotIn("identity.tex is not made from the profile: run `identity`", setup_cv.check())

    def test_one_command_sets_or_removes_one_line_of_the_contact_data_and_identity_follows(self):
        self.ok("read", stdin=the_read())
        # the read names no country, and the header prints one: the contact screen shows it
        self.assertIn("the header prints the country as the pack names it: Deutschland\n", self.out)
        self.ok("contact")
        self.assertIn("\\newcommand{\\personcountry}{Deutschland}\n", self.file("identity.tex"))  # the name of the shipped pack
        settings.set("profile.regions", PACK)  # a pack with no name for the header: the first name for job boards
        settings.set(f"region.{PACK}.countries", "DE")
        settings.set(f"region.{PACK}.country_names", ["Germany"])
        self.assertIn("{Germany}", setup_cv.identity_text())
        self.ok("line", "linkedin", "linkedin.com/in/max-mustermann-example/neu")
        self.ok("line", "country_name", "Bundesrepublik Deutschland")
        identity = self.file("identity.tex")
        self.assertIn("\\newcommand{\\personlinkedinurl}{https://linkedin.com/in/max-mustermann-example/neu}\n", identity)
        self.assertIn("\\newcommand{\\personcountry}{Bundesrepublik Deutschland}\n", identity)
        self.ok("read", stdin={**the_read(), "person": {**the_read()["person"], "country_name": "Deutschland"}})
        self.assertNotIn("the header prints the country", self.out)  # the CV names the country: it is a line of the read
        self.assertEqual(setup_cv.check().count("identity.tex is not made from the profile: run `identity`"), 0)
        self.ok("line", "linkedin")
        self.assertNotIn("linkedin", self.file("identity.tex"))
        self.assertNotIn("linkedin", json.loads(self.file("profile.json"))["person"])
        for wrong in (("country", "FR"), ("name",), ("website", "no address")):
            self.assertEqual(self.run_command("line", *wrong), 1, wrong)
        self.assertEqual(settings.get("profile.person.country"), "DE")
        self.assertIn("{Max Mustermann}", self.file("identity.tex"))
        # a file that the user edited is not written, and then the profile does not change: the two never differ
        with open(os.path.join(settings.path("my"), "identity.tex"), "a", encoding="utf-8") as f:
            f.write("% a line of the user\n")
        self.assertEqual(self.run_command("line", "github", "github.com/max-mustermann-example"), 1)
        self.assertIn("edited since the last record", self.out)
        self.assertNotIn("github", json.loads(self.file("profile.json"))["person"])

    def test_the_read_asks_one_question_when_the_country_of_the_address_is_not_sure(self):
        read, asked = the_read(), "ask the user with the contact data: "
        settings.set("profile.person.country", "AT")  # the user looks for work in Austria: no shipped pack names the country
        self.ok("read", stdin=read)
        self.assertEqual(self.out.count(asked), 1)
        self.assertIn(asked + '"In which country is your address? The header of your CV and of your letters prints it after the city. '
                      '(its name / leave it out)"', self.out)
        self.ok("contact")
        self.assertNotIn("personcountry", self.file("identity.tex"))
        self.ok("line", "country_name", "Deutschland")
        self.assertIn("\\newcommand{\\personcountry}{Deutschland}\n", self.file("identity.tex"))
        read["person"]["country_name"] = "Deutschland"  # the CV names another country than the one of the search
        self.ok("read", stdin=read)
        self.assertEqual(self.out.count(asked), 1)
        self.assertIn(asked + '"Your address is in Deutschland, and you look for work in Austria. Does the header print Deutschland? '
                      '(yes / another country / leave it out)"', self.out)
        for country, name in (("AT", "Österreich"), ("DE", "Deutschland"), ("DE", "Musterland")):  # the same country, or no known name
            settings.set("profile.person.country", country)
            read["person"]["country_name"] = name
            self.ok("read", stdin=read)
            self.assertNotIn(asked, self.out, name)
        del read["person"]["country_name"], read["person"]["city"]  # no city: the header has no line for a country
        settings.set("profile.person.country", "AT")
        self.ok("read", stdin=read)
        self.assertNotIn(asked, self.out)

    def test_a_country_that_the_user_did_not_give_goes_into_no_header_also_when_a_pack_of_the_country_comes_later(self):
        settings.set("profile.person.country", "AT")
        self.ok("read", stdin=the_read())
        self.ok("contact")  # the user gave no country
        new = "at"  # the region step makes a pack of the country of the search
        settings.set("profile.regions", new)
        settings.set(f"region.{new}.countries", "AT")
        settings.set(f"region.{new}.header_country", "Österreich")
        self.ok("identity")
        self.assertNotIn("personcountry", self.file("identity.tex"))
        self.assertIsNone(setup_cv.country_name())
        self.ok("line", "country_name", "Österreich")  # the user names it later
        self.assertIn("\\newcommand{\\personcountry}{Österreich}\n", self.file("identity.tex"))
        self.assertEqual(setup_cv.country_name(), "Österreich")
        self.ok("line", "country_name")  # the answer "leave it out": the name of the pack does not take its place
        self.assertNotIn("personcountry", self.file("identity.tex"))
        self.ok("read", stdin=the_read())  # a second read does not name the country of the pack as the one of the user
        self.assertIn("In which country is your address?", self.out)
        with open(COMMAND_FILE, encoding="utf-8") as f:
            step = f.read().split("\n## /setup cv\n")[1].split("\n## /setup region\n")[0]
        self.assertIn("For \"leave it out\" and for \"I do not know\", run `python3 scripts/setup_cv.py line country_name` after `contact`", step)

    def test_a_person_with_no_address_and_no_other_line_has_no_such_command_in_identity(self):
        read = the_read()
        del read["person"]["linkedin"]
        read["person"].update(github="", extra=[])  # an empty value of the read is no value
        self.ok("read", stdin=read)
        self.ok("contact")
        for name in ("linkedin", "github", "website", "extra"):
            self.assertNotIn("\\person" + name, self.file("identity.tex"))
            self.assertNotIn(name, json.loads(self.file("profile.json"))["person"])

    def test_a_sensitive_value_in_another_line_of_the_header_stops_the_read(self):
        read = the_read()
        read["person"]["extra"] = ["Portfolio", f"geboren am {BIRTH}"]
        read["sensitive"] = [{"kind": "date of birth", "text": BIRTH}]
        self.assertEqual(self.run_command("read", stdin=read), 1)
        self.assertIn("person.extra holds data of the kind date of birth", self.out)
        self.assertNotIn(BIRTH, self.out)
        self.assertFalse(os.path.exists(settings.path("cv-read")))

    def test_a_read_with_no_name_or_no_email_cannot_be_approved(self):
        read = the_read()
        del read["person"]["email"]
        self.ok("read", stdin=read)
        self.assertEqual(self.run_command("contact"), 1)
        self.assertIn("no email", self.out)
        self.assertNotIn("person", json.loads(self.file("profile.json")).get("person", {}))

    def test_the_example_person_has_the_files_that_the_tool_makes(self):
        with mock.patch.dict(os.environ, {settings.VARIABLE: PERSON}):
            self.assertEqual(setup_cv.identity_text(), example("identity.tex"))
            order = settings.get(f"region.{PACK}.section_order")
        self.assertEqual(setup_cv.cv_text(["experience", "education", "skills"], order), example("cv.tex"))
        self.assertEqual(json.loads(example("documents", "list.json"))["format"], settings.FORMAT)

    def test_a_section_that_the_region_does_not_name_is_still_on_the_cv(self):
        read = the_read()
        read["sections"] += [{"name": "languages", "heading": "Sprachen", "entries": [{"lines": ["Deutsch"]}]},
                             {"name": "summary", "heading": "Profil", "plain": True, "entries": [{"lines": ["Lagerleiter.", "Seit 2012."]}]}]
        self.written(read)
        self.assertIn("\\cvheader\n\n\\cvsections\n\\csname cvclosing\\endcsname\n\\end{document}", self.file("cv.tex"))  # the pack for Germany names both
        # with an order that names neither, the summary and the differentiators stand before the other sections
        self.assertIn("\\input{sections/summary}\n\\input{sections/differentiators}\n\\cvsections\n\\input{sections/languages}\n",
                      setup_cv.cv_text(["languages", "differentiators", "experience", "summary"], ["experience"]))
        # with an order that names the summary and not the differentiators, they stand after the summary
        self.assertIn("\\cvheader\n\n\\InputIfFileExists{sections/summary}{}{}\n\\input{sections/differentiators}\n"
                      "\\InputIfFileExists{sections/experience}{}{}\n\\input{sections/languages}\n\\csname cvclosing\\endcsname\n\\end{document}",
                      setup_cv.cv_text(["languages", "differentiators", "experience", "summary"], ["summary", "experience"]))
        self.assertEqual(self.file("sections", "summary.tex"), "\\section*{Profil}\n\nLagerleiter.\nSeit 2012.\n")
        self.assertEqual(self.file("sections", "skills.tex"),
                         "\\section*{Kenntnisse}\n\n\\begin{itemize}\n  \\item Lagerverwaltungssystem, Tabellenkalkulation\n"
                         "  \\item Staplerschein \\& Ausbildereignung\n\\end{itemize}\n")

    def test_a_job_has_the_role_heading_a_bold_start_of_each_line_and_the_tag_of_a_line(self):
        read = the_read()
        job = read["sections"][0]["entries"][0]
        job["lines"] = [{"text": "**Leitung** des Lagers mit **25 Mitarbeitenden** in zwei Schichten", "tag": "always include"},
                        {"text": "Weniger Fehler, durch Kontrolle mit Scanner", "tag": "tactical", "flag": ""}]
        del read["sections"][0]["entries"][1]["where"]
        self.written(read)
        self.assertEqual(self.file("sections", "experience.tex"), """\\section*{Berufserfahrung}

\\cvrole{Lagerleiter}{Musterlager GmbH, Musterstadt}{seit 2019}
\\begin{itemize}
  % ALWAYS INCLUDE
  \\item \\textbf{Leitung} des Lagers mit \\textbf{25 Mitarbeitenden} in zwei Schichten
  % TACTICAL
  \\item \\textbf{Weniger} Fehler, durch Kontrolle mit Scanner
\\end{itemize}

\\vspace{0.3em}

\\cvrole{Schichtführer Lager}{2014 bis 2019}{}
\\begin{itemize}
  \\item \\textbf{Führung} einer Schicht mit 10 Mitarbeitenden
  \\item \\textbf{Wareneingang}, Kommissionierung und Verladung
\\end{itemize}

\\vspace{0.3em}
""")
        # a training with no line is one line of a list, and the facts hold no mark of a bold part
        self.assertEqual(self.file("sections", "education.tex"), "\\section*{Ausbildung}\n\n\\begin{itemize}\n"
                         "  \\item \\textbf{Ausbildung zur Fachkraft für Lagerlogistik} | Berufskolleg Musterstadt | 2009 bis 2012\n"
                         "\\end{itemize}\n")
        self.assertIn("| Leitung des Lagers mit 25 Mitarbeitenden in zwei Schichten |", self.file("facts.md"))
        self.assertNotIn("**", self.file("facts.md"))
        job["lines"][0]["tag"] = "main"
        self.assertEqual(self.run_command("read", stdin=read), 1)
        self.assertIn("the tag of line 1.1.1 is not one of: always include, strategic, tactical, people, technical, domain", self.out)

    def test_the_sections_of_an_older_setup_get_the_new_form_of_a_job(self):
        old = ("\\section*{Berufserfahrung}\n\n\\textbf{Lagerleiter}, Musterlager GmbH, Musterstadt \\hfill seit 2019\n"
               "\\begin{itemize}\n  \\item Leitung des Lagers\n  \\item \\textbf{Weniger} Fehler\n\\end{itemize}\n\n"
               "\\textbf{Fachkraft} \\hfill 2012 bis 2014\n\\begin{itemize}\n  \\item Versand\n\\end{itemize}\n")
        new = ("\\section*{Berufserfahrung}\n\n\\cvrole{Lagerleiter}{Musterlager GmbH, Musterstadt}{seit 2019}\n"
               "\\begin{itemize}\n  \\item \\textbf{Leitung} des Lagers\n  \\item \\textbf{Weniger} Fehler\n\\end{itemize}\n\n"
               "\\vspace{0.3em}\n\n"
               "\\cvrole{Fachkraft}{2012 bis 2014}{}\n\\begin{itemize}\n  \\item \\textbf{Versand}\n\\end{itemize}\n\n\\vspace{0.3em}\n")
        self.assertEqual(setup_cv.restyled(old), new)
        self.assertEqual(setup_cv.restyled(new), new)  # a second run changes nothing
        self.written()
        with open(os.path.join(self.my, "sections", "experience.tex"), "w", encoding="utf-8") as f:
            f.write(old)
        self.assertEqual(self.run_command("restyle"), 1)  # the file differs from the last record
        self.ok("restyle", "--over")
        self.assertEqual(self.file("sections", "experience.tex"), new)

    def test_a_file_that_the_user_edited_is_not_overwritten(self):
        self.written()
        place = os.path.join(self.my, "sections", "skills.tex")
        with open(place, "a", encoding="utf-8") as f:
            f.write("% my own line\n")
        self.ok("read", stdin=the_read())
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        self.assertEqual(self.run_command("write"), 1)
        self.assertIn("edited since the last record, not written: sections/skills.tex", self.out)
        self.assertIn("% my own line", self.file("sections", "skills.tex"))
        self.ok("write", "--over")
        self.assertNotIn("% my own line", self.file("sections", "skills.tex"))

    def test_a_fact_that_another_work_added_stays_in_the_facts_file(self):
        self.written()
        with open(os.path.join(self.my, "facts.md"), "a", encoding="utf-8") as f:
            f.write("| Reference: a former manager | said by the person |\n")
        with contextlib.redirect_stdout(io.StringIO()):
            setup_state.main(["record", "a fact", "facts.md"])
        self.ok("read", stdin=the_read())
        self.ok("answer", "1.2", "--drop")
        self.ok("skip")
        self.ok("write")
        facts = self.file("facts.md")
        self.assertIn("| Reference: a former manager | said by the person |", facts)
        self.assertNotIn("Schichtführer", facts)
        self.assertEqual(facts.count("| Lagerleiter, Musterlager GmbH, Musterstadt, seit 2019 |"), 1)

    def test_a_later_read_removes_the_section_and_the_answer_that_it_does_not_hold(self):
        read = the_read()
        self.ok("read", stdin=read)
        self.ok("contact")
        self.ok("answer", "1.2", "dates", "2015 bis 2019")
        self.ok("skip")
        self.ok("write")
        self.assertIn("2015 bis 2019 | said by the person in setup |", self.file("facts.md"))
        read["sections"], read["languages"] = read["sections"][:2], {}
        self.ok("read", stdin=read)
        self.ok("answer", "1.2", "--keep")
        self.ok("skip")
        with open(os.path.join(self.my, "sections", "skills.tex"), "a", encoding="utf-8") as f:
            f.write("% my own line\n")
        self.assertEqual(self.run_command("write"), 1)  # the user edited the section that the read no longer holds
        self.assertIn("sections/skills.tex", self.out)
        self.ok("write", "--over")
        self.assertEqual(sorted(os.listdir(os.path.join(self.my, "sections"))), ["education.tex", "experience.tex"])
        self.assertNotIn("2015", self.file("facts.md"))
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain", "--", "sections"],
                                        capture_output=True, text=True).stdout, "")

    def test_with_no_pack_the_region_is_the_shipped_pack_of_the_country_or_the_defaults(self):
        region, origin = setup_cv._region()
        self.assertEqual((region["latex_language"], region["page_limits"]), ("ngerman", {"cover-letter": "1"}))
        self.assertIn("the shipped pack de", origin)
        settings.set("profile.person.country", "PT")
        region, origin = setup_cv._region()
        self.assertEqual(region, {"latex_language": "ngerman", "page_limits": {"cv": setup_cv.NO_LIMIT}})
        settings.set("profile.regions", "de")
        self.assertEqual(setup_cv._region()[0], "de")

    def test_the_list_of_the_documents_says_what_each_file_is(self):
        self.ok("documents")
        self.assertEqual(self.out, "cv.pdf: no label yet\n")  # no CV was read: the file is a file as each other
        self.ok("read", stdin=the_read())
        with open(os.path.join(self.my, "documents", "zeugnis.pdf"), "w", encoding="utf-8") as f:
            f.write("an invented certificate")
        self.ok("documents")  # the CV file that setup read needs no label: only the other file is named
        self.assertEqual(self.out, "zeugnis.pdf: no label yet\n")
        os.remove(os.path.join(self.my, "documents", "zeugnis.pdf"))
        self.ok("documents")
        self.assertEqual(self.out, "the documents folder holds no file that needs a label: ask no question\n")
        os.remove(os.path.join(self.my, "cv-read.json"))  # after the accept the facts file names the CV file
        with open(os.path.join(self.my, "facts.md"), "w", encoding="utf-8") as f:
            f.write("| Fact | Origin |\n|---|---|\n| Lagerleiter | CV file, `documents/cv.pdf` |\n")
        self.assertEqual(setup_cv.documents(), [])
        os.remove(os.path.join(self.my, "facts.md"))
        self.ok("document", "cv.pdf", "other", "Lebenslauf")
        # a file that the user gives later gets its entry when it is there; a wrong kind and an empty label give none
        for name, kind, label in (("not-there.pdf", "reference", "Zeugnis"), ("../profile.json", "reference", "Zeugnis"),
                                  ("cv.pdf", "letter", "Lebenslauf"), ("cv.pdf", "other", " ")):
            self.assertEqual(self.run_command("document", name, kind, label), 1)
        self.ok("documents")
        self.assertEqual(self.out, "cv.pdf: in the list\n")
        # the list has the form of scripts/documents.py, and a new entry has no approval
        self.assertEqual(documents.load(), [{"file": "cv.pdf", "kind": "other", "label": "Lebenslauf"}])
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain", "--", "documents/list.json"],
                                        capture_output=True, text=True).stdout, "")


@unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
class Compile(Case):
    def test_for_an_invented_cv_as_pdf_the_profile_passes_its_check_and_the_cv_compiles(self):
        self.ok("text", self.cv)
        self.assertIn(the_read()["person"]["name"], self.out)
        self.assertEqual(self.run_command("check"), 1)
        self.written()
        self.assertEqual(self.file("identity.tex"), example("identity.tex"))
        self.assertEqual(self.run_command("accept"), 1)  # no compiled CV yet
        self.ok("compile")
        self.assertIn("passed: cv.pdf in the personal folder, pages: 1", self.out)
        self.assertIn("the shipped pack de", self.out)
        # compared with the CV file: this read left out seven of its lines, and the street is not printed
        self.assertIn("lines of the old CV that the compiled CV does not hold: 8. `missing` prints them", self.out)
        self.ok("missing")
        self.assertEqual(len(self.out.splitlines()), 8)
        self.assertIn("Musterstraße 12, 12345 Musterstadt\n", self.out)
        self.assertIn("- Einarbeitung neuer Mitarbeitender\n", self.out)
        self.assertNotIn("Leitung des Lagers", self.out)
        self.assertNotIn("Deutsch", self.out)  # the line of the languages that the tool added
        shown = subprocess.run(["pdftotext", os.path.join(self.my, "cv.pdf"), "-"], capture_output=True, text=True).stdout
        for text in ("MAX MUSTERMANN", "BERUFSERFAHRUNG", "Schichtführer Lager", "2009 bis 2012", "Staplerschein & Ausbildereignung"):
            self.assertIn(text, shown)
        self.assertEqual(self.run_command("check"), 1)
        self.assertIn("did not accept", self.out)
        self.ok("answer", "1.1.1", "Leitung des Lagers mit 30 Mitarbeitenden")
        self.assertEqual(self.run_command("accept"), 1)  # the PDF does not show the last answer
        self.assertIn("run `write` and `compile` again", self.out)
        self.ok("write")
        os.utime(os.path.join(self.my, "cv.pdf"), (1, 1))
        self.assertEqual(self.run_command("accept"), 1)
        self.assertIn("run `compile` again", self.out)
        self.ok("compile")
        self.ok("accept")
        settings.set("profile.form_answers.work_permit", "nein")
        states = {step: (state, missing) for step, state, _, missing in setup_state.steps()}
        self.assertEqual(states["cv"], ("started", ["setup-state.cv_checked"]))  # the documents and the check come after the accept
        self.ok("parts")
        self.assertIn("part 10, the accept of the CV: given", self.out)
        self.assertEqual(self.out.splitlines()[-1], "go on with part 12")  # the CV file that was read needs no label
        with open(os.path.join(self.my, "documents", "zeugnis.pdf"), "w", encoding="utf-8") as f:
            f.write("an invented certificate")
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[-1], "go on with part 11")
        self.ok("document", "zeugnis.pdf", "certificate", "Zeugnis")
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[-1], "go on with part 12")
        self.ok("check")
        self.ok("parts")
        self.assertEqual(self.out.splitlines()[-1], "each part is saved: the step is done")
        self.assertEqual([line for line in settings.check() if "person" in line or line.startswith("invalid")], [])
        self.assertFalse(os.path.exists(settings.path("cv-read")))
        states = {step: (state, missing) for step, state, _, missing in setup_state.steps()}
        self.assertEqual(states["cv"], ("done", []))
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain", "--", "cv-read.json", "cv.tex", "sections"],
                                        capture_output=True, text=True).stdout, "")

    def test_a_master_cv_of_four_pages_compiles_with_a_pack_whose_limit_is_two_and_a_failed_compile_keeps_the_pdf(self):
        self.four_pages(PACK, "DE")

    def test_a_master_cv_of_four_pages_compiles_for_a_country_with_no_shipped_pack_and_a_limit_of_two(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "regions", "pt")))  # the pack is the work of the region step
        settings.set("profile.person.country", "PT")
        self.four_pages("pt", "PT")

    def four_pages(self, PACK, country):
        read = the_read()
        read["sections"], read["languages"] = read["sections"][1:2], {}
        self.written_short(read)
        self.ok("compile")
        settings.set("profile.regions", PACK)  # after the region step: the pack of the user has a limit of 2 pages
        settings.set(f"region.{PACK}.countries", country)
        settings.set(f"region.{PACK}.page_limits.cv", "2")
        read["sections"][0]["entries"][0]["lines"] = [f"Zeile {number} der Ausbildung" for number in range(1, 130)]
        self.written_short(read)
        self.ok("compile")
        self.assertIn("pages: 4", self.out)
        # the compile tool itself sets no pack limit for the master CV
        self.assertEqual(latex_build.build(os.path.join(self.my, "cv.tex"))[1], 4)
        pdf = os.path.join(self.my, "cv.pdf")
        with open(pdf, "rb") as f:
            good = f.read()
        with open(os.path.join(self.my, "sections", "education.tex"), "a", encoding="utf-8") as f:
            f.write("\\nosuchcommand\n")
        self.assertEqual(self.run_command("compile"), 1)
        self.assertIn("LaTeX stopped", self.out)
        self.assertIn("The last CV that passed stays in its place: cv.pdf", self.out)
        with open(pdf, "rb") as f:
            self.assertEqual(f.read(), good)
        self.assertEqual([name for name in os.listdir(self.my) if name.endswith(".last")], [])

    def written_short(self, read):
        self.ok("read", stdin=read)
        self.ok("contact")
        self.ok("write")


class Fact(unittest.TestCase):
    """After the CV step: the personal folder is a copy of the example person, and its files are recorded."""
    NEW = "Einführung von 3 Staplern mit Kamera"  # an invented fact that the user says

    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my = os.path.join(self.top, "outer", "my")
        shutil.copytree(PERSON, self.my)
        subprocess.run(["git", "-C", os.path.dirname(self.my), "init", "--quiet"], capture_output=True)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        setup_start.repo()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup_state.main(["record", "the example person", "sections", "facts.md", "cv.tex"]), 0)

    run_command, ok, file = Case.run_command, Case.ok, Case.file

    @unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
    def test_one_command_adds_a_fact_to_a_job_of_the_example_person_and_the_cv_compiles(self):
        self.assertEqual(dict((step, state) for step, state, _, _ in setup_state.steps())["targets"], "done")
        self.ok("fact", "experience.2", self.NEW)
        self.assertNotIn(self.NEW, self.out)  # the output holds no text of a fact
        self.assertIn("written: sections/experience.tex, facts.md", self.out)
        self.assertIn("passed: cv.pdf in the personal folder, pages: 1", self.out)
        self.assertIn("repeat needed: targets, forms. Say this line to the user", self.out)
        second = self.file("sections", "experience.tex").split("\\cvrole")[2]
        self.assertIn("  \\item \\textbf{Einführung} von 3 Staplern mit Kamera\n\\end{itemize}", second)
        self.assertEqual(self.file("facts.md").splitlines()[-1],
                         f"| {self.NEW} | said by the user, {datetime.date.today().isoformat()} |")
        shown = subprocess.run(["pdftotext", os.path.join(self.my, "cv.pdf"), "-"], capture_output=True, text=True).stdout
        self.assertIn(self.NEW, " ".join(shown.split()))
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain", "--", "sections", "facts.md"],
                                        capture_output=True, text=True).stdout, "")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            setup_state.main(["status"])
        self.assertIn("targets: repeat needed\n", out.getvalue())
        self.assertIn("repeat needed: targets, forms. Say this line to the user: these steps use an answer that changed. "
                      "To repeat one: /setup and its name\n", out.getvalue())

    def test_a_fact_goes_to_a_section_with_one_list_and_a_wrong_place_changes_nothing(self):
        before = self.file("sections", "experience.tex"), self.file("facts.md")
        for place in ("experience", "experience.4", "experience.0", "nothing", "../cv", "skills.1"):
            self.assertEqual(self.run_command("fact", place, self.NEW), 1, place)
            self.assertIn("SECTION.N", self.out)
        self.assertEqual(self.run_command("fact", "skills", "  "), 1)
        self.assertEqual((self.file("sections", "experience.tex"), self.file("facts.md")), before)
        with mock.patch.object(setup_cv, "compile_cv", return_value=(1, "the pack of the user")):
            self.ok("fact", "skills", "Kranschein & Gefahrgut")
        self.assertIn("  \\item Kranschein \\& Gefahrgut\n\\end{itemize}\n", self.file("sections", "skills.tex"))
        self.assertIn("| Kranschein & Gefahrgut | said by the user, ", self.file("facts.md"))

    def test_one_command_changes_a_fact_in_its_section_and_in_its_row_of_the_facts_file(self):
        changed = "Kranschein & Gefahrgut (ADR), 2024"
        with mock.patch.object(setup_cv, "compile_cv", return_value=(1, "the pack of the user")):
            self.ok("fact", "skills", "Kranschein & Gefahrgut")
            rows = len(self.file("facts.md").splitlines())
            self.ok("fact", "skills", changed, "--line", "4")  # the line that the command before added
            self.assertNotIn("no row of the facts file", self.out)
            self.assertNotIn(changed, self.out)
            self.assertIn("  \\item Kranschein \\& Gefahrgut (ADR), 2024\n\\end{itemize}\n", self.file("sections", "skills.tex"))
            self.assertEqual(self.file("sections", "skills.tex").count("\\item"), 4)
            facts = self.file("facts.md").splitlines()
            self.assertEqual((len(facts), facts[-1]), (rows, f"| {changed} | said by the user, {datetime.date.today().isoformat()} |"))
            self.ok("fact", "experience.2", self.NEW, "--line", "1")  # a line of the CV whose row has other words
            self.assertIn("no row of the facts file holds the words of the old line", self.out)
            second = self.file("sections", "experience.tex").split("\\cvrole")[2]
            self.assertEqual((second.count("\\item"), "Führung" in second), (3, False))
            self.assertIn("  \\item \\textbf{Einführung} von 3 Staplern mit Kamera\n", second)
            self.assertEqual(len(self.file("facts.md").splitlines()), rows + 1)
            before = self.file("sections", "skills.tex"), self.file("facts.md")
            for line in ("0", "5", "x"):
                self.assertEqual(self.run_command("fact", "skills", self.NEW, "--line", line), 1, line)
                self.assertIn("--line L names line L", self.out)
            self.assertEqual((self.file("sections", "skills.tex"), self.file("facts.md")), before)

    def test_a_section_that_the_user_edited_is_not_overwritten_and_a_step_before_the_accept_uses_add(self):
        with open(os.path.join(self.my, "sections", "skills.tex"), "a", encoding="utf-8") as f:
            f.write("% a note of the user\n")
        self.assertEqual(self.run_command("fact", "skills", self.NEW), 1)
        self.assertIn("edited since the last record", self.out)
        self.assertNotIn(self.NEW, self.file("facts.md"))
        with open(os.path.join(self.my, "cv-read.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.assertEqual(self.run_command("fact", "skills", self.NEW, "--over"), 1)
        self.assertIn("run `add`", self.out)


WINDOWS_PLACE = "W" +":\\my\\cv.pdf"  # joined from parts: no fixed path of a computer is in a shared file


class Open(Case):
    """After the compile, the CV is opened for the user, or its place is shown in the form that the system opens."""

    def shown(self, system, programs, fails=()):
        pdf = settings.path("cv")[:-4] + ".pdf"
        with open(pdf, "w", encoding="utf-8") as f:
            f.write("a PDF")
        ran = []

        def run(command, **options):
            ran.append(command[0])
            out = WINDOWS_PLACE + "\n" if command[0] == "wslpath" else ""
            return subprocess.CompletedProcess(command, int(command[0] in fails), out, "")
        with mock.patch.object(setup_cv.setup_computer, "_system", lambda: system), \
                mock.patch.object(setup_cv.shutil, "which", lambda name: name if name in programs else None), \
                mock.patch.object(setup_cv.subprocess, "run", run):
            self.ok("open")
        return pdf, ran

    def test_the_cv_is_opened_on_linux_on_wsl_and_on_macos(self):
        pdf, ran = self.shown("linux", ("xdg-open",))
        self.assertEqual((self.out.splitlines(), ran), ([f"the CV: {pdf}", "opened with xdg-open"], ["xdg-open"]))
        pdf, ran = self.shown("macos", ("open",))
        self.assertEqual((self.out.splitlines(), ran), ([f"the CV: {pdf}", "opened with open"], ["open"]))
        pdf, ran = self.shown("wsl", ("wslpath", "cmd.exe", "wslview"))
        self.assertEqual((self.out.splitlines(), ran), ([f"the CV: {WINDOWS_PLACE}", "opened with cmd.exe"], ["wslpath", "cmd.exe"]))

    def test_a_program_that_fails_gives_the_next_one_and_then_the_place_that_the_user_opens(self):
        pdf, ran = self.shown("wsl", ("wslpath", "cmd.exe", "wslview"), fails=("cmd.exe",))  # Windows has no program for a PDF
        self.assertEqual((self.out.splitlines()[1], ran), ("opened with wslview", ["wslpath", "cmd.exe", "wslview"]))
        pdf, ran = self.shown("linux", ())
        self.assertEqual(self.out.splitlines()[0], f"the CV: {pdf}")
        self.assertIn("not opened", self.out.splitlines()[1])
        os.remove(pdf)
        self.assertEqual(self.run_command("open"), 1)


class CommandFile(unittest.TestCase):
    def test_the_step_names_each_command_of_the_tool_and_its_fixed_questions(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            step = f.read().split("\n## /setup cv\n")[1].split("\n## /setup region\n")[0]
        commands = [line.split()[1] for line in setup_cv.__doc__.splitlines() if line.startswith("  setup_cv.py ")]
        self.assertEqual(len(set(commands)), 20)
        for command in commands:
            self.assertIn(f"python3 scripts/setup_cv.py {command}", step, command)
        self.assertNotIn("These lines have no number", step)
        for text in ("A line with no number is no flagged fact", '"keep all as they are"',
                     '"May you work in <country> with no visa and no work permit? Say on what ground', "Sensitive answers",
                     "A ground that the user gives is saved in this answer as the user wrote it"):
            self.assertIn(text, step)
        self.assertNotIn("right_to_work", step)  # one name for the right to work
        with open(COMMAND_FILE, encoding="utf-8") as f:  # the right to work is asked one time, in the CV step
            forms = f.read().split("\n## /setup forms\n")[1].split("\n## /setup trial\n")[0]
        for text in ("this line is no question: the user answered it in the CV step", 'with the words "saved in the CV step"'):
            self.assertIn(text, forms)
        self.assertNotIn("show it beside this line", forms)
        # two sessions read one CV in two ways: the text decides the case of a count of years, and the form of its question
        for text in ("a count of years that the CV states", "differs from it by more than one year",
                     "the line conflicts with the dates: flag it \"unclear\"", "the line is no flagged fact",
                     "A question about a fact that conflicts with another one gives the two values, and its answers are these values",
                     "take the count of the dates from the last line of `flagged`", "that is about 14 years",
                     "(twelve years / 14 years / leave the line out)"):
            self.assertIn(text, step)
        for kind in setup_cv.KINDS:
            self.assertIn(kind, step)
        for flag in setup_cv.FLAGS:
            self.assertIn(f'"{flag}"', step)

    def test_the_contact_question_names_what_the_user_can_add_and_how_a_line_changes(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            step = f.read().split("\n## /setup cv\n")[1].split("\n## /setup region\n")[0]
        for text in ('the heading "Contact data"', 'the heading "Languages"',
                     "python3 scripts/setup_cv.py line <field> '<value>'",
                     '"You can add: LinkedIn, GitHub, a website, another line."',
                     '"To change a line, give me its new text. To remove a line, say \'remove\' and its name."',
                     '"The line below the name is a default. Each application gets its own line, written for its ad."',
                     '"Is this contact data correct? (ok / change / later)"',
                     "python3 scripts/settings.py set profile.person.<field> '<value>'",
                     "python3 scripts/settings.py set profile.person.extra '[",
                     "python3 scripts/settings.py clear profile.person.<field>",
                     "Never say that the header cannot show one of them."):
            self.assertIn(text, step)
        for field in setup_cv.PERSON:  # the text names each field that the tool takes
            self.assertIn(f"`{field}`", step, field)

    def test_the_skills_of_an_application_write_and_check_the_line_below_the_name(self):
        skills = os.path.join(ROOT, ".claude", "skills")
        with open(os.path.join(skills, "application-tailor", "SKILL.md"), encoding="utf-8") as f:
            tailor = f.read()
        for text in ("The line below the name is written new for each application.", "`\\cvtagline{<the line>}`",
                     "Write no role, no job title and no level that the facts do not show",
                     "python3 scripts/settings.py get profile.person.tagline",
                     "`\\item \\textbf{action}`, then the task, then `\\textbf{the result or the number}`",
                     "A line below `% ALWAYS INCLUDE` is the main result of its job: it stays in each tailored CV"):
            self.assertIn(text, tailor)
        with open(os.path.join(skills, "application-verifier", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("- `tagline`: the application has its own line below the name", f.read())


if __name__ == "__main__":
    unittest.main()
