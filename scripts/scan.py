#!/usr/bin/env python3
"""The scan of the gate. It reads git objects as bytes, never the working folder.

It scans file content, file names, PDF text, PDF data, zip content and symlink
targets, and the data of each commit.

    scan.py                  the git index (before a commit)
    scan.py COMMIT           the files of that commit
    scan.py --message FILE   the message, the author, the committer and the branch
                             name of the commit that git is making
    scan.py --commits REV..  each commit that `git rev-list REV..` names: its files,
                             so also a file that a later commit deleted, its message,
                             author and committer. Then each branch name and tag name
                             of the repo, and the tagger and the text of each tag.

Three kinds of check:
- The private search list, when the local git setting names it. A string is
  compared after folding: case, spaces, punctuation, accents and LaTeX commands
  are removed. A fact and a short string are compared as whole words. The name of a
  company, an organisation, a project or another account counts only when it starts and ends
  where a word starts and ends, so it is not found inside another word. A number
  is compared as digits: a letter between two digits ends it, a space, a sign or a
  line end does not. An entry with a kind that starts with "generic." is skipped:
  the builder of the list marks a generic word so, and the owner reads these marks.
- The reader strings of the restricted sources. They are in the exception list.
- Patterns: each email, phone number, domain, company and person name must be in
  the file of invented values or in the list of public names. A task number, a
  label ID, a GitHub noreply address and a long mixed token are refused.

The file LICENSE names the owner of the repo, so the exception list excuses it from the
check with the private search list. No other file is excused from that check. The address of
the repo is public: the scan reads it from the first line of LICENSE and accepts it in each
file, file name and commit message. The name of the owner in any other place is refused.

Limits: a company is found by its legal form and a person name by a title before
it. Any other name is found only when the search list holds it.

The output never holds a value of a list or a found value. A finding names the
file, the line when it is known, and the kind. So a file name that holds a value
is printed as the name of the file.
"""
import io
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
import zlib

SETTING = "afmaj.searchlist"  # local git setting: the file of the private search list
INVENTED = "examples/invented-values.json"
PUBLIC = "scripts/public-names.json"
LICENCE = "LICENSE"
RULES = "scripts/scan-exceptions.json"
MAX_MEMBER = 64 * 1024 * 1024  # bytes of one unpacked zip member or PDF stream
MAX_DEPTH = 3  # a zip in a zip in a zip

TLDS = "com|org|net|de|eu|io|ai|at|ch|uk|fr|nl|edu|gov|dev|example|invalid|test"
EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
DOMAIN = re.compile(r"(?<![\w@.-])(?:[a-z0-9-]+\.)+(?:%s)(?![\w@-])" % TLDS, re.I)
PHONE = re.compile(r"(?<![\w+])(?:\+|00)[1-9][\d ()/.-]{6,}\d"
                   r"|(?<![\w.+-])0[1-9]\d{1,4}[ /-]\d[\d /-]{4,}\d")
COMPANY = re.compile(r"((?:[A-ZÄÖÜ][\w&-]*[ \t]+){1,3})(GmbH|AG|KG|SE|UG|OHG|GbR|Inc|Ltd|LLC|PLC)\b")
PERSON = re.compile(r"\b(?:Herrn?|Frau|Mrs?|Ms|Dr|Prof)\.?[ \t]+([A-ZÄÖÜ][\w-]+(?: [A-ZÄÖÜ][\w-]+){0,2})")
TASK = re.compile(r"(?<![\w&])#\d{2,}\b|\b(?:card|task|ticket|issue|PR)[ \t]+#?\d{2,}\b", re.I)
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,}")
LABEL = re.compile(r"\bLabel_\d+\b")
DATE = re.compile(r" \d+ [+-]\d{4}$")  # the time at the end of an author, committer or tagger line
LINKS = ("tree", "parent", "object", "type")  # lines of a commit or tag that hold only an object ID
HEAD = {"author": "author", "committer": "committer", "tagger": "tagger", "tag": "tag name"}
NOREPLY = re.compile(r"noreply[.]github[.]com", re.I)
LATEX = re.compile(r"\\(?:hspace|vspace|kern|hskip|vskip)\*?\s*(?:\{[^}]*\}|-?[\d.]+\s*[a-z]{2})?"
                   r"|\\[a-zA-Z]+\*?|\\.", re.S)
