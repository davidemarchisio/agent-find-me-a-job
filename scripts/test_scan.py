#!/usr/bin/env python3
"""Tests of the scan: each test stages files in a new temporary repo and runs the scan.

The search list of the tests is a planted list in the temporary folder, never the
private search list. A value that the scan must refuse is joined from parts at run
time, so that this file itself passes the scan.
Run: python3 scripts/test_scan.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = "scripts/scan.py"
RULES = "scripts/scan-exceptions.json"
COPIED = (SCAN, RULES, "scripts/public-names.json", "examples/invented-values.json")
WORD = "Planted Word"
HIT = "search list, string.name"
PLANTED_LIST = ("# A planted list for the tests.\n"
                "string.name\tPlanted Word\n"
                "string.contact\t+" "49 30 23125 199\n"
                "fact.city\tPlantstadt\n")
CLEAN = ("Max Mustermann, max.mustermann@mustermann.example, +49 176 04069001, 0176 04069001\n"
         "Frau Musterfrau and Herr Otto Normalverbraucher\n"
         "Musterlager GmbH, Beispiel Logistik AG, https://beispiel-logistik.example/jobs\n"
         "See https://github.com/ and python.org. Device: example-device-0001\n").encode()


def stream(data):
    packed = zlib.compress(data)
    return b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(packed), packed)


def pdf(content, meta=b"<x:xmpmeta/>"):
    """A small PDF with one page. The page text and the metadata are compressed."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R /Metadata 6 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        stream(b"BT /F1 12 Tf 20 100 Td " + content + b" ET"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        stream(meta),
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    size = len(objects) + 1
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + (b"xref\n0 %d\n0000000000 65535 f \n%s"
                  b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                  % (size, table, size, len(out)))


