#!/usr/bin/env python3
"""The render of an interview guide: a Markdown file of the personal folder becomes a PDF.

    interview_guide.py render FILE.md   make the PDF of a guide
    interview_guide.py page URL         the text of one web page, through the page reader

The paper size is the value `paper` of the first region pack of the profile. The guide has one
font (FONT). When it is not installed on this computer, no PDF is made, and one line names the
font and how to install it: a guide never prints in another font. The title, the first heading of
the file, has the size of the headings of the text, not a larger one.

A guide holds text from web pages and from pasted profiles: untrusted text. So the
file is read as Markdown with no raw LaTeX, no raw HTML and no settings block at its
start, and LaTeX runs with no shell. A LaTeX command in the text is printed as text.

The PDF is written beside the file. Exit 0: the PDF was made, and each page has text.
Exit 1: it was not, and no PDF stays.

`page` is the page reader of the system (scripts/job_fetch.py) with the sources of the first
pack: it refuses a host of the list of hosts that are not read, it asks robots.txt, and a
block is a "no". Exit 1: the page was not read. Try no other tool for that host.
"""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import job_fetch  # noqa: E402
import latex_build  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
from latex_build import Problem  # noqa: E402

FONT = "Inter"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.md")
# Markdown with nothing that reaches LaTeX unchanged.
FORMAT = ("markdown-raw_tex-raw_html-raw_attribute-yaml_metadata_block-latex_macros"
          "-tex_math_dollars-tex_math_single_backslash-tex_math_double_backslash")
LAYOUT = (
    r"\usepackage{enumitem}\setlist{itemsep=0.15em,topsep=0.2em,parsep=0pt}\setlength{\parskip}{0.3em}"
    r"\RedeclareSectionCommand[beforeskip=0.8em,afterskip=0.3em,font=\large\bfseries]{section}"
    r"\RedeclareSectionCommand[beforeskip=0.6em,afterskip=0.2em,font=\large\bfseries]{subsection}"
)


def installed_fonts():
    """The font families of this computer, in small letters. Empty when they cannot be listed."""
    try:
        listed = subprocess.run(["fc-list", ":", "family"], capture_output=True, stdin=subprocess.DEVNULL)
    except OSError:
        return set()
    names = listed.stdout.decode("utf-8", "replace").replace("\n", ",").split(",")
    return {name.strip().lower() for name in names if name.strip()}


def font_arguments(families):
    """The arguments that set the font of the guide. A font that is not installed is a problem."""
    if FONT.lower() not in families:
        raise Problem(f"the font {FONT} is not installed: install the font files of {FONT} for your user: the package of "
                      "this font in the package manager of your system, or the files of its maker. Then render again")
    return ["-V", "mainfont=" + FONT, "-V", "sansfont=" + FONT]


def command(source, target, paper, families):
    """The one call that makes the PDF."""
    if paper not in settings.PAPERS:
        raise Problem("the paper of the region must be one of: " + ", ".join(settings.PAPERS))
    return [latex_build._tool("pandoc"), source, "-o", target, "-f", FORMAT,
            "--pdf-engine=" + latex_build._tool("lualatex"), "--pdf-engine-opt=-no-shell-escape",
            "-V", "documentclass=scrartcl", "-V", "papersize=" + paper, *font_arguments(families),
            "-V", "fontsize=14pt", "-V", "linestretch=1.15", "-V", "geometry:margin=1.5cm",
            "-V", "colorlinks=true", "-V", "urlcolor=blue", "-V", "header-includes=" + LAYOUT]


def render(source):
    """Make the PDF beside the file. Returns (the PDF, its page count)."""
    source = os.path.realpath(source)
    folder, name = os.path.split(source)
    inside = os.path.commonpath([source, os.path.realpath(settings.path("my"))]) == os.path.realpath(settings.path("my"))
    if not NAME.fullmatch(name) or not os.path.isfile(source) or not inside:
        raise Problem("not a .md file with a plain name (letters, digits, dot, hyphen, underscore) in the personal folder")
    pack = settings.get("profile.regions")[0]
    families = installed_fonts()
    target = source[:-3] + ".pdf"
    done = subprocess.run(command(source, target, latex_build._region(pack, "paper", "a4"), families),
                          cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
    try:
        if done.returncode or not os.path.isfile(target):
            lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
            raise Problem("the PDF was not made: " + (lines[-1] if lines else "no message"))
        shown = subprocess.run([latex_build._tool("pdftotext"), target, "-"], capture_output=True,
                               stdin=subprocess.DEVNULL)
        pages = shown.stdout.decode("utf-8", "replace").split("\f")[:-1]
        # With some fonts the text of a PDF comes out with a space after each letter: the spaces do not count.
        if shown.returncode or not pages or not all(re.search(r"[^\W\d_]{3}", re.sub(r"\s", "", page)) for page in pages):
            raise Problem("a page of the PDF has no text that can be read")
    except Problem:
        if os.path.exists(target):
            os.remove(target)
        raise
    return target, len(pages)


def page(url, check=None):
    """The text of one web page as Markdown. Raises when the page reader refuses the address."""
    check = check or job_fetch.make_check(sources.load(settings.get("profile.regions")[0]))
    return check.read(url)


def main(args):
    if len(args) == 2 and args[0] == "page":
        try:
            print(page(args[1]))
        except (OSError, ValueError, settings.SettingsError, sources.SourcesError) as problem:  # a refusal is a PermissionError
            print(f"not read: {problem}", file=sys.stderr)
            return 1
        return 0
    if len(args) == 2 and args[0] == "render":
        try:
            pdf, count = render(settings.given(args[1]))
        except (Problem, settings.SettingsError) as problem:
            print(f"not made: {problem}", file=sys.stderr)
            return 1
        print(f"made: {pdf}, pages: {count}, font: {FONT}")
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
