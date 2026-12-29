#!/usr/bin/env python3
"""The checks of one application that a script can make: the files, the PDF, the counts, the phrases, the numbers.

    verify_application.py FOLDER            FOLDER is the folder of one application, below the applications folder
    verify_application.py FOLDER --draft    the same checks for the writer, before the documents are finished. This
                                            run is no check round

The limits come from the first region pack of the profile, never from this file. Each line of the output
is one result:

    passed:  the check found no problem
    FAILED:  the application is not ready, with the reason
    CHECK:   a script cannot decide this: the verifier reads the place and decides

The checks:
- files: the ad (ad.md), the CV (cv.tex) and the letter (cover-letter.tex) are in the folder;
- compile: scripts/latex_build.py makes each PDF, with its checks of the page limit, the fonts and the text;
- paper: each page of each PDF has the paper size of the region;
- sections: the CV loads each section file of the folder of the application: the order of the region names
  it, or the CV has a line \\input for it. A file that the CV does not load is not in the PDF;
- letter: the text between the two marks of the template has the count of paragraphs and of words of the
  rule letter_counts of the region. A region with no such values has no such check. No word of the
  template in capital letters is left. The line of a letter that passed gives both counts;
- fit: for a letter of four paragraphs. The second paragraph holds 2 or more numbers that are no year: it
  names 2 or 3 results, each with its number. Each paragraph has the count of sentences that the template
  gives: 2 to 3, 3 to 4, 2 to 3, 1 to 2. Each problem is a CHECK: a person can have fewer numbers, and a
  short form with a dot counts as the end of a sentence;
- first words: two sentences of the letter that start with the same word are a CHECK;
- tagline: the line below the name. The CV and the letter of one application show the same line: both give
  the same line with \\cvtagline, or both give none and show the default line of the profile. A line of the
  application is a CHECK: it is good only when each role and each title in it is a fact of the user;
- headline: the line below the name holds no word of the list headline_avoid of the region: a short form of a
  job title that has two meanings there;
- forbidden words: the letter and the CV hold no word of the list FORBIDDEN of this file. A reader takes such a
  word as a sign of text that a machine wrote;
- own words: the letter and the CV hold no word of the list "Avoid" of the words file of the personal folder
  (words.md): the user writes that list;
- skills: the skills section has no more lines, and a line has no more skills, than the two values of the rule
  skills of the region. A skill is a part between two commas or semicolons;
- language: the language that LaTeX uses for the date and the hyphenation of the CV and of the letter is the
  language of its text. A text whose language the word lists of regions/ do not know is a CHECK;
- last line: when the region names a last line of a CV (cv_closing_line), the CV has the command that prints it;
- style: the CV and the letter load the same style file;
- last page: a last page of the CV with 3 lines of text or fewer is a CHECK: a line can stand alone there;
- tailored sections: the application has its own summary, and its own experience when the personal folder has
  one. No own copy of the skills or of the differentiators is a CHECK;
- percent: no line of the letter or of a tailored section has a percent sign after a number with no backslash;
- linking words: no document holds a word of the list LINKING of this file;
- move: no document holds a phrase of the list move_phrases of the region: an offer to move always fails;
- employments: the headings of the jobs of the tailored experience have the order of the master, and each
  one is a heading of the master. A heading of the master that is not there is a CHECK: a job was removed;
- wording: half of the list lines of the tailored experience or fewer are a line of the master, word for word or
  with one changed, added or removed word (a line of 4 words or more).
  A CV with more such lines is a copy of the master, not a CV that is written for the ad. The line of a
  CV that passed gives both counts;
- origins: the work file lines.md of the application is a table with two columns: a list line of the tailored
  experience, and the fact that it comes from. The fact is a line of the sections or a row of the facts file of
  the personal folder, word for word; two facts in one cell stand with // between them, with a space on each side
  of it, so a web address stays whole. A line that is a line of the master word for word needs no row. A line
  with no row fails, a fact that the personal folder does not hold fails, and a number of a line that its fact
  does not hold fails: the size of a team is the number of its fact;
- phrases: the letter and the CV hold no phrase of the lists avoid_phrases and gap_phrases of the region.
  A phrase of offer_phrases is a CHECK: it is good only when the ad asks for that statement;
- numbers: each number in digits of the letter and of the tailored text is in the sections of the personal folder,
  in the facts file or in the ad. A number that is in none of them reads as invented. A number that is
  written as a word is not seen;
- years: each year of the experience section of the personal folder is in the tailored one. A missing
  year is a CHECK: an employment was removed, and the user must have said yes to that;
- items: each list line of the tailored experience has a bold part: the action at its start, and its result;
- main results: the tailored experience has as many lines with the tag ALWAYS INCLUDE as the experience of
  the personal folder. The tag is a comment line above the line of the main result of a job.

Exit 0: no line with FAILED. Exit 1: one or more. Exit 2: the call is wrong.
Each run with no --draft adds one line to the file checks.jsonl of the application: the time, the count of the
lines with FAILED and a mark of the text of the documents. changed(folder) compares that mark with the text of now. The count of its lines is the count of the check rounds of the application (rounds(folder)).
The script changes no other file but the two PDF files, and it prints no text of a document but the phrase,
the number or the year that it found.
"""
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402
import setup_computer  # noqa: E402
import setup_start  # noqa: E402

