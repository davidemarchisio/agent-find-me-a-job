#!/usr/bin/env python3
"""The settings: the only reader, the only writer and the only place that knows a path.

Python:   path(name, pack=None), given(path), get(key), set(key, value), clear(key), region(country), check()
          path names: repo, my, secrets, scratch, restricted-sources, python, a settings file, region or sources with a pack, a name of PLACES
Commands: settings.py get KEY | set KEY VALUE | clear KEY | check [NAME] | folder | env   (for shell, Node and prompts)
          folder: the full path of the personal folder. Never print the environment to find it: it holds secrets
          set, for a field that is a map (a name and its value): one entry at a time, with the name after the last
          dot: settings.py set region.<pack>.city_names.Vienna Wien. A list: set KEY "one, two" or set KEY '["one", "two"]'
          The kind "answers" (profile.targets.wanted, unwanted) keeps "one, two" as one text
          check NAME: the problems of one file only, for example profile or region.<pack>: a step of setup checks
          what it wrote, and no value of a later step

The personal folder is the value of the variable AFMAJ_MY. The default is <repo>/my.
A key is a file name and a field: profile.person.email, computer.ports.form_browser,
setup-state.steps.<step>. A key of a region pack holds the pack name:
region.<pack>.countries, sources.<pack>.sources.

No message holds a value: a message names the field and the kind of the problem. One message is
different: region() names the country code of a job and the first pack, when no pack covers the country.
"""
import json
import os
import re
import shlex
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VARIABLE = "AFMAJ_MY"
FORMAT = 1  # Each settings file carries this number. A change of format brings one converter.

FILES = {"profile": "profile.json", "computer": "computer.json", "setup-state": "setup-state.json"}
PACK_FILES = {"region": "region.json", "sources": "sources.json"}  # in <personal folder>/region/<pack>/
# The other files and folders of the personal folder. A file of the search is in the folder search.
PLACES = {
    "rules": "rules.md", "facts": "facts.md", "identity": "identity.tex", "sections": "sections",
    "documents": "documents", "applications": "applications", "regions": "region", "logs": "logs",
    "latex": "latex",  # the own styles and templates of the user: used in place of the shared files of latex/
    "steps": "steps",  # the own steps of the user for a command or a skill: one file NAME.md for each
    "words": "words.md",  # the words that the user wants and the words that the user avoids, for each document
    "portfolio": "portfolio",  # the optional part of setup: the main file, and one file for each project
    "cowork": "cowork",  # the optional part of setup: the skill text for Cowork and its packed file
    "tracker": "tracker.csv", "board": "board.json", "contacts": "contact-log.csv",
    "outreach": "outreach",  # the emails to recruiters, one file for each email
    "document-list": "documents/list.json",  # what each file of the documents folder is (scripts/documents.py)
    "career-sources": "career-sources.json",  # the other sources of the career and their new facts (scripts/career_sources.py)
    "setup-faults": "setup-faults.md",  # the faults of the system that a setup session wrote down (scripts/setup_state.py)
    "interview": "interview.json",  # the answers of a user with no CV file (scripts/setup_interview.py)
    "tracker-files": "tracker",  # the work files of the tracker: its queue, its backups, the files of the update run
    "leads": "search/inbox.jsonl", "processes": "search/open-processes.md",
    "titles": "search/title-list.json", "scoring-rules": "search/scoring-rules.md",
    "database": "search/job-search.db",  # the state of the search; its dated copies and the saved ads are beside it
    "browser-profiles": "browser-profiles",  # one profile for each search agent, when the browser is no Windows program
    "cv": "cv.tex",  # the CV that setup makes; its PDF is beside it
    "cv-read": "cv-read.json",  # the read of the CV file, until the user accepts the CV (scripts/setup_cv.py)
    "runs": "search/runs",  # one folder for each search, and the lock files of the searches
    "legal": "legal",  # the cases of the German labour-law skill: one folder for each case
    "alert-mail": "search/alert-mail.jsonl",  # the alert emails that the mail connection of the agent gave (scripts/job_alerts.py)
}