CAMEL = re.compile(r"(?<=[a-zäöüß])(?=[A-ZÄÖÜ])")
# Names that many other people use too. Inside another word such a name is no trace of the owner.
# The name of a person, an employer or a school of the owner is found inside a word too.
WHOLE = ("string.company", "string.project", "string.organisation", "string.github-account-in-text")
WHAT = {
    "email": "email that is on no list",
    "domain": "domain that is on no list",
    "phone": "phone number that is on no list",
    "company": "company that is on no list",
    "person": "person name that is on no list",
    "task": "task number",
    "token": "long mixed token that is on no list",
    "label": "label ID",
    "noreply": "GitHub noreply address",
}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True)


def plain(text, case=str.casefold):
    """Lower case, with no LaTeX command and no accent."""
    text = LATEX.sub(lambda m: "" if m.group()[1:2] in "\"'`^~=" else " ", text)
    text = unicodedata.normalize("NFKD", case(text))
    return "".join(c for c in text if not unicodedata.combining(c))


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def edges(text):
    """The folded text, and the places in it where a word starts or ends, also inside "oneName" and "name2"."""
    parts = re.findall(r"[^\W\d_]+|\d+", CAMEL.sub(" ", plain(text, str)))
    folded, places = [], {0}
    size = 0
    for part in map(str.casefold, parts):
        folded.append(part)
        size += len(part)
        places.add(size)
    return "".join(folded), places


def whole(key, folded, places):
    """True when the key is in the folded text and starts and ends at the edge of a word."""
    start = folded.find(key)
    while start >= 0:
        if start in places and start + len(key) in places:
            return True
        start = folded.find(key, start + 1)
    return False


def words(text):
    return " " + " ".join(re.findall(r"[^\W_]+", plain(text))) + " "


def digits(text):
    return re.sub(r"\D", "", text)