AD, CV, LETTER = "ad.md", "cv.tex", "cover-letter.tex"
LINES = "lines.md"  # the work file of an application: the fact of each line of the tailored experience
ROUNDS = "checks.jsonl"  # one line for each run of this check on the application
START, END = "%% letter text starts", "%% letter text ends"  # the marks of latex/cover-letter.tex
SIZES = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}  # in points, as pdfinfo prints them
LAYOUT = re.compile(r"\\(?:documentclass|usepackage|vspace|hspace|setlength|begin|end|input)\*?"
                    r"(?:\[[^\]]*\])?(?:\{[^{}]*\})*|\\\\(?:\[[^\]]*\])?")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
INPUT = re.compile(r"\\input\s*\{\s*(?:sections/)?([^{}/\s]+?)(?:\.tex)?\s*\}")
SIZE = re.compile(r"Page\s+\d+\s+size:\s+([\d.]+) x ([\d.]+) pts")
SENTENCES = ((2, 3), (3, 4), (2, 3), (1, 2))  # the sentences of the four paragraphs of latex/cover-letter.tex
MAIN = re.compile(r"(?m)^\s*% ALWAYS INCLUDE\s*$")  # the tag of the main result of a job (scripts/setup_cv.py)
TAGLINE = re.compile(r"\\cvtagline\s*\{((?:[^{}]|\{[^{}]*\})*)\}")  # the command of latex/cvstyle.sty
COMMENT = re.compile(r"(?m)(?<!\\)%.*$")
TONGUE = re.compile(r"\\(?:(?:re)?newcommand\*?\s*\{?|def\s*)\\documentlanguage\}?\s*\{([^{}]*)\}")
# Other names of babel for a language of scripts/dependencies.json: a form of a country, or an older name.
VARIANTS = {"german": "ngerman", "austrian": "ngerman", "naustrian": "ngerman", "swissgerman": "ngerman",
            "nswissgerman": "ngerman", "british": "english", "ukenglish": "english", "american": "english",
            "usenglish": "english", "canadian": "english", "australian": "english", "newzealand": "english",
            "brazilian": "portuguese", "brazil": "portuguese", "portuges": "portuguese"}