# The default values that belong to no user: model names, loop sizes, thresholds.
# Never a default for a personal setting: those are empty or come from the region pack.
DEFAULTS = {
    "profile.limits.daily_search_tokens": 0,  # 0: no warning for the tokens of one search
    # the agents of the weekly search and the leakage sample: 12 agents with the Germany pack, each up to its ceiling
    "profile.limits.agents_week_tokens": 60_000_000,
    "profile.limits.week_tokens": 0,  # the aim of one week: a warning from 80% of it; 0: no warning
    "profile.limits.week_max_tokens": 0,  # the most of one week: a warning from 80% of it; 0: no warning
    "profile.update_look": "on",  # one look a day for a new version of this folder (scripts/update.py)
    "profile.search.max_ad_days": 0,  # 0: no age limit. With a number, an ad that is older is dropped
    "profile.search.first_days": 30,  # the days that the first search of the user looks back (scripts/job_run.py)
    "profile.board.actor": "job-search",  # the name that the board writes beside each change of a card
    "profile.search.leakage_sample": 3,  # the sources of one leakage sample (scripts/job_leakage.py); 0: off
    "computer.loops.batch_wait_seconds": 600,  # the longest wait for one session of a batch (scripts/batch.py)
    "computer.loops.batch_cycles": 5,  # the cycles of the apply loop
    "computer.loops.batch_sessions": 5,  # the most new sessions of one cycle
    "computer.loops.batch_pause_seconds": 480,  # the wait of one cycle
    "computer.loops.herdr_sessions": 9,  # the same two sizes for the loop of Herdr (scripts/batch_herdr.py)
    "computer.loops.herdr_pause_seconds": 600,
    "computer.loops.source_candidates": 20,
    "computer.loops.agent_ceiling_tokens": 5_000_000,  # one search agent stops at this many tokens
    "computer.loops.agent_min_start_tokens": 1_000_000,  # no search agent starts with less of the allowance left
    "computer.models.default": "sonnet",
    "computer.models.scoring": "haiku",  # the model that scores the ads: many calls, short answers
    "computer.tracker.storage": "csv",  # the storage of the tracker: csv, or sheet (scripts/tracker_sheet.py)
}

