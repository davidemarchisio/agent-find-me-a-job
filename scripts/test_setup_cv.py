#!/usr/bin/env python3
"""Tests of the CV step of setup (scripts/setup_cv.py).

Each test works in an empty personal folder inside a new outer repo. The CV file is the invented CV
of the example person, made as a PDF from its text. The read is what an agent gives after it read
that file: each value in it is a value of the example person.

Run: python3 scripts/test_setup_cv.py
"""
import contextlib
import io
import json
import os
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
COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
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
                     {"text": "Führung einer Schicht mit zehn Mitarbeitenden", "flag": ""},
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

    def test_a_file_with_no_text_asks_for_pasted_text(self):
        empty = os.path.join(self.my, "documents", "scan.txt")
        with open(empty, "w", encoding="utf-8") as f:
            f.write("12 34\n")
        self.assertEqual(self.run_command("text", empty), 1)
        self.assertIn("pasted text", self.out)

    def test_the_read_is_saved_and_the_report_holds_no_text_of_a_fact(self):
        self.ok("read", stdin=the_read())
        self.assertIn("saved: 3 sections, 9 facts, 3 flagged", self.out)
        for line in ("1.1.2: no number", "1.2: unclear", "1.2.2: no number"):
            self.assertIn(line, self.out)
        self.assertNotIn("1.2.1", self.out)  # an empty flag: the line needs no number
        self.assertNotIn("Lagerleiter", self.out)
        self.assertEqual(subprocess.run(["git", "-C", self.my, "status", "--porcelain"], capture_output=True, text=True).stdout,
                         "?? documents/\n")  # the draft is recorded; the CV file is the file of the user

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
        self.assertIn("part 8, the flagged facts: with no answer: 3", self.out)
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
        self.assertIn("part 11, the documents: files with no label: 1", self.out)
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
    def test_a_fact_with_no_number_stays_without_a_number_when_the_user_skips_it(self):
        self.ok("read", stdin=the_read())
        self.ok("contact")
        self.assertEqual(self.run_command("write"), 1)  # a flagged fact has no answer yet
        self.assertIn("3 flagged facts", self.out)
        self.ok("skip")
        self.assertIn("skipped: 2 lines", self.out)
        self.ok("answer", "1.2", "--keep")
        self.ok("write")
        self.assertIn("  \\item " + NO_NUMBER + "\n", self.file("sections", "experience.tex"))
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
        self.assertIn("\\hfill 2015 bis 2019", experience)
        self.assertIn("  \\item Budget von 100 \\% eingehalten\n", experience)
        self.assertNotIn("Scanner", experience + facts)
        self.assertIn("| Wareneingang für 40 Lkw am Tag | said by the person in setup |", facts)
        self.assertIn("| Schichtführer Lager, Probe Spedition KG, Musterstadt, 2015 bis 2019 | said by the person in setup |", facts)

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
        self.assertIn("\\input{sections/summary}\n\\cvsections\n\\input{sections/languages}\n", self.file("cv.tex"))
        self.assertEqual(self.file("sections", "summary.tex"), "\\section*{Profil}\n\nLagerleiter.\nSeit 2012.\n")
        self.assertEqual(self.file("sections", "skills.tex"),
                         "\\section*{Kenntnisse}\n\n\\begin{itemize}\n  \\item Lagerverwaltungssystem, Tabellenkalkulation\n"
                         "  \\item Staplerschein \\& Ausbildereignung\n\\end{itemize}\n")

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
        read["sections"] = read["sections"][:2]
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
        self.assertEqual((region["latex_language"], region["page_limits"]["cv"]), ("ngerman", "2"))
        self.assertIn("the shipped pack de", origin)
        settings.set("profile.person.country", "PT")
        region, origin = setup_cv._region()
        self.assertEqual(region, {"latex_language": "ngerman", "page_limits": {"cv": setup_cv.NO_LIMIT}})
        settings.set("profile.regions", "de")
        self.assertEqual(setup_cv._region()[0], "de")

    def test_the_list_of_the_documents_says_what_each_file_is(self):
        self.ok("documents")
        self.assertEqual(self.out, "cv.pdf: no label yet\n")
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
        shown = subprocess.run(["pdftotext", os.path.join(self.my, "cv.pdf"), "-"], capture_output=True, text=True).stdout
        for text in ("Max Mustermann", "BERUFSERFAHRUNG", "Schichtführer Lager", "2009 bis 2012", "Staplerschein & Ausbildereignung"):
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
        self.assertEqual(self.out.splitlines()[-1], "go on with part 11")
        self.ok("document", "cv.pdf", "other", "Lebenslauf")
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

    def test_a_short_cv_passes_and_a_cv_over_the_limit_does_not(self):
        read = the_read()
        read["sections"] = read["sections"][1:2]
        self.written_short(read)
        self.ok("compile")
        settings.set("profile.regions", PACK)
        settings.set(f"region.{PACK}.countries", "DE")
        settings.set(f"region.{PACK}.page_limits.cv", "1")
        read["sections"][0]["entries"][0]["lines"] = [f"Zeile {number} der Ausbildung" for number in range(1, 120)]
        self.written_short(read)
        self.assertEqual(self.run_command("compile"), 1)
        self.assertIn("the limit is 1: cut text", self.out)
        self.assertFalse(os.path.exists(os.path.join(self.my, "cv.pdf")))

    def written_short(self, read):
        self.ok("read", stdin=read)
        self.ok("contact")
        self.ok("write")


class CommandFile(unittest.TestCase):
    def test_the_step_names_each_command_of_the_tool_and_its_fixed_questions(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            step = f.read().split("\n## /setup cv\n")[1].split("\n## /setup region\n")[0]
        commands = [line.split()[1] for line in setup_cv.__doc__.splitlines() if line.startswith("  setup_cv.py ")]
        self.assertEqual(len(set(commands)), 15)
        for command in commands:
            self.assertIn(f"python3 scripts/setup_cv.py {command}", step, command)
        for text in ('"These lines have no number. Add what you know, or skip all."',
                     '"Do you need a visa or a work permit to work in <country>?"', "Sensitive answers"):
            self.assertIn(text, step)
        for kind in setup_cv.KINDS:
            self.assertIn(kind, step)
        for flag in setup_cv.FLAGS:
            self.assertIn(f'"{flag}"', step)


if __name__ == "__main__":
    unittest.main()