STYLE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{(cvstyle\w*)\}")
ROLE = re.compile(r"\\cvrole\s*((?:\{(?:[^{}]|\{[^{}]*\})*\}\s*){3})")  # the heading of a job (latex/cvstyle.sty)
PERCENT = re.compile(r"(?m)^[^%\n]*\d ?%")  # in a text with no \%: a number, then the sign that starts a comment
LINKING = ("furthermore", "additionally", "moreover")  # a sentence that starts with one reads as made by a machine
FEW = 3  # a last page of the CV with this count of lines or fewer is a question
# Words that a reader takes as a sign of text that a machine wrote. No document holds one.
FORBIDDEN = ("passionate", "synergy", "dynamic", "proactive", "unwavering", "instrumental", "seamlessly", "robust",
             "spearheading", "leveraged", "game-changer", "cutting-edge", "groundbreaking", "transformative",
             "unprecedented", "thrilled", "excited", "honored", "delighted", "humbled")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def plain(tex):
    """The text of a .tex file that a reader sees: no comment, no layout command, no command name."""
    text = re.sub(r"(?m)(?<!\\)%.*$", "", tex)
    text = LAYOUT.sub(" ", text)
    return re.sub(r"\\[A-Za-z]+\*?|[{}]", " ", text)


def words(text):
    return re.findall(r"[^\W_][\w'’.,-]*", text)  # a number is a word too


def fold(text):
    return " ".join(text.casefold().split())


def region(pack, field, default):
    try:
        return settings.get(".".join(("region", pack, field)))
    except settings.SettingsError:
        return default


def numbers(pack, topic):
    """The numbers of a rule of the region, and one problem for each value that is no whole number. Such a
    value is left out: a file that was written by hand ends no check with an error of the program."""
    rule = region(pack, f"rules.{topic}", {})
    values = rule.get("values", {}) if isinstance(rule, dict) else {}
    if not isinstance(values, dict):
        return {}, [f"the values of the rule {topic} of the region have a wrong form: write each one as a name with "
                    "one number in digits into the region file of the pack"]
    wrong = sorted(name for name, value in values.items() if not re.fullmatch(r"[0-9]{1,6}", str(value)))
    return ({name: value for name, value in values.items() if name not in wrong},
            [f"the value {name} of the rule {topic} of the region is no whole number: write one number in digits "
             "into the region file of the pack" for name in wrong])


def avoided():
    """The words that the user avoids: the list lines below the heading "## Avoid" of the words file."""
    try:
        text = read(settings.path("words"))
    except OSError:
        return []
    part = re.split(r"(?m)^## ", text.partition("\n## Avoid")[2])[0]
    return [line[2:].strip() for line in part.splitlines() if line.startswith("- ") and line[2:].strip()]


def placeholders():
    """The words in capital letters that the template of the letter holds in place of a text."""
    lines = plain(read(os.path.join(latex_build.LATEX, LETTER))).splitlines()
    return [line.strip() for line in lines if re.fullmatch(r"\s*[A-Z][A-Z ]+", line)]


def letter_text(tex):
    """The text between the two marks, or None when a mark is missing."""
    if tex.count(START) != 1 or tex.count(END) != 1 or tex.index(START) > tex.index(END):
        return None
    return plain(tex[tex.index(START) + len(START):tex.index(END)])


def check_letter(tex, counts):
    """The problems of the counts of the letter. With no problem: the counts, as a text."""
    body = letter_text(tex)
    if body is None:
        return [f"the letter has not the two marks of the template, each one time: '{START}' and '{END}'"]
    paragraphs = [block for block in re.split(r"\n\s*\n", body) if words(block)]
    count = len(words(body))
    left = set(placeholders()) & {line.strip() for line in plain(tex).splitlines()}
    problems = [f"a word of the template is left in the letter: {word}" for word in sorted(left)]
    if "paragraphs" in counts and len(paragraphs) != int(counts["paragraphs"]):
        problems.append(f"the letter has {len(paragraphs)} paragraphs, the region gives {counts['paragraphs']}")
    if "words_min" in counts and count < int(counts["words_min"]):
        problems.append(f"the letter has {count} words, the region gives {counts['words_min']} or more")
    if "words_max" in counts and count > int(counts["words_max"]):
        problems.append(f"the letter has {count} words, the region gives {counts['words_max']} or fewer: cut text")
    return problems or f"{len(paragraphs)} paragraphs, {count} words"


