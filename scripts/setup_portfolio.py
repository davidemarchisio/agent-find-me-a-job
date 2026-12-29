#!/usr/bin/env python3
"""The optional part "portfolio" of setup: it makes the portfolio folder of the personal folder
from the templates of latex/, and compiles it.

Commands:
    start            make the portfolio folder with its main file. A file that is there is kept.
    project NAME     make projects/NAME.tex from the project template, and add its line to the
                     main file. NAME: small letters, digits and hyphens.
    compile          compile the main file with scripts/latex_build.py and check the PDF

The rules:
- The templates hold no content: each word in capital letters is a place for a fact of the user.
- The main file reads one project for each line \\portfolioproject{NAME}, between its two marks.
- The look is the style latex/portfoliostyle.sty: the header has the name and one line for this
  portfolio on the left, and the contact data of the profile on the right. A project follows the
  project before it on the same page. A line \\portfoliogroup{HEADING} in the main file starts a group.
- A PDF passes when it compiles and keeps the page limit. The command also says how many
  project files still hold a word in capital letters of the template, and if the header of the main
  file still holds the words of the template: such a portfolio is not finished.
- The page limit is the entry "portfolio" of the page limits of the region. With no entry,
  the limit is one page for each project. A portfolio that is longer does not pass: cut text.

Test: python3 scripts/test_setup_portfolio.py
"""
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402

MAIN, PROJECT = "portfolio.tex", "portfolio-project.tex"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LINE = re.compile(r"^[ \t]*\\portfolioproject\{([^}]*)\}", re.M)
END = "%% projects end"
END_LINE = re.compile(r"^%% projects end[ \t]*$", re.M)
# The words of the project template, and the line of the header of the main template. A comment line is not read.
FIELDS = re.compile(r"(?m)^[^%\n]*\b(?:TITLE|TYPE|ROLE|DURATION|LOCATION|SCOPE|CUSTOMERS|DESCRIPTION|FEATURES|TECHNOLOGY|SKILLS|RESULTS)\b")
HEADER = re.compile(r"(?m)^[^%\n]*LINE OF THE PORTFOLIO")


class PortfolioError(Exception):
    """A step that cannot be done. The text names the step, never a value."""


def _main():
    return os.path.join(settings.path("portfolio"), MAIN)


def _read():
    if not os.path.isfile(_main()):
        raise PortfolioError("the portfolio folder has no main file: run the command start first")
    with open(_main(), encoding="utf-8") as f:
        return f.read()


def start():
    """Make the folder and the main file. True when the main file is new."""
    os.makedirs(os.path.join(settings.path("portfolio"), "projects"), exist_ok=True)
    if os.path.exists(_main()):
        return False
    shutil.copyfile(os.path.join(latex_build.LATEX, MAIN), _main())
    return True


def projects():
    """The names of the projects of the main file, in the order of the pages."""
    return LINE.findall(_read())


def add_project(name):
    """Make the file of one project and add its line to the main file."""
    if not NAME.fullmatch(name):
        raise PortfolioError("the name of a project has small letters, digits and hyphens only")
    text = _read()
    target = os.path.join(settings.path("portfolio"), "projects", name + ".tex")
    if name in LINE.findall(text) or os.path.exists(target):
        raise PortfolioError("a project with this name is there already")
    if len(END_LINE.findall(text)) != 1:
        raise PortfolioError("the main file must hold the end mark of the projects one time, alone on its line: " + END)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(os.path.join(latex_build.LATEX, PROJECT), target)
    with open(_main(), "w", encoding="utf-8") as f:
        f.write(END_LINE.sub(lambda mark: f"\\portfolioproject{{{name}}}\n{END}", text))
    return target


def unfilled():
    """The count of the project files that still hold a word in capital letters of the template."""
    count = 0
    for name in projects():
        with open(os.path.join(settings.path("portfolio"), "projects", name + ".tex"), encoding="utf-8") as f:
            count += bool(FIELDS.search(f.read()))
    return count


def compile_all():
    """Compile the main file. Returns (the PDF, its page count)."""
    count = len(projects())
    if not count:
        raise PortfolioError("the portfolio has no project: run the command project NAME first")
    pack = settings.get("profile.regions")[0]
    return latex_build.build(_main(), latex_build._region(pack, "page_limits.portfolio", count))


def main(args):
    try:
        if args == ["start"]:
            print("made: the main file" if start() else "kept: the main file is there already")
        elif len(args) == 2 and args[0] == "project":
            add_project(args[1])
            print(f"made: projects/{args[1]}.tex. Replace each word in capital letters, then run the command compile.")
        elif args == ["compile"]:
            _, count = compile_all()
            print(f"passed: {MAIN[:-4]}.pdf in the portfolio folder, pages: {count}")
            if unfilled():
                print(f"not finished: {unfilled()} project file(s) still hold a word in capital letters of the template")
            if HEADER.search(_read()):
                print("not finished: the header of the main file still holds the words of the template: write the line "
                      "of this portfolio in \\portfolioheader{...}")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (PortfolioError, latex_build.Problem, settings.SettingsError) as error:
        print(f"setup_portfolio: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error can hold a path: only its kind is printed
        print(f"setup_portfolio: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