# Each field: the kind of its value, and if `check` needs it.
# A field of the kind map or steps holds entries with free names: <field>.<name>.
FIELDS = {
    "profile.person.name": ("text", True),
    "profile.person.email": ("email", True),
    "profile.person.phone": ("text", False),
    "profile.person.street": ("text", False),
    "profile.person.postcode": ("text", False),
    "profile.person.city": ("text", False),
    "profile.person.country": ("country", True),
    # the name of the country as the header of the CV prints it after the city; none: the name of the pack of the country
    "profile.person.country_name": ("text", False),
    "profile.person.print_country": ("switch", False),  # off: the user gave no country of the address, so no document and no form gets one; none: on
    # the default line below the name on the CV, only when the person has one; one application can show its own line
    "profile.person.tagline": ("text", False),
    # The optional lines of the header of the CV: three web addresses, with or without https:// before them,
    # and a list of other lines in the words of the person. An empty field prints nothing.
    "profile.person.linkedin": ("address", False),
    "profile.person.github": ("address", False),
    "profile.person.website": ("address", False),
    "profile.person.extra": ("list", False),
    "profile.chat_language": ("text", False),  # the language of the chat, when the user named one; none: the language that the user writes in
    "profile.document_language": ("text", False),  # the language of the CV that setup makes; an application takes the language of its ad
    "profile.document_script": ("text", False),  # the script of the CV file, as scripts/text_script.py names it
    "profile.scripts_off": ("list", False),  # no search and no document in these scripts (scripts/text_script.py)
    "profile.places": ("list", False),  # where the user wants to work: cities, countries, "remote", or remote with its region; the scorer reads it
    "profile.early_sections": ("list", False),  # the sections that come before the section experience on each CV of this person
    "profile.targets.titles": ("list", True),
    "profile.targets.title_words": ("list", False),  # the title filter of the readers: a title holds one of these
    "profile.targets.skip_words": ("list", False),  # and none of these
    "profile.targets.unwanted_titles": ("list", False),  # the titles that the user removed in setup: the title filter drops them as whole words
    "profile.targets.levels": ("levels", False),  # the one list of title levels: each entry a level and its words
    "profile.targets.excluded_levels": ("items", False),  # the numbers of the levels that the user takes no job of; an empty list: none is excluded
    "profile.targets.senior_level": ("count", False),  # from this level a role is a senior role (.claude/commands/apply.md); none: the highest level of the list
    "profile.targets.tracks": ("map", False),  # each career track of the person and its description, for the title list
    "profile.targets.wanted": ("answers", False),  # the work that the user wants more of; a source of the scoring rules
    "profile.targets.unwanted": ("answers", False),  # the work that the user wants no more
    "profile.targets.pay_floor.amount": ("count", False),
    "profile.targets.pay_floor.currency": ("text", False),
    "profile.targets.pay_floor.period": ("period", False),
    "profile.search.max_ad_days": ("count", True),
    "profile.search.first_days": ("count", False),
    "profile.search.leakage_sample": ("count", False),
    "profile.cv_photo": ("text", False),  # yes or no: the user wants a photo on the CV; asked only where it is usual
    "profile.licences": ("list", False),  # each licence or registration of the person, by its name
    "profile.languages": ("map", False),  # each language of the person and its level
    "profile.regions": ("packs", True),  # the packs of the user; the first one is used when no pack covers a country
    "profile.accounts": ("map", False),
    # The alert reader (scripts/job_alerts.py). It is on only after the yes of the user to "May I read your job mail?".
    "profile.alerts.reader": ("switch", False),
    "profile.alerts.senders": ("list", False),  # the addresses that send job alert emails to the user: setup finds them
    "profile.alerts.label": ("text", False),  # the mail label of the alert emails, when the user keeps them under one
    "profile.alerts.text_shown": ("text", False),  # the day when the fixed text for alert emails was shown
    # The mail labels of the job mail (the skill label-job-emails). Setup makes them after the yes of the user to
    # "Create these labels?". The kinds: job, action, rejection.
    "profile.labels": ("map", False),  # each kind and the name of its label in the mailbox of the user
    "profile.label_ids": ("map", False),  # each kind and the ID that the mail service gave to its label
    # The email of an application (scripts/apply_email.py). With no value of send, the mail connection of the agent sends it.
    "profile.email.send": ("switch", False),  # off: an email is prepared and not sent, and the user sends it; none: on
    # The application command (.claude/commands/apply.md). Setup asks for each of the three one time. With no value: on.
    "profile.apply.submit": ("switch", False),  # off: the command fills the form and stops before the button that submits
    "profile.apply.consent": ("switch", False),  # off: the command ticks no required box of the data and privacy policy
    "profile.apply.accounts": ("switch", False),  # off: the login helper makes a new account only after a yes for that host
    "profile.email.mailbox_signature": ("switch", False),  # on: the mailbox adds a signature, so the text ends with the sign-off
    "profile.email.sign_off": ("map", False),  # each language of an email and its sign-off
    "profile.keys": ("map", False),  # the keys that a service gave to the user: <service>_id, <service>_key
    "profile.limits.daily_search_tokens": ("count", True),
    "profile.limits.agents_week_tokens": ("count", True),
    "profile.limits.week_tokens": ("count", True),
    "profile.limits.week_max_tokens": ("count", True),
    "profile.limits.applications_week": ("count", False),  # no value: no limit. Only the user sets it
    "profile.board.actor": ("text", True),
    "profile.form_answers": ("map", False),
    "profile.form_questions": ("map", False),  # the question of each form answer, in plain words (scripts/apply_form.py)
    "profile.update_look": ("switch", False),  # off: no look for a new version (scripts/update.py); none: on
    "profile.interview.stories": ("list", False),  # the stories of the career that the user tells first in an interview
    "computer.system": ("text", True),
    "computer.folders": ("map", False),  # a folder outside the personal folder, by its use: transcripts
    "computer.browsers": ("map", False),
    "computer.ports.form_browser": ("port", False),
    "computer.ports.search_agents": ("port", False),  # the first port of the search agents (scripts/browser.sh)
    "computer.profiles": ("map", False),  # the folder of the browser profiles, by the name of its use: search_agents, form_browser (one profile)
    "computer.forms": ("forms", False),  # who fills a form: the agent in the form browser, or the user (scripts/apply_form.py); with no value: the agent
    "computer.device_id": ("text", False),
    "computer.tools": ("map", False),  # a program by its use; password_manager and password_vault switch the login helper on
    "computer.backup_folder": ("text", False),  # the folder of the backups, outside this folder; "none": the user wants none
    "computer.loops.batch_wait_seconds": ("count", True),
    "computer.loops.batch_cycles": ("count", True),
    "computer.loops.batch_sessions": ("count", True),
    "computer.loops.batch_pause_seconds": ("count", True),
    "computer.loops.herdr_sessions": ("count", True),
    "computer.loops.herdr_pause_seconds": ("count", True),
    "computer.batch.permissions": ("permissions", False),  # a session of a batch runs in the automatic permission mode (auto), or asks before a command (ask); none: auto
    "computer.batch.program": ("program", False),  # the program that shows the sessions of a batch; only the user sets herdr (scripts/batch_herdr.py); none: tmux
    "computer.loops.source_candidates": ("count", True),
    "computer.loops.agent_ceiling_tokens": ("count", True),  # scripts/job_agent_sources.py
    "computer.loops.agent_min_start_tokens": ("count", True),
    "computer.models.default": ("text", True),
    "computer.models.scoring": ("text", True),
    "computer.models.program": ("text", False),  # the program of each model call (scripts/model_call.py); none: claude
    "computer.models.arguments": ("list", False),  # for another program: its arguments for a call with no tool
    "computer.models.agent_arguments": ("list", False),  # for another program: its arguments for a search agent with a shell
    "computer.tracker.storage": ("text", True),
    # Only for the storage sheet. The setup does not ask for them.
    "computer.tracker.sheet_id": ("text", False),
    "computer.tracker.sheet_tab": ("text", False),
    "computer.tracker.key_file": ("text", False),
    "computer.tracker.lists_tab": ("text", False),
    "computer.cowork.copy_folder": ("text", False),  # the folder of the copy hook (scripts/setup_cowork.py); none: the hook does nothing
    "setup-state.steps": ("steps", False),
    "setup-state.started": ("text", False),  # the time of the message that started setup: the measure of the tokens starts there
    "setup-state.cv_accepted": ("text", False),  # the day on which the user accepted the compiled CV
    "setup-state.cv_checked": ("text", False),  # the day on which the CV step passed its check, after the documents part
    "setup-state.hooks_on": ("text", False),  # the day on which the computer step turned on the hooks and proved it
    "setup-state.pdf_tested": ("text", False),  # the day on which the test PDF of the computer step compiled
    "setup-state.browser_tested": ("text", False),  # the day on which the search browser of the computer step started
    "setup-state.update_looked": ("text", False),  # the day of the last look for a new version (scripts/update.py)
    "setup-state.agents_approved": ("text", False),  # the day of the yes for the costly steps: region and sources
    "setup-state.show_sites": ("text", False),  # "yes": the user wants the list of the job sites before the first request to one
    "setup-state.tokens": ("map", False),  # the measured tokens of each step of setup (scripts/setup_state.py)
    "setup-state.tokens_at": ("count", False),  # the measured sum at the last measure
    "setup-state.region_tokens": ("count", False),  # the tokens that the region step reported (scripts/setup_pack.py)
    "setup-state.region_accepted": ("text", False),  # the day on which the user accepted the rules of the region
    "setup-state.score_check_ended": ("text", False),  # the day on which the sources step ended: after the score check and the job cards
    # The trial of setup (scripts/setup_trial.py): the days of its approvals, its token counts, the plan share.
    "setup-state.trial": ("map", False),
    "region.countries": ("countries", True),
    "region.pack_date": ("text", False),
    "region.week_start": ("weekday", False),  # the first day of the week of the limits (scripts/limits.py); none: monday
    "region.date_format": ("text", False),  # a date in a job card and in a letter, in the signs of strftime; numbers only: a month name comes in English
    "region.paper": ("paper", False),  # the paper size of each document (scripts/latex_build.py); none: a4
    "region.latex_language": ("text", False),  # the name of the language of the documents for LaTeX; none: english
    "region.section_order": ("list", False),  # the sections of a CV, in their order: each a file name of sections/
    "region.cv_closing_line": ("map", False),  # the last line of a CV, for each language of a CV as babel names it; none: no line
    "region.page_limits": ("map", False),  # the most pages of a document, by the name of its file: cv, cover-letter
    "region.country_names": ("list", False),  # the countries of the pack as job boards write them
    # the country as the header of a document prints it, in the language of the documents; none: the first of country_names
    "region.header_country": ("text", False),
    "region.posted_words": ("map", False),  # the words of a relative date: today, yesterday, days_ago
    "region.closed_words": ("list", False),  # the words of a page that say that an ad is closed (scripts/source_works.py)
    "region.language_words": ("map", False),  # each language of the ads and its common words (scripts/job_language.py)
    "region.guard_phrases": ("lists", False),  # each language and its phrases of an instruction in an ad (scripts/job_guard.py)
    # "reserved", "reserved_unless_friendly" and "friendly": the phrases of an ad for people of a protected category (scripts/job_flags.py)
    "region.reserved_phrases": ("lists", False),
    # The words of the filters and of the duplicate check (scripts/job_state.py reads them, with the shipped words).
    "region.company_forms": ("list", False),  # the legal forms of a company name
    "region.gender_tags": ("list", False),  # the short tags of a title, written with a stroke between them
    "region.gender_words": ("list", False),  # the gender words of a title that stand alone in brackets
    "region.city_names": ("map", False),  # another spelling of a city and its one name
    "region.big_cities": ("list", False),  # a job in another named city has few applicants
    "region.no_city_words": ("list", False),  # the words of a place that name no city
    "region.foreign_places": ("list", False),  # a place with one of these names, and no name of the pack, is abroad
    "region.low_competition_languages": ("list", False),  # an ad in one of these languages has few applicants
    "region.unpaid_words": ("list", False),  # the words of a pay that say that there is no pay
    "region.no_level_phrases": ("list", False),  # a phrase of a title that holds a level word with another meaning (scripts/job_levels.py)
    "region.work_words": ("list", False),  # the words of a title for the place of work: remote, hybrid
    "region.site_words": ("list", False),  # the words of a site address that are no part of the employer name
    "region.shared_first_words": ("list", False),  # a first word that many employers share
    "region.platforms": ("list", False),  # the job platforms that post a job of a client under their own name
    # The phrases that the check of an application searches for in a letter and a CV (scripts/verify_application.py).
    "region.example_letter": ("list", False),  # the paragraphs of a good letter of an invented person, for the tone only
    "region.avoid_phrases": ("list", False),  # a phrase of a sample letter, or one that shows doubt
    "region.gap_phrases": ("list", False),  # a phrase that says that the person lacks a requirement of the ad
    "region.offer_phrases": ("list", False),  # a statement that is good only when the ad asks for it: a pay, a start date
    "region.move_phrases": ("list", False),  # an offer to move to another place: no document holds one
    "region.headline_avoid": ("list", False),  # a short form of a job title that has two meanings in the region
    # The words of a login page (scripts/fill_login.js reads them, with the shipped words).
    "region.login_submit_words": ("list", False),  # the full text of a button that sends a login
    "region.login_create_words": ("list", False),  # a part of the text of a button that makes an account
    "region.login_failure_words": ("list", False),  # the start of a word of a failure message; "-word": inside a word too
    "region.mail_words": ("list", False),  # the words of a mail about an application, in the language of the region
    "region.documents": ("map", False),  # each document that the region uses, and who makes it: the system or the user
    # The conventions of the region, each by the name of its topic. One rule: "rule" (the text), "links" (the saved
    # links), "state" (confirmed: links of two hosts or more; if not: not confirmed, and the rule is a careful
    # default), and "values" when a script or an agent needs a number of the rule. "not_applied": one sentence
    # that says which part of the rule the documents of this version do not follow.
    "region.rules": ("rules", False),
    "region.run": ("map", False),  # the run of the region builder: its topics and its tokens (scripts/setup_region.py)
    "sources.sources": ("items", False),
    "sources.run": ("map", False),  # the run of setup sources: what it checked and used (scripts/setup_sources.py)
    "sources.state": ("map", False),  # the state of the region: state, date, country, working (scripts/source_works.py)
}
ENTRY = {"map": "text", "lists": "list", "steps": "step", "rules": "rule"}
RULE_STATES = ("confirmed", "not confirmed")
# The values of a rule that are words. Each other value of a rule is one whole number in digits: its readers count with it.
RULE_WORDS = {"photo": ("usual", "not usual"), "lowest_pay": ("usual", "not usual"), "address": ("full", "city")}
LINK = re.compile(r"https?://(?:www\.)?([^/\s?#:@]+)\S*")  # the group: the host, with no www. before it
# A web address of the person: a host with a dot, then the signs that an address can hold. No space, and
# no sign that LaTeX cannot print in a link.
ADDRESS = re.compile(r"(?:https?://)?[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}(?:[/?#][A-Za-z0-9._~/?#@&=%+,;:!-]*)?")
STEP_STATES = ("later", "repeat needed")
PERIODS = ("hour", "month", "year")  # a pay floor is for one of these
PAPERS = ("a4", "letter")
# the third: the agent fills the forms in the browser that the user uses. The fourth: with no browser
# extension, through the debugging port of the form browser (scripts/form_port.py)
FORMS = ("browser", "by hand", "own browser", "port")
SWITCHES = ("on", "off")
PERMISSIONS = ("ask", "auto")
PROGRAMS = ("tmux", "herdr")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PACK = re.compile(r"[a-z][a-z0-9-]*")
EMPTY = (None, "", [], {})