def check_fit(tex):
    """The questions about the four paragraphs of the template: the results with a number in the second one,
    and the count of sentences of each. A letter with another count of paragraphs has no such question."""
    paragraphs = [block for block in re.split(r"\n\s*\n", letter_text(tex) or "") if words(block)]
    if len(paragraphs) != len(SENTENCES):
        return []
    numbers = [number for number in NUMBER.findall(paragraphs[1]) if not YEAR.fullmatch(number)]
    found = [] if len(numbers) >= 2 else [
        f"paragraph 2 holds {len(numbers)} number(s) that are no year, and the rule is 2 or 3 results, each with its "
        "number: good only when the facts hold no other number that fits the ad"]
    for place, (text, (low, high)) in enumerate(zip(paragraphs, SENTENCES), 1):
        count = len(re.findall(r"[.!?](?=\s+[^\W\d_a-zäöüß]|\s*$)", text.strip()))
        if not low <= count <= high:
            found.append(f"paragraph {place} has {count} sentences, and the template gives {low} to {high}: good only "
                         "when a short form with a dot made the count wrong")
    return found


def check_starts(tex):
    """The questions about sentences of the letter that start with the same word."""
    blocks = [plain(block) for block in re.split(r"\n\s*\n", letter_text(tex) or "")]
    starts = [words(part)[0].casefold() for block in blocks
              for part in re.split(r"(?<=[.!?])\s+(?=[^\W\d_a-zäöüß])", block.strip()) if words(part)]
    return [f"{starts.count(word)} sentences of the letter start with the word \"{word}\": good only when a short form "
            "with a dot made the count wrong" for word in dict.fromkeys(starts) if starts.count(word) > 1]


def own_line(tex):
    """The line below the name that the file gives for this application. None: the file gives no line."""
    lines = TAGLINE.findall(re.sub(r"(?m)(?<!\\)%.*$", "", tex))
    return " ".join(lines[-1].split()) if lines else None


def check_tagline(cv, letter):
    """The result of the line below the name as (mark, text)."""
    line = own_line(cv)
    if line != own_line(letter):
        return "FAILED", ("the CV and the letter show different lines below the name: write the same line with "
                          "\\cvtagline in both files, or in none of them")
    if line is None:
        return "passed", "the default line of the profile"
    return "CHECK", "the application has its own line below the name: good only when each role and each title in it is a fact of the user"


def check_language(documents, pack):
    """The results of the language of each document as (mark, text). documents: {file: (its .tex text, the text of
    the reader)}. The date and the hyphenation of a document have the language of its line \\documentlanguage, or
    that of the region."""
    results = []
    for name, (tex, text) in documents.items():
        used = (TONGUE.findall(COMMENT.sub("", tex)) or [latex_build.language_of(pack)])[-1].strip()
        spoken = setup_start.language(text)
        babel = (setup_computer.language(spoken) or {}).get("babel") if spoken else None
        if not babel:
            results.append(("CHECK", f"language: no word list names the language of the text of {name}: good only when its "
                                     f"text is in the language of its date and hyphenation: {used}"))
        elif VARIANTS.get(used.lower(), used.lower()) != babel:
            results.append(("FAILED", f"language: the text of {name} is in {spoken}, and its date and hyphenation are in "
                                      f"{used}: write the line \\newcommand{{\\documentlanguage}}{{{babel}}} before the line "
                                      "that loads the style"))
    return results or [("passed", "language")]


def found(phrases, text):
    """Each phrase of the list that the text holds, as whole words."""
    text = fold(text)
    return [phrase for phrase in phrases if re.search(rf"(?<!\w){re.escape(fold(phrase))}(?!\w)", text)]


