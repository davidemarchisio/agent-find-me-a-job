#!/usr/bin/env python3
"""The short check: a CV in Japanese at the start of setup gives the fixed message and switches the search off.

The CV is invented and is built from the text below, as a DOCX file. The test runs the commands
of the start step as the command file names them, each as its own program, in an empty personal
folder inside a new outer repo. Then it gives the search one ad from a source and two jobs that
the user adds by hand, and it gives the tailoring skill one ad.

No test opens an address and no test calls a model.

Run: python3 scripts/test_short_check.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_pass  # noqa: E402
import job_sources  # noqa: E402
import settings  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
SKILL_FILE = os.path.join(ROOT, ".claude", "skills", "application-tailor", "SKILL.md")
CV = """履歴書

氏名: 見本 太郎
住所: 見本市 見本町 一丁目
メール: taro@mihon.example

職歴
倉庫管理者として五年間、二交代制の倉庫でチームを率いました。
入荷、在庫管理、出荷の計画を担当しました。

学歴
物流の専門学校を卒業しました。

資格
フォークリフト運転技能講習 修了
"""
MESSAGE = """> This version works only with languages written in Latin letters. <Language> is not one of them.
> OFF for <language>: the job search, the reading of ads, and CVs and letters.
> Reason: the search would take different jobs for one job and drop them with no message, and the fonts and name fields for <language> are not built.
> What works: CVs and letters in a language written in Latin letters, jobs that you add yourself from ads in such a language, the tracker and the task board.
> Go on with these limits? (ok / stop)
"""
JAPANESE_AD = "倉庫の管理者を募集しています。二交代制の倉庫でチームを率いる仕事です。SAP の経験を歓迎します。"
GERMAN_AD = "Wir suchen einen Lagerleiter für unser Lager mit zwei Schichten."
REASON = "the ad is mainly in a script that is switched off (CJK)"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ShortCheck(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        outer = os.path.join(self.top, "outer")
        self.my = os.path.join(outer, "my")
        os.mkdir(outer)
        subprocess.run(["git", "-C", outer, "init", "--quiet"], check=True)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None else os.environ.update({settings.VARIABLE: old}))

    def tool(self, name, *args):
        """One command of a script, as its own program: (exit code, printed text)."""
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", name), *args],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout + done.stderr

    def cv_file(self):
        """The CV as a DOCX file in the documents folder, one paragraph for each line of the text."""
        folder = os.path.join(self.my, "documents")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "cv.docx")
        body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in CV.splitlines())
        with zipfile.ZipFile(path, "w") as f:
            f.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document><w:body>{body}</w:body></w:document>')
        return path

    def start(self):
        """The start step up to the "ok" of the user."""
        self.assertEqual(self.tool("setup_start.py", "repo")[0], 0)
        self.assertEqual(self.tool("setup_start.py", "script", "cv", self.cv_file()),
                         (3, "script: CJK\nnot Latin: show the fixed message of the start step\n"))
        self.assertEqual(self.tool("setup_start.py", "off", "CJK"), (0, "switched off: CJK\n"))

    def test_the_cv_and_the_language_are_found_before_the_first_install_and_nothing_is_off_yet(self):
        self.assertEqual(self.tool("setup_start.py", "repo")[0], 0)
        code, out = self.tool("setup_start.py", "script", "cv", self.cv_file())
        self.assertEqual((code, out), (3, "script: CJK\nnot Latin: show the fixed message of the start step\n"))
        self.assertEqual(self.tool("setup_start.py", "script", "language", "日本語")[0], 3)
        self.assertEqual(settings.get("profile.document_script"), "CJK")
        with self.assertRaises(settings.SettingsError):  # the switch waits for the "ok" of the user
            settings.get("profile.scripts_off")

    def test_the_command_file_holds_the_fixed_message_after_exit_3_and_before_the_computer_step(self):
        text = read(COMMAND_FILE)
        start = text[text.index("## /setup start"):text.index("## /setup computer")]
        self.assertIn(MESSAGE, start)
        self.assertLess(start.index("Exit 3 of part 6 or part 7"), start.index(MESSAGE))
        self.assertLess(start.index(MESSAGE), start.index("python3 scripts/setup_start.py off <SCRIPT>"))

    def test_after_ok_the_search_takes_in_no_ad_in_that_script_from_a_source_or_by_hand(self):
        self.start()
        self.assertEqual(settings.get("profile.scripts_off"), ["CJK"])
        os.makedirs(os.path.dirname(settings.path("leads")), exist_ok=True)
        by_hand = [{"company": "Musterlager GmbH", "title": "倉庫管理者", "location": "見本市", "jd": JAPANESE_AD},
                   {"company": "Musterlager GmbH", "title": "Lagerleiter", "location": "Musterstadt", "jd": GERMAN_AD}]
        with open(settings.path("leads"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(lead, ensure_ascii=False) + "\n" for lead in by_hand))
        leads = job_sources.inbox(settings.path("leads"), [])
        taken, why, failed = job_pass._fetched({"name": job_pass.HAND, "fetch": lambda: leads}, dt.date.today())
        self.assertEqual(([lead["title"] for lead in taken], failed), (["Lagerleiter"], False))
        self.assertTrue(why.startswith(f"1 leads refused: {REASON}"), why)
        found = [{"company": "Musterlager GmbH", "title": "倉庫管理者", "location": "見本市", "jd": JAPANESE_AD}]
        taken, why, failed = job_pass._fetched({"name": "feed:a", "fetch": lambda: found}, dt.date.today())
        self.assertEqual((taken, failed), ([], False))
        self.assertTrue(why.startswith(f"1 leads refused: {REASON}"), why)

    def test_after_ok_no_document_is_made_for_an_ad_in_that_script(self):
        self.start()
        folder = os.path.join(self.my, "applications", "2030-01-01-musterlager-lagerleiter")
        os.makedirs(folder)
        ad = os.path.join(folder, "ad.md")
        for text, code in ((JAPANESE_AD, 3), (GERMAN_AD, 0)):
            with open(ad, "w", encoding="utf-8") as f:
                f.write(text)
            got, out = self.tool("text_script.py", ad)
            self.assertEqual(got, code, out)
            self.assertEqual(REASON in out, code == 3)
            self.assertNotIn(text[:8], out)
        skill = read(SKILL_FILE)
        check = skill.index("python3 scripts/text_script.py my/applications/<folder>/ad.md")
        self.assertLess(skill.index("Save the full text of the ad"), check)
        self.assertLess(check, skill.index("## Step 3"))
        step = skill[check:skill.index("## Step 3")]
        for words in ("Exit 3", "make no CV and no letter", "Exit 1", "stop too"):
            self.assertIn(words, step)

    def test_with_no_switch_an_ad_in_that_script_is_not_refused(self):
        self.assertEqual(self.tool("setup_start.py", "repo")[0], 0)
        ad = os.path.join(self.my, "ad.md")
        with open(ad, "w", encoding="utf-8") as f:
            f.write(JAPANESE_AD)
        self.assertEqual(self.tool("text_script.py", ad), (0, ""))
        with open(os.path.join(self.my, "bad.md"), "wb") as f:
            f.write(b"\xff\xfe\xff")  # no text
        for name in ("no-file.md", "bad.md"):
            code, out = self.tool("text_script.py", os.path.join(self.my, name))
            self.assertEqual(code, 1, out)
            self.assertNotIn(self.top, out)  # the message holds no path
        self.assertEqual(self.tool("text_script.py")[0], 2)


if __name__ == "__main__":
    unittest.main()