class SettingsError(Exception):
    """A problem with a field or a file. The text never holds a value."""


def path(name, pack=None):
    """The place of a named file or folder."""
    my = os.path.abspath(os.environ.get(VARIABLE) or os.path.join(ROOT, "my"))
    if name == "repo":
        return ROOT
    if name == "my":
        return my
    if name == "secrets":  # the files that only the user can read: a key, a login file. Never in the repo, never in my/
        home = os.path.expanduser("~")
        return os.path.join(home, ".config", "agent-find-me-a-job")
    if name == "scratch":  # the scratch root: each scratch copy of the personal folder is a folder of it (scripts/scratch_copy.py)
        return os.path.join(tempfile.gettempdir(), "agent-find-me-a-job-scratch")
    if name == "restricted-sources":  # the optional part: a folder of this repo that can be missing
        return os.path.join(ROOT, "optional", "restricted-sources")
    if name == "python":  # the Python with the installed libraries: that of the project environment when it is there
        own = os.path.join(ROOT, ".venv", "bin", "python")
        return own if os.path.isfile(own) else sys.executable
    if name in PLACES:
        return os.path.join(my, *PLACES[name].split("/"))
    if name in FILES:
        return os.path.join(my, FILES[name])
    if name in PACK_FILES:
        if not isinstance(pack, str) or not PACK.fullmatch(pack):
            raise SettingsError(f"not a pack name, for the path: {name}")
        return os.path.join(my, "region", pack, PACK_FILES[name])
    raise SettingsError(f"unknown path name: {name}")