def check_skills(tex, limits):
    """The problems of a skills section against the two limits of the rule skills of the region. A skill is a
    part between two commas or semicolons. A label before a colon and a part in brackets are no skills."""
    items = [plain(item) for item in re.split(r"\\item\b", COMMENT.sub("", tex))[1:]]
    problems = []
    if "lines" in limits and len(items) > int(limits["lines"]):
        problems.append(f"the skills section has {len(items)} lines, the region gives {limits['lines']} or fewer")
    for place, item in enumerate(items, 1):
        count = sum(bool(part.strip()) for part in re.split(r"[,;]", re.sub(r"\([^()]*\)", "", item).split(":", 1)[-1]))
        if "skills_in_a_line" in limits and count > int(limits["skills_in_a_line"]):
            problems.append(f"line {place} of the skills section has {count} skills, the region gives "
                            f"{limits['skills_in_a_line']} or fewer")
    return problems


def headings(tex):
    """The heading of each job of an experience file, in its order: the title, the employer and the dates."""
    return [" ".join(found.split()) for found in ROLE.findall(COMMENT.sub("", tex))]


def check_jobs(master, own):
    """(problems, questions) of the headings of the jobs of the tailored experience against the master."""
    base, mine = headings(master), headings(own)
    gone = sum(heading not in mine for heading in base)
    places = [base.index(heading) for heading in mine if heading in base]
    more = len(mine) - len(places)
    return ((["the jobs of the tailored experience have another order than in the master: the newest job is first"]
             if places != sorted(places) else []) +
            ([f"{more} heading(s) of a job of the tailored experience are no heading of the master: a title, an employer "
              "or dates were changed, or a job was added"] if more else []),
            [f"{gone} heading(s) of a job of the master are not in the tailored experience with the same title, employer "
             "and dates: good only when the user said yes to the removal of that job"] if gone else [])


def one_word(first, second):
    """True for two lines of 4 words or more that differ in one word: a changed, an added or a removed one."""
    first, second = sorted((first.split(), second.split()), key=len)
    if len(first) < 4 or len(second) - len(first) > 1:
        return False
    start = next((n for n, (a, b) in enumerate(zip(first, second)) if a != b), len(first))
    return first[start:] == second[start + 1:] or first[start + 1:] == second[start + 1:]


def same_lines(master, own):
    """(same, all): the list lines of the tailored text, and how many of them are a line of the master, word for
    word or with one changed word. The case, the spaces and the bold marks do not count."""
    def items(tex):
        return [fold(plain(item.split("\\end{")[0])) for item in re.split(r"\\item\b", COMMENT.sub("", tex))[1:]]
    base, mine = set(items(master)), items(own)
    return sum(item in base or any(one_word(item, line) for line in base) for item in mine), len(mine)


def key(text):
    """The letters and the digits of a text: two texts with the same key are the same word for word."""
    return "".join(re.findall(r"\w+", plain(text).casefold()))


def check_origins(own, table, known):
    """The problems of the lines of the tailored experience against the work file. own: the tailored
    experience. table: the text of the work file, or None. known: the texts of the personal folder (the
    sections and the facts file). A line that is a line of the master word for word is its own fact."""
    items = [item.split("\\end{")[0] for item in re.split(r"\\item\b", COMMENT.sub("", own))[1:]]
    # A fact is a whole unit of the personal folder: a list line, a line of text or a cell of the facts table.
    # A part of a line is no fact: "25" alone would pass for each line with that number.
    base = {key(part.split("\\end{")[0]) for text in known for pattern in (r"\\item\b", r"\n|(?<!\\)\|")
            for part in re.split(pattern, COMMENT.sub("", text))} - {""}
    if table is None and any(key(item) not in base for item in items):
        return [f"the application has no file {LINES}: it names the fact of each line of the tailored experience"]
    rows = {}
    for line in (table or "").splitlines():
        cells = re.split(r"(?<!\\)\|", line)
        if len(cells) == 4:
            rows[key(cells[1])] = cells[2].replace("\\|", "|")
    problems = []
    for number, item in enumerate(items, 1):
        fact = rows.get(key(item))
        if fact is None:
            if key(item) not in base:
                problems.append(f"line {number} of the tailored experience has no row in {LINES}: add the line and the "
                                "fact that it comes from")
        elif not all(key(part) and key(part) in base for part in fact.split(" // ")):
            problems.append(f"the fact of line {number} of the tailored experience in {LINES} is no line of the sections "
                            "and no row of the facts file of the personal folder, word for word")
        else:
            other = sorted(set(NUMBER.findall(plain(item))) - set(NUMBER.findall(fact)))
            problems += [f"line {number} of the tailored experience holds a number that its fact in {LINES} does not "
                         f"hold: {n}" for n in other]
    return problems or (f"{len(items)} line(s) of the tailored experience, each with its fact in {LINES} or word for word "
                        "from the master")