def decode(data):
    data = data.replace(b"\0", b"")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def strings(node):
    """Each string value of a JSON tree."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from strings(value)


def search_entries(text):
    """The search list as (kind, form, key). The form says how the key is compared."""
    entries = set()
    for line in text.splitlines():
        if line.startswith(("#", "generic.")) or "\t" not in line:
            continue
        kind, value = line.split("\t", 1)
        value = value.strip()
        number = digits(value)
        if len(number) >= 7 and re.fullmatch(r"[+\d][\d ()/.-]*", value):
            key = number.lstrip("0")
            if value.startswith(("+", "00")) and len(key) >= 10:
                key = key[3:]  # without the country code: the national form is found too
            entries.add((kind, "digits", key))
        elif kind.startswith("fact.") or len(fold(value)) < 5:
            if words(value).strip():
                entries.add((kind, "words", words(value)))
        else:
            entries.add((kind, "whole" if kind in WHOLE else "fold", fold(value)))
    return entries


def repo_address(licence):
    """The pattern of the public address of the repo, from the first line of the licence, or None."""
    found = re.match(r"Required Notice: [^\n]*\(https://([^/\s]+)/([^\s)]+)\)", licence)
    # Also the form of git with a colon, and the short form owner/repo. A longer name is another address.
    return found and re.compile(rf"(?:(?<![\w.-]){re.escape(found[1])}[:/]|(?<![\w./:@-])){re.escape(found[2])}(?:\.git)?(?![\w-]|\.\w)", re.I)


class Scan:
    def __init__(self, invented, public, rules, search, address=None):
        self.address = address
        self.search = search
        self.readers = [fold(value) for value in rules["reader_strings"]]
        self.exceptions = rules["exceptions"]
        raw = set(strings(invented))
        for entry in public["names"]:
            raw.update([entry["name"], *entry["values"]])
        joined = "\n".join(sorted(raw))
        self.raw = raw
        self.folded = {fold(value) for value in raw}
        self.words = {fold(word) for value in raw for word in value.split()}
        self.emails = {m.group().lower() for m in EMAIL.finditer(joined)}
        self.domains = {m.group().lower() for m in DOMAIN.finditer(joined)}
        self.domains.update(m.group(1).lower() for m in EMAIL.finditer(joined))
        self.suffixes = tuple(value.lower() for value in raw if value.startswith("."))
        self.phones = {digits(m.group()).lstrip("0") for m in PHONE.finditer(joined)}
        self.findings = {}  # in the order of the scan, each one time
        self.seen = set()  # (path, mode, blob): a file that many commits hold is scanned one time

    def refuse(self, label, what):
        self.findings[f"refused: {label}: {what}"] = True

    def excused(self, path, check, value=None):
        if path == RULES and any(value in entry.get("values", ()) for entry in self.exceptions):
            return True  # the exception list may hold the values that it excuses
        for entry in self.exceptions:
            where = entry.get("path")
            if not where or check not in entry["checks"] or "section" in entry:
                continue
            if path == where or (where.endswith("/") and path.startswith(where)):
                if "values" not in entry or value in entry["values"]:
                    return True
        return False

    def without_excused_sections(self, path, text):
        """The text of a Markdown file without the sections that the reader check excuses."""
        for entry in self.exceptions:
            if entry.get("path") != path or not entry.get("section") or "reader" not in entry["checks"]:
                continue
            kept, level = [], 0
            for line in text.splitlines():
                heading = re.match(r"(#+)\s+(.*?)\s*$", line)
                if heading:
                    if level and len(heading.group(1)) <= level:
                        level = 0
                    if heading.group(2) == entry["section"]:
                        level = len(heading.group(1))
                if not level:
                    kept.append(line)
            text = "\n".join(kept)
        return text

    def domain_ok(self, domain):
        domain = domain.lower()
        return domain in self.domains or domain.endswith(self.suffixes)

    def company_ok(self, match):
        names = match.group(1).split()
        for start in range(len(names)):
            name = fold("".join(names[start:]))
            if name in self.folded or name + fold(match.group(2)) in self.folded:
                return True
        return False

    def token_ok(self, path, token):
        mixed = re.search(r"\d", token) and (
            (re.search(r"[a-z]", token) and re.search(r"[A-Z]", token))
            or re.fullmatch(r"(?=.*[a-fA-F])[0-9a-fA-F]{32,}", token))
        # A lock file with hashes is on the list of public names by its file name.
        return not mixed or token in self.raw or path in self.raw

    def patterns(self, path, text):
        """Each (check, match) of a pattern that no list permits."""
        for m in EMAIL.finditer(text):
            if m.group().lower() not in self.emails and not self.domain_ok(m.group(1)):
                yield "email", m
        for m in DOMAIN.finditer(text):
            if not self.domain_ok(m.group()):
                yield "domain", m
        for m in PHONE.finditer(text):
            number = digits(m.group()).lstrip("0")
            if not any(phone.endswith(number) for phone in self.phones):
                yield "phone", m
        for m in COMPANY.finditer(text):
            if not self.company_ok(m):
                yield "company", m
        for m in PERSON.finditer(text):
            if any(fold(name) not in self.words for name in m.group(1).split()):
                yield "person", m
        for m in TOKEN.finditer(text):
            if not self.token_ok(path, m.group()):
                yield "token", m
        for check, pattern in (("task", TASK), ("label", LABEL), ("noreply", NOREPLY)):
            for m in pattern.finditer(text):
                yield check, m

    def text(self, label, path, text, lines=True):
        """All checks on one text. The path is the tracked file, for the exception list."""
        # A number is searched in the folded text: spaces, punctuation and line ends between
        # its digits are removed, and a letter between two digits ends it. So the digits of
        # two code constants do not join to a number of the list.
        listed = self.address.sub(" ", text) if self.address else text
        forms = {"fold": fold(listed), "whole": fold(listed), "words": words(listed), "digits": fold(listed)}
        marked = None
        for kind, form, key in () if self.excused(path, "search list") else sorted(self.search):
            if key not in forms[form]:
                continue
            if form == "whole":
                marked = marked or edges(listed)
                if not whole(key, *marked):
                    continue
            self.refuse(label, f"search list, {kind}")
        if not self.excused(path, "reader"):
            folded = fold(self.without_excused_sections(path, text))
            if any(reader in folded for reader in self.readers):
                self.refuse(label, "reader string of a restricted source")
        for check, m in self.patterns(path, text):
            value = "#" + digits(m.group()) if check == "task" else m.group()
            if fold(value) in self.readers:
                continue  # a reader string that is a host name: the reader check above decides
            if not self.excused(path, check, value):
                line = f"line {text.count(chr(10), 0, m.start()) + 1}: " if lines else ""
                self.refuse(label, line + WHAT[check])

    def pdf(self, label, path, data):
        streams = []
        for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
            try:
                streams.append(zlib.decompressobj().decompress(m.group(1), MAX_MEMBER))
            except zlib.error:
                pass  # not compressed with Flate, such as an image
        opened = b"\n".join(streams)
        hexes = re.findall(rb"<((?:[0-9A-Fa-f]{2}\s*){4,})>", data + opened)
        self.text(f"{label} (PDF data)", path,
                  decode(opened + b"\n" + b"".join(bytes.fromhex(h.decode()) for h in hexes)))
        # The strings of the page, joined: a word that the PDF splits for kerning is whole again.
        shown = b"".join(re.findall(rb"\(((?:\\.|[^\\()])*)\)", data + opened))
        self.text(f"{label} (PDF text)", path, decode(shown), lines=False)
        if not shutil.which("pdftotext"):
            self.refuse(label, "PDF text is not fully read: pdftotext is not installed")
            return
        try:
            result = subprocess.run(["pdftotext", "-", "-"], input=data, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            result = None
        if result is None or result.returncode:
            self.refuse(label, "PDF text cannot be read")
        else:
            self.text(f"{label} (PDF text)", path, decode(result.stdout), lines=False)

    def zip(self, label, path, data, depth):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as pack:
                for member in pack.infolist():
                    inner = f"{label}!{member.filename}"
                    self.text(f"{inner} (file name)", path, member.filename, lines=False)
                    if member.is_dir():
                        continue
                    if depth >= MAX_DEPTH or member.file_size > MAX_MEMBER:
                        self.refuse(inner, "zip content is too deep or too large to scan")
                    else:
                        self.content(inner, path, pack.read(member), depth + 1)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, zlib.error):
            self.refuse(label, "zip content cannot be read")

    def content(self, label, path, data, depth=0):
        is_pdf = b"%PDF-" in data[:1024]
        is_zip = zipfile.is_zipfile(io.BytesIO(data))
        if b"\0" in data and not is_pdf and not is_zip:
            self.refuse(label, "NUL byte in a text file")
        self.text(label, path, decode(data))  # the plain bytes, of each file type
        if is_pdf:
            self.pdf(label, path, data)
        if is_zip:
            self.zip(label, path, data, depth)


    def tree(self, tree, prefix=""):
        """Each file of one tree: its name and its content."""
        files = git("ls-tree", "-r", "-z", tree)
        if not tree or files.returncode:
            sys.exit("scan: cannot read the files to scan, refused")
        for entry in filter(None, files.stdout.split(b"\0")):
            meta, path = entry.split(b"\t", 1)
            mode, _, sha = meta.decode().split()
            path = path.decode(errors="replace")
            if (path, mode, sha) in self.seen:
                continue
            self.seen.add((path, mode, sha))
            label = prefix + path
            self.text(f"{label} (file name)", path, path, lines=False)
            if mode == "160000":
                continue  # a nested repo entry has no content here; the file check refuses it
            blob = git("cat-file", "blob", sha)
            if blob.returncode:
                self.refuse(label, "cannot be read")
            elif mode == "120000":
                self.text(f"{label} (symlink target)", path, decode(blob.stdout), lines=False)
            else:
                self.content(label, path, blob.stdout)

    def data(self, label, sha, text_name):
        """The data of one commit or one tag: each line of its head, then its text."""
        raw = git("cat-file", "-p", sha)
        if raw.returncode:
            self.refuse(label, "cannot be read")
            return
        head, _, text = decode(raw.stdout).partition("\n\n")
        for line in head.splitlines():
            name, _, value = line.partition(" ")
            if name in HEAD:
                self.text(f"{label} ({HEAD[name]})", "", DATE.sub("", value), lines=False)
            elif name not in LINKS:  # any other line, with its name: the label never holds the name
                self.text(f"{label} (data)", "", line, lines=False)
        self.text(f"{label} ({text_name})", "", text)

    def refs(self):
        """Each branch name and tag name of the repo, and the data of each tag."""
        listed = git("for-each-ref", "--format=%(objectname) %(objecttype) %(refname)")
        if listed.returncode:
            self.refuse("branch names and tag names", "cannot be read")
        for line in decode(listed.stdout).splitlines():
            sha, kind, ref = line.split(" ", 2)
            what = "tag" if ref.startswith("refs/tags/") else "branch"
            # The label names the commit, never the name itself: the name can hold a value.
            self.text(f"{what} name at {sha[:7]}", "", ref.split("/", 2)[-1], lines=False)
            if kind == "tag":
                self.data(f"tag {sha[:7]}", sha, "tag text")

    def before_commit(self, message_file):
        """The data of the commit that git is making. The commit-msg hook calls this."""
        with open(message_file, "rb") as f:
            self.text("commit message", "", decode(f.read()))
        for who in ("author", "committer"):
            ident = git("var", f"GIT_{who.upper()}_IDENT")
            if ident.returncode:
                self.refuse(who, "cannot be read")
            else:
                self.text(who, "", DATE.sub("", decode(ident.stdout).strip()), lines=False)
        branch = git("symbolic-ref", "-q", "--short", "HEAD")
        if not branch.returncode:
            self.text("branch name", "", decode(branch.stdout).strip(), lines=False)


def main():
    args = sys.argv[1:]
    mode = args[0] if args and args[0] in ("--message", "--commits") else ""
    commits = []
    if mode == "--commits":
        listed = git("rev-list", *args[1:])
        if listed.returncode:
            sys.exit("scan: cannot read the commits to scan, refused")
        commits = listed.stdout.decode().split()
    # The lists come from the newest commit of the scan, or from the git index.
    tree = (commits[0] if commits else args[0] if args and not mode
            else git("write-tree").stdout.decode().strip())
    if not tree:
        sys.exit("scan: cannot read the files to scan, refused")
    lists = []
    for path in (INVENTED, PUBLIC, RULES):
        try:
            lists.append(json.loads(git("show", f"{tree}:{path}").stdout))
        except ValueError:
            sys.exit(f"scan: cannot read {path}, refused")
    search = set()
    setting = git("config", "--local", "--get", SETTING)
    if setting.returncode:
        print(f"note: the scan with the private search list is skipped: no local git setting"
              f" {SETTING} names the list.", file=sys.stderr)
    else:
        try:
            with open(setting.stdout.decode().strip(), "rb") as f:
                search = search_entries(f.read().decode("utf-8", "replace"))
        except OSError:
            search = set()
        if not search:
            sys.exit(f"scan: the search list that {SETTING} names cannot be read or is empty, refused")
    scan = Scan(*lists, search, repo_address(decode(git("show", f"{tree}:{LICENCE}").stdout)))
    if mode == "--message":
        scan.before_commit(args[1])
    elif mode == "--commits":
        for sha in commits:
            scan.data(f"commit {sha[:7]}", sha, "message")
            scan.tree(sha, f"commit {sha[:7]}: ")
        scan.refs()
    else:
        scan.tree(tree)
    for finding in scan.findings:
        print(finding, file=sys.stderr)
    if scan.findings:
        sys.exit(f"scan: {len(scan.findings)} finding(s). A value must be in {INVENTED} or in {PUBLIC}."
                 f" The exception list is {RULES}.")


if __name__ == "__main__":
    main()