def given(text):
    """A path as the user or an agent gives it. "my/..." names the personal folder, also when it has another
    place. Each other path stays as it is. Each tool that takes the path of a file passes it through this."""
    first, *rest = os.path.normpath(text).split(os.sep)
    return os.path.join(path("my"), *rest) if first == "my" else text


def _split(key):
    """A key as (file name, pack, kind of the value, the names inside the file)."""
    parts = key.split(".")
    name, pack = parts[0], None
    if name in PACK_FILES and len(parts) > 2:
        pack = parts.pop(1)
    field = ".".join(parts)
    if field in FIELDS:
        kind = FIELDS[field][0]
    else:
        kind = ENTRY.get(FIELDS.get(".".join(parts[:-1]), ("",))[0])
    if name not in FILES and pack is None or not kind or not all(parts):
        raise SettingsError(f"unknown field: {key}")
    return name, pack, kind, parts[1:]


def _load(name, pack=None):
    target = path(name, pack)
    if not os.path.exists(target):
        return {}
    label = f"{name}.{pack}" if pack else name
    try:
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise SettingsError(f"unreadable: {label}") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SettingsError(f"format: {label} (this version reads format {FORMAT})")
    return data


def _value(data, names):
    for name in names:
        data = data.get(name) if isinstance(data, dict) else None
    return data


