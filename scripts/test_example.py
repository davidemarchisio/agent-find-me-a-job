#!/usr/bin/env python3
"""Tests of the example people: the folder examples/person-de/, then the folders of the two other people.

The folder has the shape of the personal folder. Each value of the person is in
examples/invented-values.json. No PDF, DOCX or image is committed: the CV file
is made from the text, here and in each later test that needs it.

Run: python3 scripts/test_example.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import check_files  # noqa: E402
import make_cv_file  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
APPLICATION = os.path.join(PERSON, "applications", "beispiel-logistik-lagerleiter")
LISTS = ("scripts/scan.py", "scripts/scan-exceptions.json", "scripts/public-names.json",
         "examples/invented-values.json")


def read(*parts):
    with open(os.path.join(PERSON, *parts), encoding="utf-8") as f:
        return f.read()


def invented():
    with open(os.path.join(ROOT, "examples", "invented-values.json"), encoding="utf-8") as f:
        data = json.load(f)
    return next(p for p in data["people"] if p["id"] == "person-de"), data["ids"][0]["value"]


def invented_profile():
    with open(os.path.join(ROOT, "examples", "invented-values.json"), encoding="utf-8") as f:
        return next(p for p in json.load(f)["profiles"] if p["id"] == "person-de")


def with_folder(code):
    """Run Python code that reads the folder through the one variable."""
    result = subprocess.run([sys.executable, "-B", "-c", "import settings\n" + code],
                            env={**os.environ, settings.VARIABLE: PERSON, "PYTHONPATH": os.path.join(ROOT, "scripts")},
                            capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


def scan_folders(test, people, made=None):
    """The scan of the gate passes on a new repo with the folders of the people, the lists and the made files."""
    home = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, home)
    repo = os.path.join(home, "repo")
    env = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.path.join(home, "gitconfig")}
    for person in people:
        shutil.copytree(os.path.join(ROOT, "examples", person), os.path.join(repo, "examples", person))
    for path in LISTS:
        os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
        shutil.copy(os.path.join(ROOT, path), os.path.join(repo, path))
    for path, data in (made or {}).items():
        with open(os.path.join(repo, path), "wb") as f:
            f.write(data)
    for args in (["git", "init", "-q"], ["git", "add", "-A"], [sys.executable, "-B", "scripts/scan.py"]):
        result = subprocess.run(args, cwd=repo, env=env, capture_output=True, text=True)
        test.assertEqual(result.returncode, 0, result.stderr)
    test.assertNotIn("refused", result.stderr)


class ExampleTest(unittest.TestCase):
    def test_settings_check_passes(self):
        result = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "settings.py"), "check"],
                                env={**os.environ, "AFMAJ_MY": PERSON}, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)

    def test_person_values_are_the_invented_values(self):
        person, device = invented()
        profile = json.loads(read("profile.json"))
        self.assertEqual(profile["person"], {key: value for key, value in person.items() if key not in ("id", "role")})
        self.assertEqual(json.loads(read("computer.json"))["device_id"], device)
        for value in (person["name"], person["email"], person["phone"], person["street"]):
            self.assertIn(value, read("documents", "cv.txt"))
            self.assertIn(value, read("identity.tex"))

    def test_folder_has_the_parts_and_no_binary_file(self):
        for parts in (("sections",), ("region", "de", "region.json"), ("region", "de", "sources.json"),
                      ("setup-state.json",), ("applications", "beispiel-logistik-lagerleiter", "ad.md")):
            self.assertTrue(os.path.exists(os.path.join(PERSON, *parts)), parts[-1])
        self.assertTrue([name for name in os.listdir(APPLICATION) if name.endswith(".tex")])
        for _, _, names in os.walk(PERSON):
            for name in names:
                self.assertIn(os.path.splitext(name)[1], check_files.TYPES - {".py", ".js", ".sh"}, name)

    def test_profile_values_are_the_invented_values(self):
        block = invented_profile()
        profile = json.loads(read("profile.json"))
        for part in ("targets", "languages", "form_answers"):
            self.assertEqual(profile[part], block[part], part)
        self.assertEqual(profile["limits"], {key.split(".")[-1]: value for key, value in settings.DEFAULTS.items()
                                             if key.startswith("profile.limits.")})
        computer = json.loads(read("computer.json"))
        for part in ("browsers", "ports", "profiles", "tools", "loops", "models"):
            self.assertTrue(computer[part], part)

    def test_the_example_shows_one_own_change_of_each_kind_and_the_docs_name_each_place(self):
        with open(os.path.join(ROOT, "docs", "daily-use.md"), encoding="utf-8") as f:
            docs = f.read().split("\n## Your own changes\n")[1].split("\n## ")[0]
        # the look of the documents: an own template that differs from the shared one
        with open(os.path.join(ROOT, "latex", "cv.tex"), encoding="utf-8") as f:
            self.assertNotEqual(read("latex", "cv.tex"), f.read())
        self.assertIn("\\input{sections/volunteering}", read("latex", "cv.tex"))
        self.assertIn("- ", read("rules.md"))  # the rules of the user
        words = read("words.md")  # the words to use and to avoid
        self.assertLess(words.index("## Use\n\n- "), words.index("## Avoid\n\n- "))
        self.assertTrue(json.loads(read("profile.json"))["form_answers"])  # the answers of forms
        self.assertTrue(os.path.isfile(os.path.join(ROOT, ".claude", "commands", "apply.md")))  # the command of the own steps
        self.assertIn("- ", read("steps", "apply.md"))
        for place in ("`my/latex/`", "`my/rules.md`", "`my/words.md`", "`form_answers`", "`my/steps/<name>.md`",
                      "examples/person-de/latex/cv.tex", "examples/person-de/words.md", "examples/person-de/steps/apply.md"):
            self.assertIn(place, docs, place)

    def test_each_named_place_is_found_through_the_one_variable(self):
        places = with_folder("for name in settings.PLACES: print(settings.path(name))")
        self.assertEqual(len(places), len(settings.PLACES))
        for place in places:
            self.assertTrue(place.startswith(PERSON + os.sep), place)
            # the first run makes the logs folder and the folder of the tracker; the first search makes its state
            # and its runs; the first case of the labour-law skill makes its folder; the alert reader makes the
            # file of the alert mails when the mail connection of the agent gives the first mail; the optional
            # parts of setup make the portfolio folder and the cowork folder; only a user with no CV file has
            # the answers of the interview; the read of the CV is there only until the user accepts the CV;
            # the file of the faults is made when a setup session writes the first fault down
            made_later = [os.path.basename(settings.PLACES[name]) for name in
                          ("logs", "tracker-files", "database", "runs", "browser-profiles", "legal", "alert-mail",
                           "portfolio", "cowork", "interview", "cv-read", "setup-faults", "career-sources")]
            if os.path.basename(place) not in made_later:
                self.assertTrue(os.path.exists(place), os.path.basename(place))

    def test_data_files_start_empty(self):
        for name in ("tracker", "contacts", "leads", "processes"):
            self.assertEqual(read(*settings.PLACES[name].split("/")), "", name)
        self.assertEqual(json.loads(read(settings.PLACES["board"])), {"next_id": 1, "tasks": []})
        for name in ("rules", "facts", "scoring-rules"):
            self.assertTrue(read(*settings.PLACES[name].split("/")).strip(), name)
        titles = [title for track in json.loads(read("search", "title-list.json"))["tracks"].values() for title in track]
        for title in invented_profile()["targets"]["titles"]:
            self.assertIn(title, titles)

    def test_region_folder_is_a_copy_of_the_shipped_pack_with_its_date(self):
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            shipped = f.read()
        self.assertEqual(read("region", "de", "sources.json"), shipped)
        self.assertEqual(json.loads(read("region", "de", "region.json"))["pack_date"], json.loads(shipped)["state"]["date"])

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_cv_file_is_made_as_pdf_from_the_text(self):
        text = read("documents", "cv.txt")
        data = make_cv_file.pdf(text)
        self.assertTrue(data.startswith(b"%PDF-"))
        shown = subprocess.run(["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, check=True)
        shown = shown.stdout.decode("utf-8")
        for line in text.splitlines():
            self.assertIn(line.strip(), shown)

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_long_text_gives_more_pages_and_special_signs_are_kept(self):
        data = make_cv_file.pdf("word " * 60 + "\n" + "line\n" * 120 + "a(b)\\c ü € Ω\n")
        self.assertGreater(data.count(b"/Type /Page "), 1)
        shown = subprocess.run(["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, check=True)
        shown = shown.stdout.decode("utf-8")
        self.assertIn("a(b)\\c ü € ?", shown)  # a letter outside Windows-1252 becomes "?"
        self.assertLessEqual(max(len(line.strip()) for line in shown.splitlines()), make_cv_file.WIDTH)
        self.assertTrue(make_cv_file.pdf("").startswith(b"%PDF-"))

    def test_scan_passes_on_the_folder_and_on_the_made_pdf(self):
        scan_folders(self, ["person-de"], {"examples/person-de/documents/cv.pdf": make_cv_file.pdf(read("documents", "cv.txt"))})

    # The application compiles from another folder: scripts/test_latex_build.py.


class OtherPeopleTest(unittest.TestCase):
    """The accountant in Brazil (a CV as text in Portuguese, one application) and the newly qualified nurse
    in the UK (no CV file: the answers of the interview)."""
    PEOPLE = ("person-br", "person-uk")
    NO_FILE_YET = (("person-uk", "documents"), ("person-uk", "applications"),  # git keeps no empty folder
                   ("person-br", "outreach"), ("person-uk", "outreach"),  # no email to a recruiter yet
                   # the list of certificates and references: the tool writes it, and they have none to list
                   ("person-br", "document-list"), ("person-uk", "document-list"))

    def load(self, person, *parts):
        with open(os.path.join(ROOT, "examples", person, *parts), encoding="utf-8") as f:
            return f.read()

    def invented(self, person, block="people"):
        with open(os.path.join(ROOT, "examples", "invented-values.json"), encoding="utf-8") as f:
            return next(p for p in json.load(f)[block] if p["id"] == person)

    def test_settings_check_passes(self):
        for person in self.PEOPLE:
            result = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "settings.py"), "check"],
                                    env={**os.environ, "AFMAJ_MY": os.path.join(ROOT, "examples", person)},
                                    capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ""), person + ": " + result.stdout)

    def test_scan_passes_on_both_folders(self):
        scan_folders(self, self.PEOPLE)

    def test_each_person_holds_the_profile_fields_of_the_start_step_and_the_mail_answer(self):
        import setup_state
        fields = [part for step in ("start", "accounts") for part in setup_state.PARTS[step] if part.startswith("profile.")]
        self.assertIn("profile.chat_language", fields)
        self.assertIn("profile.alerts.reader", fields)
        for person in ("person-de",) + self.PEOPLE:
            profile = json.loads(self.load(person, "profile.json"))
            for field in fields:
                value = profile
                for key in field.split(".")[1:]:
                    value = value.get(key) if isinstance(value, dict) else None
                self.assertTrue(value, person + ": " + field)
            self.assertEqual(profile["alerts"]["reader"], "off", person)  # no invented person has a mailbox

    def test_no_binary_file_and_each_place_of_the_personal_folder(self):
        for person in self.PEOPLE:
            folder = os.path.join(ROOT, "examples", person)
            for _, _, names in os.walk(folder):
                for name in names:
                    self.assertIn(os.path.splitext(name)[1], check_files.TYPES - {".py", ".js", ".sh"}, name)
            made_later = ("logs", "tracker-files", "database", "runs", "browser-profiles", "legal", "alert-mail",
                          "portfolio", "cowork", "interview", "cv-read", "setup-faults", "career-sources",  # as for the first person
                          "latex", "steps", "words")  # the places of own changes: only a user who wants one makes them
            for name, place in settings.PLACES.items():
                if name not in made_later and (person, name) not in self.NO_FILE_YET:
                    self.assertTrue(os.path.exists(os.path.join(folder, *place.split("/"))), person + ": " + name)

    def test_values_are_the_invented_values(self):
        for person in self.PEOPLE:
            profile = json.loads(self.load(person, "profile.json"))
            values = {key: value for key, value in self.invented(person).items() if key not in ("id", "role")}
            self.assertEqual(profile["person"], values, person)
            block = self.invented(person, "profiles")
            for part in ("targets", "licences", "languages", "form_answers"):
                self.assertEqual(profile[part], block[part], person + ": " + part)
            self.assertEqual(json.loads(self.load(person, "region", profile["regions"][0], "region.json"))["countries"],
                             [values["country"]], person)
            for value in (values["name"], values["email"]):
                self.assertIn(value, self.load(person, "identity.tex"), person)

    def test_accountant_has_a_cv_as_text_and_one_application(self):
        person = self.invented("person-br")
        cv = self.load("person-br", "documents", "cv.txt")
        for value in (person["name"], person["email"], "Experiência"):
            self.assertIn(value, cv)
        applications = os.path.join(ROOT, "examples", "person-br", "applications")
        self.assertEqual(len(os.listdir(applications)), 1)
        self.assertEqual(sorted(name for name in os.listdir(os.path.join(applications, os.listdir(applications)[0]))
                                if "." in name), ["ad.md", "cover-letter.tex", "cv.tex"])

    def test_nurse_has_no_cv_file_a_registration_an_hour_pay_floor_and_the_answers(self):
        folder = os.path.join(ROOT, "examples", "person-uk")
        for name in ("documents", "applications"):
            self.assertFalse(os.path.exists(os.path.join(folder, name)), name)
        profile = json.loads(self.load("person-uk", "profile.json"))
        self.assertTrue(profile["licences"])
        self.assertEqual(profile["targets"]["pay_floor"]["period"], "hour")
        answers = self.load("person-uk", "interview-answers.md")
        for value in (profile["person"]["name"], profile["person"]["email"], profile["licences"][0], "later"):
            self.assertIn(value, answers)


if __name__ == "__main__":
    unittest.main()