def zipped(name, data):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr(name, data)
    return buffer.getvalue()


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.repo = os.path.join(self.home, "repo")
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": self.home,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.path.join(self.home, "gitconfig"),
        }
        os.makedirs(self.repo)
        self.git("init", "-q")
        self.git("config", "user.name", "tester")
        self.git("config", "user.email", "tester@test.invalid")
        for path in COPIED:
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, path), os.path.join(self.repo, path))
        self.planted = os.path.join(self.home, "planted-list.txt")
        with open(self.planted, "w", encoding="utf-8") as f:
            f.write(PLANTED_LIST)
        self.git("config", "afmaj.searchlist", self.planted)

    def git(self, *args, env=None):
        return subprocess.run(["git", *args], cwd=self.repo, env={**self.env, **(env or {})},
                              capture_output=True, text=True)

    def commit(self, *args, env=None):
        """Makes a commit. Returns the short ID that the scan prints."""
        result = self.git("commit", "-q", "--allow-empty", *args, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.short("HEAD")

    def short(self, name):
        return self.git("rev-parse", name).stdout[:7]

    def write(self, path, data):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)

    def scan(self, *args, env=None):
        """Stages all files and runs the scan. Returns the exit code and the output."""
        self.assertEqual(self.git("add", "-A").returncode, 0)
        result = subprocess.run([sys.executable, "-B", SCAN, *args], cwd=self.repo,
                                env={**self.env, **(env or {})}, capture_output=True, text=True)
        return result.returncode, result.stderr

    def assert_clean(self, *args):
        code, output = self.scan(*args)
        self.assertEqual(code, 0, output)

    def assert_refused(self, *findings, args=(), env=None):
        code, output = self.scan(*args, env=env)
        self.assertNotEqual(code, 0, output)
        for finding in findings:
            self.assertIn(finding, output)
        return output

    def deleted_file(self):
        self.write("notes.md", b"A line with Planted Word in it.\n")
        self.git("add", "-A")
        with_file = self.commit("-m", "add notes")
        self.git("rm", "-q", "-f", "notes.md")
        self.commit("-m", "remove notes")
        self.assert_clean()  # the index and the newest files hold no word
        return with_file

    def test_planted_word_is_found_in_each_of_13_channels(self):
        word = WORD.encode()
        person = f"{WORD} <max.mustermann@mustermann.example>"
        in_commits = {
            "commit message": (lambda: self.commit("-m", "A change by PLANTED-W.o.r.d"),
                               "commit {} (message)"),
            "author": (lambda: self.commit("-m", "a change", "--author", person), "commit {} (author)"),
            "committer": (lambda: self.commit("-m", "a change", env={"GIT_COMMITTER_NAME": WORD}),
                          "commit {} (committer)"),
            "tag": (lambda: self.git("tag", "-a", "v1", "-m", f"Made by {WORD}") and self.short("v1"),
                    "tag {} (tag text)"),
            "file deleted in an earlier commit": (self.deleted_file, "commit {}: notes.md"),
        }
        channels = {
            "text": ("notes.md", b"A line with Planted Word in it.\n", "notes.md"),
            "changed form": ("cv.tex", b"\\textbf{PLANTED}\\,\\hspace{2pt}W-o-r-d\n", "cv.tex"),
            "file name": ("docs/Planted-Word.md", b"text\n", "docs/Planted-Word.md (file name)"),
            "PDF text": ("doc.pdf", pdf(b"[(Plan) -20 (ted Wo) 15 (rd)] TJ"), "doc.pdf (PDF text)"),
            "PDF data": ("doc.pdf", pdf(b"(Hello) Tj", b"<dc:creator>" + word + b"</dc:creator>"),
                         "doc.pdf (PDF data)"),
            "zip": ("pack.zip", zipped("inner/notes.txt", word), "pack.zip!inner/notes.txt"),
            "text with NUL bytes": ("notes.md", WORD.encode("utf-16-le"), "notes.md"),
            "symlink target": ("link.md", None, "link.md (symlink target)"),
        }
        self.assertEqual(len(channels) + len(in_commits), 13)
        self.assert_clean()
        for channel, (path, data, label) in channels.items():
            with self.subTest(channel=channel):
                if data is None:
                    os.symlink("planted/word.md", os.path.join(self.repo, path))
                else:
                    self.write(path, data)
                output = self.assert_refused(f"refused: {label}: {HIT}")
                if channel == "text with NUL bytes":
                    self.assertIn("notes.md: NUL byte in a text file", output)
                if channel != "file name":
                    self.assertNotIn("lanted", output, "the output holds no value of the list")
                if channel in ("PDF text", "PDF data", "zip", "text with NUL bytes"):
                    self.assertNotIn(word, data, "a text search cannot read this file")
                self.assertEqual(self.git("rm", "-q", "-f", path).returncode, 0)
                self.assert_clean()
        self.git("add", "-A")
        self.commit("-m", "the base")
        self.assert_clean("--commits", "--all")
        for channel, (plant, label) in in_commits.items():
            with self.subTest(channel=channel):
                found = f"refused: {label.format(plant())}: {HIT}"
                output = self.assert_refused(found, args=("--commits", "--all"))
                self.assertNotIn("lanted", output, "the output holds no value of the list")
                self.git("tag", "-d", "v1")
                self.assertEqual(self.git("reset", "-q", "--hard", "HEAD~2" if "deleted" in channel
                                          else "HEAD~1" if channel != "tag" else "HEAD").returncode, 0)
                self.assert_clean("--commits", "--all")

    def test_tagger_tag_name_and_branch_name_are_scanned(self):
        self.git("add", "-A")
        base = self.commit("-m", "the base")
        self.git("tag", "-a", "v1", "-m", "a version", env={"GIT_COMMITTER_NAME": WORD})
        self.assert_refused(f"refused: tag {self.short('v1')} (tagger): {HIT}", args=("--commits", "--all"))
        self.git("tag", "-d", "v1")
        for what, command in (("tag", ("tag", "planted-word")), ("branch", ("branch", "planted/word"))):
            self.assertEqual(self.git(*command).returncode, 0)
            output = self.assert_refused(f"refused: {what} name at {base}: {HIT}", args=("--commits", "--all"))
            self.assertNotIn("lanted", output, "the output holds no value of the list")
            self.git(command[0], "-D" if what == "branch" else "-d", command[1])
            self.assert_clean("--commits", "--all")

    def test_other_line_of_a_commit_is_scanned_with_its_name(self):
        self.git("add", "-A")
        self.commit("-m", "the base")
        raw = self.git("cat-file", "-p", "HEAD").stdout
        for line in ("planted-word 1", "note Planted Word"):
            made = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], cwd=self.repo,
                                  env=self.env, input=raw.replace("\n\n", f"\n{line}\n\n", 1),
                                  capture_output=True, text=True).stdout.strip()
            self.assertEqual(self.git("update-ref", "refs/heads/made", made).returncode, 0)
            output = self.assert_refused(f"refused: commit {made[:7]} (data): {HIT}", args=("--commits", "made"))
            self.assertNotIn("lanted", output, "the output holds no value of the list")

    def test_message_author_committer_and_branch_are_scanned_before_the_commit(self):
        message = os.path.join(self.home, "message")
        with open(message, "w", encoding="utf-8") as f:
            f.write("a change\n")
        self.assert_clean("--message", message)
        for who in ("author", "committer"):
            self.assert_refused(f"refused: {who}: {HIT}", args=("--message", message),
                                env={f"GIT_{who.upper()}_NAME": WORD})
        self.git("checkout", "-q", "-b", "planted-word")
        self.assert_refused(f"refused: branch name: {HIT}", args=("--message", message))
        self.git("checkout", "-q", "-b", "work")
        with open(message, "w", encoding="utf-8") as f:
            f.write("a change\n\nMade by PLANTED word.\n")
        output = self.assert_refused(f"refused: commit message: {HIT}", args=("--message", message))
        self.assertNotIn("lanted", output, "the output holds no value of the list")

    def test_entry_with_a_generic_kind_does_not_count(self):
        self.write("notes.md", b"A common word.\n")
        with open(self.planted, "a", encoding="utf-8") as f:
            f.write("string.company\tCommon\n")
        self.assert_refused("notes.md: search list, string.company")
        with open(self.planted, "w", encoding="utf-8") as f:
            f.write(PLANTED_LIST + "generic.string.company\tCommon\n")
        self.assert_clean()

    def test_file_with_only_invented_values_and_public_names_passes(self):
        self.write("notes.md", CLEAN)
        self.write("doc.pdf", pdf(b"(Max Mustermann) Tj"))
        self.write("pack.zip", zipped("inner/notes.txt", CLEAN))
        code, output = self.scan()
        self.assertEqual(code, 0, output)
        self.assertNotIn("refused", output)

    def test_fact_is_found_as_a_word_and_phone_as_digits(self):
        self.write("notes.md", b"Lives in PLANTSTADT.\n")
        self.assert_refused("notes.md: search list, fact.city")
        self.write("notes.md", b"The Plantstadter Platz is a common name.\n")
        self.assert_clean()
        for form in ("0" "30/23125-199", "+" "49 (30) 231 25 199", "00" "49 30 23125199"):
            self.write("notes.md", f"Tel. {form}\n".encode())
            self.assert_refused("notes.md: search list, string.contact")

    def test_letter_between_digits_ends_a_number(self):
        # Code constants on two lines must not join to a number of the list.
        self.write("code.py", b"FIRST = 0x4930\nfor c in range(23125):\n    n = 199\n")
        self.assert_clean()
        self.write("code.py", ("49 30\n" "23125\n199\n").encode())
        self.assert_refused("code.py: search list, string.contact")

    def test_value_that_is_on_no_list_is_refused(self):
        j = "".join
        values = {
            "email that is on no list": j(["someone", "@", "unlisted", ".org"]),
            "domain that is on no list": j(["https://", "unlisted", ".org", "/jobs"]),
            "phone number that is on no list": j(["+", "49 30 1234567"]),
            "company that is on no list": j(["Unlisted Trade ", "GmbH"]),
            "person name that is on no list": j(["Frau ", "Max Unlisted"]),
            "task number": j(["see #", "1234"]),
            "long mixed token that is on no list": j(["1aB2cD3eF4", "gH5iJ6kL7mN8"]),
            "label ID": j(["Label", "_", "12"]),
            "GitHub noreply address": j(["12345+someone@users.", "noreply", ".github.com"]),
        }
        for what, value in values.items():
            with self.subTest(what=what):
                self.write("notes.md", f"first line\n{value}\n".encode())
                output = self.assert_refused(f"refused: notes.md: line 2: {what}")
                self.assertNotIn(value, output, "the output holds no found value")

    def test_reader_string_is_refused_in_the_base_install_only(self):
        with open(os.path.join(ROOT, RULES), encoding="utf-8") as f:
            rules = json.load(f)
        self.assertEqual(len(rules["reader_strings"]), 4)
        for reader in rules["reader_strings"]:
            self.write("scripts/reader.py", f"URL = '{reader.upper()}'\n".encode())
            self.assert_refused("scripts/reader.py: reader string of a restricted source")
            os.remove(os.path.join(self.repo, "scripts/reader.py"))
            self.write("optional/restricted-sources/reader.py", f"URL = '{reader}'\n".encode())
            self.assert_clean()
        # One section of the details can be excused. The rest of the file is not.
        section = "## Sources\ntext\n### Five sources\n%s\n## Next\n%s\n"
        for entry in rules["exceptions"]:
            if entry["path"] == "docs/details.md":
                entry["section"] = "Five sources"
        self.write(RULES, json.dumps(rules).encode())
        self.write("docs/details.md", (section % (reader, "text")).encode())
        self.assert_clean()
        self.write("docs/details.md", (section % ("text", reader)).encode())
        self.assert_refused("docs/details.md: reader string of a restricted source")

    def test_exception_with_values_excuses_these_values_only(self):
        with open(os.path.join(ROOT, RULES), encoding="utf-8") as f:
            rules = json.load(f)
        issue, other = "".join(["#", "1234"]), "".join(["#", "4321"])
        for entry in rules["exceptions"]:
            if "values" in entry:
                entry["values"] = [issue]
                path = entry["path"]
        self.write(RULES, json.dumps(rules).encode())
        self.write(path, f"# upstream issue {issue}\n".encode())
        self.assert_clean()
        self.write(path, f"# upstream issue {issue}\n# {other}\n".encode())
        self.assert_refused(f"{path}: line 2: task number")
        self.write("notes.md", f"{issue}\n".encode())
        self.assert_refused("notes.md: line 1: task number")

    def test_licence_alone_is_excused_from_the_search_list(self):
        text = f"Copyright {WORD}\n".encode()
        self.write("LICENSE", text)
        self.assert_clean()
        self.write("docs/LICENSE", text)
        self.assert_refused("docs/LICENSE: " + HIT)

    def test_the_address_of_the_repo_in_the_licence_is_accepted_everywhere(self):
        owner = WORD.replace(" ", "").lower()
        address = f"https://github.com/{owner}/repo"
        self.write("README.md", f"Clone {address} now.\n".encode())
        self.assert_refused("README.md: " + HIT)  # no licence names the address
        self.write("LICENSE", f"Required Notice: Copyright 2026 {WORD} ({address})\n\ntext\n".encode())
        forms = (address, address.upper(), f"{address}.git", f"{address}/issues", f"github.com:{owner}/repo.git", f"({address}).", f"{owner}/repo")
        self.write("docs/notes.md", "\n".join(forms).encode())
        self.assert_clean()
        self.commit("-m", f"The text names {address}")
        self.assert_clean("--commits", "HEAD")
        for more in (WORD, f"https://github.com/{owner}", f"https://github.com/{owner}/other",
                     f"{address}-extra", f"{address}.other", f"{address}.gitx", f"https://example.com/{owner}/repo",
                     f"{owner}/other", f"x-{owner}/repo", "https://evil" f"github.com/{owner}/repo"):
            self.write("docs/notes.md", f"{address} {more}\n".encode())
            self.assert_refused("docs/notes.md: " + HIT)

    def test_name_of_a_company_is_found_as_whole_words_only(self):
        with open(self.planted, "w", encoding="utf-8") as f:
            f.write("string.company\tPlantex\nstring.project\tRed Pump\nstring.name\tPlanted Word\n")
        self.write("notes.md", b"An implantexit, a plan text, a tired pumpkin. The plants extend.\n")
        self.assert_clean()
        for text in ("at Plantex.", "PLANTEX-Gruppe", "plan\u200btex", "cv_Plantex_2026.pdf", "isPlantexJob", "Plantex2", "Plan-\ntex",
                     r"\textbf{Plantex}", r"\cvJobTitle{x} \myOwnMacro{Plantex}", "a red pump", "red_pump", "RedPump", "a/redpump/b", "Red\nPump"):
            self.write("notes.md", (text + "\n").encode())
            self.assert_refused("notes.md: search list, string.")
        with open(self.planted, "a", encoding="utf-8") as f:
            f.write("string.employer\tPlantwerk\n")
        self.write("notes.md", b"xplantwerke\n")
        self.assert_refused("notes.md: search list, string.employer")
        self.write("notes.md", b"xxplantedwordxx\n")  # the name of the owner is found inside a word too
        self.assert_refused("notes.md: " + HIT)

    def test_without_the_setting_the_list_is_skipped_and_the_scan_says_so(self):
        self.git("config", "--unset", "afmaj.searchlist")
        self.write("notes.md", b"A line with Planted Word in it.\n")
        code, output = self.scan()
        self.assertEqual(code, 0, output)
        self.assertIn("scan with the private search list is skipped", output)
        self.write("notes.md", "".join(["someone", "@", "unlisted", ".org\n"]).encode())
        self.assert_refused("notes.md: line 1: email that is on no list")

    def test_list_that_cannot_be_read_refuses(self):
        self.git("config", "afmaj.searchlist", os.path.join(self.home, "no-such-file"))
        code, output = self.scan()
        self.assertNotEqual(code, 0)
        self.assertNotIn("no-such-file", output, "the output holds no path of the list")

    def test_commit_as_argument_scans_the_tree_of_that_commit(self):
        self.write("notes.md", b"A line with Planted Word in it.\n")
        self.git("add", "-A")
        self.assertEqual(self.git("commit", "-q", "-m", "a change").returncode, 0)
        self.git("rm", "-q", "-f", "notes.md")
        self.assert_clean()
        code, output = self.scan("HEAD")
        self.assertNotEqual(code, 0)
        self.assertIn(f"refused: notes.md: {HIT}", output)


if __name__ == "__main__":
    unittest.main()