def get(key):
    """The value of a field: from its file, or from the default block."""
    name, pack, _, names = _split(key)
    value = _value(_load(name, pack), names)
    if value in (None, ""):
        value = DEFAULTS.get(key)
    if value is None:
        raise SettingsError(f"missing: {key}")
    return value


def _number(value, low, high):
    if isinstance(value, bool) or not re.fullmatch(r"\d{1,13}", str(value)) or not low <= int(value) <= high:
        raise ValueError
    return int(value)


def rule_value(name, value):
    """One value of a rule in its saved form. ValueError when its readers cannot use it."""
    if not isinstance(value, str) or not (value in RULE_WORDS[name] if name in RULE_WORDS else re.fullmatch(r"\d{1,6}", value)):
        raise ValueError
    return value


def _rule(value):
    """One rule of a region in its saved form. ValueError when a part is missing or when its mark is wrong."""
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or not {"rule", "links", "state"} <= value.keys() <= {"rule", "links", "state", "values", "other", "not_applied"}:
        raise ValueError
    if "not_applied" in value and not _checked("text", value["not_applied"]).strip():
        raise ValueError  # what the documents of this version do not do of the rule, or a value that the user has not
    if "other" in value and (value["state"] == "confirmed" or not _checked("text", value["other"])):
        raise ValueError  # the second version of a rule on which two sources do not agree: the user has not chosen yet
    links, numbers = value["links"], value.get("values", {})
    if not isinstance(links, list) or not all(isinstance(link, str) and LINK.fullmatch(link) for link in links):
        raise ValueError
    hosts = {LINK.fullmatch(link).group(1).lower() for link in links}
    if value["state"] not in RULE_STATES or (value["state"] == "confirmed") > (len(hosts) >= 2):
        raise ValueError
    if not isinstance(numbers, dict) or (not numbers and "values" in value):  # an empty block of values is no block
        raise ValueError
    saved = {**value, "rule": _checked("text", value["rule"])}
    if numbers:
        saved["values"] = {name: rule_value(name, number) for name, number in numbers.items()}
    return saved