def sources(folder):
    """A mark of the text that the two PDF files are made from: each .tex file of the application, and each section
    of the personal folder that has no copy in the application. A changed word changes the mark."""
    own = sorted(glob.glob(os.path.join(folder, "*.tex")) + glob.glob(os.path.join(folder, "sections", "*.tex")))
    copied = {os.path.basename(path) for path in own if os.path.basename(os.path.dirname(path)) == "sections"}
    master = [path for path in sorted(glob.glob(os.path.join(settings.path("sections"), "*.tex")))
              if os.path.basename(path) not in copied]
    return hashlib.sha256("\0".join(part for path in (*own, *master) for part in (os.path.basename(path), read(path))).encode()).hexdigest()


def changed(folder):
    """True when a document of the application changed after its last recorded check, or when that check failed. False
    also when no check is recorded, or when an older version recorded it with no mark of the text."""
    try:
        last = json.loads([line for line in read(os.path.join(folder, ROUNDS)).splitlines() if line.strip()][-1])
    except (OSError, ValueError, IndexError):
        return False
    return bool("sources" in last and (last["sources"] != sources(folder) or last.get("failed")))


def rounds(folder):
    """The count of the checks of the finished documents of the application of the folder. None: none is recorded."""
    try:
        with open(os.path.join(folder, ROUNDS), encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return None


def last_page(pdf):
    """The count of text lines of the last page of a PDF of two or more pages, with no page number. None: one page."""
    shown = subprocess.run([latex_build._tool("pdftotext"), pdf, "-"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    pages = [page for page in shown.stdout.split("\f") if page.strip()]
    if shown.returncode or len(pages) < 2:
        return None
    return sum(bool(line.strip()) and not line.strip().isdigit() for line in pages[-1].splitlines())


def check_paper(pdf, paper):
    shown = subprocess.run([latex_build._tool("pdfinfo"), "-l", "999", pdf], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
    sizes = SIZE.findall(shown.stdout)
    wide, high = SIZES[paper]
    if shown.returncode or not sizes:
        return ["the paper size of the PDF cannot be read"]
    if all(abs(float(w) - wide) < 2 and abs(float(h) - high) < 2 for w, h in sizes):
        return []
    return [f"a page has not the paper size of the region: {paper}"]


def not_loaded(cv, names, pack):
    """Each section file of the application that the CV does not load: its text is not in the PDF."""
    text = re.sub(r"(?m)(?<!\\)%.*$", "", cv)
    loaded = set(INPUT.findall(text)) | (set(latex_build.sections_of(pack)) if "\\cvsections" in text else set())
    return [name for name in names if name[:-4] not in loaded]


def verify(folder):
    """Each result as (mark, text). The marks: passed, FAILED, CHECK."""
    results = []

    def result(name, problems, mark="FAILED"):
        if isinstance(problems, str):  # no problem, and a text that says what was counted
            results.append(("passed", f"{name}: {problems}"))
        else:
            results.extend((mark, f"{name}: {problem}") for problem in problems)
            if not problems:
                results.append(("passed", name))

    folder = os.path.abspath(folder)
    missing = [name for name in (AD, CV, LETTER) if not os.path.isfile(os.path.join(folder, name))]
    result("files", [f"the file is missing: {name}" for name in missing])
    if missing:
        return results
    pack = settings.get("profile.regions")[0]
    paper = region(pack, "paper", "a4")
    for name in (CV, LETTER):
        try:
            pdf, _ = latex_build.build(os.path.join(folder, name))
        except (latex_build.Problem, settings.SettingsError) as problem:
            result("compile " + name, [str(problem)])
            continue
        result("compile " + name, [])
        result("paper " + name, check_paper(pdf, paper))
        few = last_page(pdf) if name == CV else None
        if few is not None and few <= FEW:
            results.append(("CHECK", f"last page: the last page of the CV holds {few} line(s) of text: good only when no "
                                     "line stands alone there"))

    letter = read(os.path.join(folder, LETTER))
    own = glob.glob(os.path.join(folder, "sections", "*.tex"))
    names = {os.path.basename(path) for path in own}
    whole = [*own, *(path for path in glob.glob(os.path.join(settings.path("sections"), "*.tex"))
                     if os.path.basename(path) not in names)]
    results.extend(check_language({CV: (read(os.path.join(folder, CV)), plain("\n".join(map(read, whole)))),
                                   LETTER: (letter, letter_text(letter) or plain(letter))}, pack))
    styles = [STYLE.findall(COMMENT.sub("", text))[:1] for text in (read(os.path.join(folder, CV)), letter)]
    result("style", [f"the CV loads the style {styles[0][0]} and the letter loads {styles[1][0]}: both load the same one"]
           if styles[0] and styles[1] and styles[0] != styles[1] else [])
    if region(pack, "cv_closing_line", {}):
        result("last line", [] if "cvclosing" in COMMENT.sub("", read(os.path.join(folder, CV))) else [
            "the region asks for a last line of the CV, for example the consent to the use of the personal data: write the "
            "line \\csname cvclosing\\endcsname before \\end{document}, as in the template"])
    counts, wrong = numbers(pack, "letter_counts")
    counted = check_letter(letter, counts)
    result("letter", wrong + (counted if isinstance(counted, list) else []) if wrong else counted)
    result("fit", check_fit(letter), "CHECK")
    result("first words", check_starts(letter), "CHECK")
    mark, text = check_tagline(read(os.path.join(folder, CV)), letter)
    results.append((mark, f"tagline: {text}"))
    try:
        headline = own_line(read(os.path.join(folder, CV))) or settings.get("profile.person.tagline")
    except settings.SettingsError:
        headline = ""
    result("headline", [f"the line below the name holds a short form of a title that has two meanings in this region: "
                        f"{word}. Write the title in full" for word in found(region(pack, "headline_avoid", []), plain(headline))])

    local = sorted(glob.glob(os.path.join(folder, "sections", "*.tex")))
    result("sections", [f"the CV does not load the section file sections/{name}, so its text is not in the PDF: add the "
                        f"line \\input{{sections/{name[:-4]}}} to {CV}, or move the text to a section that the CV loads"
                        for name in not_loaded(read(os.path.join(folder, CV)), map(os.path.basename, local), pack)])
    master = sorted(glob.glob(os.path.join(settings.path("sections"), "*.tex")))
    mine, base = ({os.path.basename(path)[:-4] for path in paths} for paths in (local, master))
    result("tailored sections", [f"the application has no file sections/{name}.tex: the {name} is written for each ad"
                                 for name in ("summary", "experience") if name not in mine and (name in base or name == "summary")])
    results.extend(("CHECK", f"tailored sections: the application has no copy of the section {name}: good only when each "
                             "line of the master serves this ad as it is")
                   for name in ("skills", "differentiators") if name in base and name not in mine)
    bare = sum(len(PERCENT.findall(read(path).replace("\\%", ""))) for path in (os.path.join(folder, CV), os.path.join(folder, LETTER), *local))
    result("percent", [f"{bare} line(s) hold a percent sign after a number with no backslash before it: LaTeX cuts the "
                       "rest of such a line. Write \\%"] if bare else [])
    tailored = plain("\n".join([letter, read(os.path.join(folder, CV)), *map(read, local)]))
    # The CV also shows each section of the personal folder that has no copy in the application.
    copied = {os.path.basename(path) for path in local}
    shown = tailored + plain("\n".join(read(path) for path in master if os.path.basename(path) not in copied))
    result("forbidden words", [f"the word is in the letter or the CV: {word}" for word in found(FORBIDDEN, shown)])
    result("own words", [f"the letter or the CV holds a word that the user avoids: {word}" for word in found(avoided(), shown)])
    result("linking words", [f"a sentence of the letter or the CV holds the word: {word}" for word in found(LINKING, shown)])
    result("move", [f"the letter or the CV offers a move to another place: {p}. No document offers a move. A question of "
                    "a form about a move gets its answer in the form" for p in found(region(pack, "move_phrases", []), shown)])
    for field in ("avoid_phrases", "gap_phrases"):
        result(field, [f"the phrase is in the letter or the CV: {p}" for p in found(region(pack, field, []), shown)])
    skills = [path for path in (*local, *master) if os.path.basename(path) == "skills.tex"]
    if skills:  # the copy of the application, or the master when there is no copy
        limits, wrong = numbers(pack, "skills")
        result("skills", wrong + check_skills(read(skills[0]), limits))
    result("offer_phrases", [f"good only when the ad asks for it: {p}"
                             for p in found(region(pack, "offer_phrases", []), shown)], "CHECK")

    facts = settings.path("facts")
    sources = [read(path) for path in (*master, os.path.join(folder, AD), *([facts] if os.path.isfile(facts) else []))]
    known = set(NUMBER.findall("\n".join(sources)))
    unknown = sorted(set(NUMBER.findall(tailored)) - known)
    result("numbers", [f"not in the sections, the facts or the ad: {number}" for number in unknown])

    own = os.path.join(folder, "sections", "experience.tex")
    base = os.path.join(settings.path("sections"), "experience.tex")
    if os.path.isfile(own) and os.path.isfile(base):
        problems, questions = check_jobs(read(base), read(own))
        result("employments", problems)
        results.extend(("CHECK", "employments: " + question) for question in questions)
        same, count = same_lines(read(base), read(own))
        share = f"{same} of {count} line(s) of the tailored experience are a line of the master, word for word or with one changed word"
        result("wording", [share + ", and the limit is half of the lines: word each kept line toward a point that the ad "
                           "asks for, with the facts of the master and no new fact"] if same * 2 > count else share)
        table = os.path.join(folder, LINES)
        result("origins", check_origins(read(own), read(table) if os.path.isfile(table) else None,
                                        [*map(read, master), *([read(facts)] if os.path.isfile(facts) else [])]))
        gone = sorted(set(YEAR.findall(plain(read(base)))) - set(YEAR.findall(plain(read(own)))))
        result("years", [f"a year of the experience is not in the tailored CV: {year}" for year in gone], "CHECK")
        items = re.split(r"\\item\b", re.sub(r"(?m)(?<!\\)%.*$", "", read(own)))[1:]
        bare = sum("\\textbf" not in item for item in items)
        result("items", [f"{bare} line(s) of the tailored experience have no bold part: start each line with a bold "
                         "action, and put its result in bold"] if bare else [])
        wanted, kept = (len(MAIN.findall(read(path))) for path in (base, own))
        result("main results", [f"the master has {wanted} line(s) with the tag ALWAYS INCLUDE, and the tailored experience "
                                f"has {kept}: each such line stays, with its tag above it"] if kept < wanted else [])
    return results


def main(args):
    draft, args = "--draft" in args, [settings.given(arg) for arg in args if arg != "--draft"]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        results = verify(args[0])
    except settings.SettingsError as problem:
        print(f"FAILED: settings: {problem}")
        return 1
    for mark, text in results:
        print(f"{mark}: {text}")
    if not draft:  # one line for each check of the finished documents: the count of the rounds
        with open(os.path.join(args[0], ROUNDS), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.datetime.now().isoformat(timespec="seconds"),
                                "failed": sum(mark == "FAILED" for mark, _ in results), "sources": sources(args[0])}) + "\n")
    return int(any(mark == "FAILED" for mark, _ in results))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