def _checked(kind, value):
    """The value in its saved form. ValueError when it is not of the kind."""
    if kind == "rule":
        return _rule(value)
    if kind in ("list", "answers", "packs", "countries", "items", "levels"):
        if kind == "answers" and isinstance(value, str) and not value.lstrip().startswith("["):
            value = [value]  # one answer of the user is one text, also with a comma in it
        if isinstance(value, str):
            value = json.loads(value) if value.lstrip().startswith("[") else [v.strip() for v in value.split(",")]
        if not isinstance(value, list) or (kind not in ("items", "levels") and not value):
            raise ValueError
        if kind == "levels":  # each entry: a level and its words, and no other name
            if not all(isinstance(v, dict) and sorted(v) == ["level", "words"] for v in value):
                raise ValueError
            return [{"level": _number(v["level"], 0, 99), "words": _checked("list", v["words"])} for v in value]
        entry = {"list": "text", "answers": "text", "packs": "pack", "countries": "country"}.get(kind)
        return [_checked(entry, v) for v in value] if entry else value
    if kind == "count":
        return _number(value, 0, 10 ** 12)
    if kind == "port":
        return _number(value, 1, 65535)
    if not isinstance(value, str) or not value.strip() or "\n" in value:
        raise ValueError
    value = value.strip()
    if kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", value):
        raise ValueError
    if kind == "address" and not ADDRESS.fullmatch(value):
        raise ValueError
    if kind == "country":
        if not re.fullmatch(r"[A-Za-z]{2}", value):
            raise ValueError
        return value.upper()
    if kind == "pack" and not PACK.fullmatch(value):
        raise ValueError
    if kind == "step" and value not in STEP_STATES:
        raise ValueError
    if kind == "period" and value not in PERIODS:
        raise ValueError
    if kind == "weekday" and value not in WEEKDAYS:
        raise ValueError
    if kind == "forms" and value not in FORMS:
        raise ValueError
    if kind == "permissions" and value not in PERMISSIONS:
        raise ValueError
    if kind == "program" and value not in PROGRAMS:
        raise ValueError
    if kind == "paper" and value not in PAPERS:
        raise ValueError
    if kind == "switch" and value not in SWITCHES:
        raise ValueError
    if kind in ENTRY:
        raise ValueError  # a map is set one entry at a time: <field>.<name>
    return value


def _save(name, pack, data):
    target = path(name, pack)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(target), suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(temporary, target)
    except BaseException:
        os.unlink(temporary)
        raise


def set(key, value):  # noqa: A001 - the name is the interface
    """Check the value and save it at once."""
    name, pack, kind, names = _split(key)
    try:
        value = _checked(kind, value)
    except ValueError:
        form = f". This field is a map, set one entry at a time: settings.py set {key}.<name> <value>" if kind in ENTRY else ""
        raise SettingsError(f"not saved, the value is not of the kind {kind}: {key}{form}") from None
    data = {"format": FORMAT, **_load(name, pack)}
    node = data
    for part in names[:-1]:
        if not isinstance(node.get(part), dict):
            node[part] = {}
        node = node[part]
    node[names[-1]] = value
    _save(name, pack, data)


def clear(key):
    """Remove a field from its file and save at once. A field that is not there changes no file."""
    name, pack, _, names = _split(key)
    data = _load(name, pack)
    node = _value(data, names[:-1])
    if isinstance(node, dict) and names[-1] in node:
        del node[names[-1]]
        _save(name, pack, data)


def region(country):
    """The pack that covers the country of a job. With no match: the first pack of the user."""
    packs = get("profile.regions")
    if not packs:
        raise SettingsError("missing: profile.regions")
    for pack in packs:
        if country.upper() in get(f"region.{pack}.countries"):
            return pack
    print(f"no pack covers the country {country}: the first pack, {packs[0]}, is used", file=sys.stderr)
    return packs[0]


def _check_file(name, pack=None):
    label = f"{name}.{pack}" if pack else name
    try:
        data = _load(name, pack)
    except SettingsError as error:
        return [str(error)]
    found = []
    for field, (kind, needed) in FIELDS.items():
        if field.split(".")[0] != name:
            continue
        key = label + field[len(name):]
        value = _value(data, field.split(".")[1:])
        if value in EMPTY:
            if needed and key not in DEFAULTS:
                found.append(f"missing: {key}")
            continue
        entries = value.items() if kind in ENTRY and isinstance(value, dict) else [("", value)]
        for entry, one in entries:
            try:
                saved_form = _checked(ENTRY.get(kind, kind) if entry else kind, one) == one
            except ValueError:
                saved_form = False
            if not saved_form:  # a file written by hand must hold the form that `set` saves
                found.append(f"invalid: {key}")  # the name of an entry is the user's own text: not printed
                break
    return found


def check():
    """The problems of the settings: field names and kinds of problem, never a value."""
    found = [line for name in FILES for line in _check_file(name)]
    try:
        packs = _value(_load("profile"), ["regions"])
        packs = packs if _checked("packs", packs) == packs else []
    except (SettingsError, ValueError):
        packs = []
    for pack in packs:
        for name in PACK_FILES:
            found += _check_file(name, pack)
    return found


def helped(head, args=None):
    """The answer of a tool to --help: print its head, which holds the form of its input, and end with exit 0."""
    if {"--help", "-h"} & {*(sys.argv[1:] if args is None else args)}:
        print(head.strip())
        sys.exit(0)


def main(args):
    try:
        if args[:1] == ["get"] and len(args) == 2:
            value = get(args[1])
            print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
        elif args[:1] == ["set"] and len(args) == 3:
            set(args[1], args[2])
            print(f"saved: {args[1]}")
        elif args[:1] == ["clear"] and len(args) == 2:
            clear(args[1])
            print(f"cleared: {args[1]}")
        elif args[:1] == ["check"] and len(args) <= 2:
            if args[1:] and args[1].split(".")[0] not in (*FILES, *PACK_FILES):
                raise SettingsError(f"no file of the settings has this name. The names: {', '.join((*FILES, *PACK_FILES))}")
            found = [line for line in check() if args[1:] == [] or re.search(rf"\b{re.escape(args[1])}(?![\w-])", line)]
            print("\n".join(found) if found else "the settings are complete")
            return 1 if found else 0
        elif args == ["folder"]:
            print(path("my"))
        elif args == ["env"]:
            for name in ("repo", "my", "regions", *FILES):
                print(f"export AFMAJ_{name.upper().replace('-', '_')}={shlex.quote(path(name))}")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except SettingsError as error:
        print(f"settings: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"settings: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    helped(__doc__)
    sys.exit(main(sys.argv[1:]))
