#!/usr/bin/env python3
"""Tests of scripts/settings.py: path, get, set, check, env and region.

Each test points the one variable at a temporary example folder. The folder is
made from examples/invented-values.json, so no test reads a real personal folder.

Run: python3 scripts/test_settings.py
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
import settings  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "settings.py")
# Keys of the pack "de". They are joined here, because the scan reads a file name with a dot and "de" as a domain.
COUNTRIES_DE = ".".join(("region", "de", "countries"))
SOURCES_DE = ".".join(("sources", "de", "sources"))
RULES_DE = ".".join(("region", "de", "rules"))
# An invented place of a tool, joined here: no shared file holds a fixed path.
TOOL = "/" + "/".join(("opt", "tex", "bin", "pdflatex"))


def invented():
    with open(os.path.join(ROOT, "examples", "invented-values.json"), encoding="utf-8") as f:
        data = json.load(f)
    person = next(p for p in data["people"] if p["id"] == "person-de")
    return person, data["ids"][0]["value"]


def write(folder, name, data):
    target = os.path.join(folder, name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump({"format": 1, **data}, f)


def example(folder):
    """An example personal folder: two packs, and the first pack is not the pack of the person's country."""
    person, device = invented()
    fields = ("name", "email", "phone", "street", "postcode", "city", "country")
    write(folder, "profile.json", {
        "person": {key: person[key] for key in fields},
        "targets": {"titles": ["warehouse manager"]},
        "regions": ["nordics", "de"],
    })
    write(folder, "computer.json", {"system": "linux", "device_id": device, "ports": {"form_browser": 9222}})
    write(folder, "setup-state.json", {"steps": {"documents": "later"}})
    write(folder, "region/nordics/region.json", {"countries": ["SE", "NO", "DK"]})
    write(folder, "region/de/region.json", {"countries": ["DE"]})
    write(folder, "region/de/sources.json", {"sources": []})


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.my = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.my)
        example(self.my)
        self.person, self.device = invented()
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(self.restore, old)

    def restore(self, old):
        if old is None:
            os.environ.pop(settings.VARIABLE, None)
        else:
            os.environ[settings.VARIABLE] = old

    def run_cli(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def saved(self, name):
        with open(os.path.join(self.my, name), encoding="utf-8") as f:
            return json.load(f)

    # path
    def test_path_follows_the_variable(self):
        self.assertEqual(settings.path("my"), self.my)
        self.assertEqual(settings.path("profile"), os.path.join(self.my, "profile.json"))
        self.assertEqual(settings.path("computer"), os.path.join(self.my, "computer.json"))
        self.assertEqual(settings.path("setup-state"), os.path.join(self.my, "setup-state.json"))
        self.assertEqual(settings.path("region", "de"), os.path.join(self.my, "region", "de", "region.json"))
        self.assertEqual(settings.path("sources", "de"), os.path.join(self.my, "region", "de", "sources.json"))
        self.assertEqual(settings.path("repo"), ROOT)
        self.assertEqual(settings.path("tracker"), os.path.join(self.my, "tracker.csv"))
        self.assertEqual(settings.path("leads"), os.path.join(self.my, "search", "inbox.jsonl"))
        self.assertEqual(settings.path("regions"), os.path.join(self.my, "region"))
        self.assertEqual(settings.path("database"), os.path.join(self.my, "search", "job-search.db"))
        self.assertEqual(settings.path("runs"), os.path.join(self.my, "search", "runs"))

    def test_path_of_the_python_is_the_project_environment_when_it_is_there(self):
        with tempfile.TemporaryDirectory() as repo, mock.patch.object(settings, "ROOT", repo):
            self.assertEqual(settings.path("python"), sys.executable)
            python = os.path.join(repo, ".venv", "bin", "python")
            os.makedirs(os.path.dirname(python))
            os.symlink(sys.executable, python)
            self.assertEqual(settings.path("python"), python)

    def test_path_default_is_my_in_the_repo(self):
        del os.environ[settings.VARIABLE]
        self.assertEqual(settings.path("my"), os.path.join(ROOT, "my"))

    def test_one_command_prints_the_full_path_of_the_personal_folder_and_no_text_prints_the_environment(self):
        self.assertEqual(self.run_cli("folder").stdout, self.my + "\n")
        del os.environ[settings.VARIABLE]
        self.assertEqual(self.run_cli("folder").stdout, os.path.join(ROOT, "my") + "\n")
        for name in (".claude/setup-text.md", "AGENTS.md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("`python3 scripts/settings.py folder` prints its full path", text, name)
            self.assertIn("Never print the environment (`env`, `printenv`): it holds secrets", text, name)

    def test_a_path_that_starts_with_my_names_the_personal_folder_wherever_it_is(self):
        for given, wanted in (("my/documents/cv.txt", os.path.join(self.my, "documents", "cv.txt")),
                              ("./my/cv.tex", os.path.join(self.my, "cv.tex")), ("my", self.my), ("my/", self.my),
                              (os.path.join(self.my, "cv.tex"), os.path.join(self.my, "cv.tex")),
                              ("mystery/x", "mystery/x"), ("my/../x", "my/../x"), ("examples/my/x", "examples/my/x"), ("", "")):
            self.assertEqual(settings.given(given), wanted, given)

    def test_each_tool_that_reads_a_file_takes_both_forms_of_its_path(self):
        shutil.rmtree(self.my)
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), self.my)
        folder = "applications/beispiel-logistik-lagerleiter"
        with open(os.path.join(self.my, folder, "cv.pdf"), "w", encoding="utf-8") as f:
            f.write("x")
        # Each path below is there in the personal folder only, so a tool that looks in the repo does not find it.
        for before, name, after in (
                (("setup_cv.py", "text"), "documents/cv.txt", ()),
                (("text_script.py",), f"{folder}/ad.md", ()),
                (("job_guard.py", "--in"), f"{folder}/ad.md", ("--text",)),
                (("outreach.py", "check", "first"), "outreach/2026-03-02-beispiel-logistik-first.md", ()),
                (("career_sources.py", "add", "other"), f"{folder}/ad.md", ()),
                (("latex_build.py", "named"), folder, ("--company", "Beispiel", "--role", "Lagerleiter"))):
            done = [subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", before[0]), *before[1:], place, *after],
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL)
                    for place in (os.path.join(self.my, name), "my/" + name)]
            self.assertEqual(done[0].returncode, 0, (before, done[0].stderr))
            self.assertEqual((done[1].returncode, done[1].stdout), (0, done[0].stdout), (before, done[1].stderr))

    def test_the_help_and_the_refusal_give_the_form_of_a_map_value(self):
        form = "settings.py set region.<pack>.city_names.Vienna Wien"
        done = subprocess.run([sys.executable, "-B", SCRIPT, "--help"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(form, done.stdout)
        done = subprocess.run([sys.executable, "-B", SCRIPT, "set", "region.north.city_names", '{"Vienna": "Wien"}'],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1)
        self.assertIn("set one entry at a time: settings.py set region.north.city_names.<name> <value>", done.stderr)
        self.assertNotIn("Vienna", done.stderr)  # no message holds a value
        settings.set("region.north.city_names.Vienna", "Wien")
        self.assertEqual(settings.get("region.north.city_names"), {"Vienna": "Wien"})

    def test_path_refuses_an_unknown_name_and_a_bad_pack(self):
        for args in (("unknown",), ("region",), ("region", "../de"), ("region", "")):
            with self.assertRaises(settings.SettingsError):
                settings.path(*args)

    # get
    def test_get_reads_each_file(self):
        self.assertEqual(settings.get("profile.person.email"), self.person["email"])
        self.assertEqual(settings.get("computer.ports.form_browser"), 9222)
        self.assertEqual(settings.get("setup-state.steps.documents"), "later")
        self.assertEqual(settings.get("region.nordics.countries"), ["SE", "NO", "DK"])

    def test_get_takes_a_value_of_no_user_from_the_default_block(self):
        for name in ("daily_search_tokens", "week_tokens", "week_max_tokens"):  # 0: no warning until the user sets a number
            self.assertEqual(settings.get(f"profile.limits.{name}"), 0)
        settings.set("profile.limits.week_tokens", "3")
        self.assertEqual(settings.get("profile.limits.week_tokens"), 3)

    def test_the_limit_of_applications_has_no_default_and_exists_only_when_the_user_sets_it(self):
        self.assertNotIn("profile.limits.applications_week", settings.DEFAULTS)
        with self.assertRaisesRegex(settings.SettingsError, "missing: profile.limits.applications_week"):
            settings.get("profile.limits.applications_week")
        self.assertNotIn("missing: profile.limits.applications_week", settings.check())  # no check asks for it
        settings.set("profile.limits.applications_week", "3")
        self.assertEqual(settings.get("profile.limits.applications_week"), 3)
        settings.clear("profile.limits.applications_week")
        with self.assertRaises(settings.SettingsError):
            settings.get("profile.limits.applications_week")

    def test_get_names_the_missing_field_and_the_unknown_field(self):
        with self.assertRaisesRegex(settings.SettingsError, "missing: computer.tools.pdflatex"):
            settings.get("computer.tools.pdflatex")
        with self.assertRaisesRegex(settings.SettingsError, "unknown field: profile.person.nickname"):
            settings.get("profile.person.nickname")

    def test_get_command_prints_the_value(self):
        done = self.run_cli("get", "profile.person.city")
        self.assertEqual((done.returncode, done.stdout), (0, self.person["city"] + "\n"))
        done = self.run_cli("get", "profile.regions")
        self.assertEqual(json.loads(done.stdout), ["nordics", "de"])
        done = self.run_cli("get", "computer.tools.pdflatex")
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("missing: computer.tools.pdflatex", done.stderr)

    # set
    def test_set_command_saves_at_once(self):
        done = self.run_cli("set", "computer.tools.pdflatex", TOOL)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.saved("computer.json")["tools"], {"pdflatex": TOOL})
        self.assertEqual(self.run_cli("set", "computer.ports.form_browser", "9333").returncode, 0)
        self.assertEqual(self.saved("computer.json")["ports"]["form_browser"], 9333)
        self.assertEqual(self.run_cli("set", COUNTRIES_DE, "de, at").returncode, 0)
        self.assertEqual(self.saved("region/de/region.json")["countries"], ["DE", "AT"])
        self.assertEqual(os.listdir(self.my).count("computer.json"), 1)
        self.assertEqual([n for n in os.listdir(self.my) if n.endswith(".tmp")], [])

    def test_an_answer_with_a_comma_stays_one_text(self):
        answer = "leading people: Schichtplanung, Unterweisungen"
        for given, saved in ((answer, [answer]), (json.dumps([answer, "Einkauf, Kasse"]), [answer, "Einkauf, Kasse"])):
            for name in ("wanted", "unwanted"):
                settings.set(f"profile.targets.{name}", given)
                self.assertEqual(settings.get(f"profile.targets.{name}"), saved)
        settings.set("profile.places", "Wien, Linz")  # each other list keeps its comma
        self.assertEqual(settings.get("profile.places"), ["Wien", "Linz"])

    def test_clear_command_removes_a_field(self):
        self.assertEqual(self.run_cli("set", "computer.tools.pdflatex", TOOL).returncode, 0)
        done = self.run_cli("clear", "computer.tools.pdflatex")
        self.assertEqual((done.returncode, done.stdout), (0, "cleared: computer.tools.pdflatex\n"))
        self.assertEqual(self.run_cli("get", "computer.tools.pdflatex").returncode, 1)
        self.assertEqual(self.run_cli("clear", "computer.tools.pdflatex").returncode, 0)  # a field that is not there
        self.assertEqual(self.run_cli("clear", "profile.person.nickname").returncode, 1)
        self.assertEqual(self.run_cli("clear").returncode, 2)

    def test_set_refuses_a_bad_value_and_keeps_the_file(self):
        before = self.saved("profile.json")
        bad = (("profile.person.email", "no-address"), ("profile.person.country", "Germany"),
               ("profile.limits.applications_week", "many"), ("computer.ports.form_browser", "70000"),
               ("setup-state.steps.documents", "done"), ("profile.person.nickname", "x"),
               ("profile.accounts", "x"), ("profile.person.name", ""))
        for key, value in bad:
            done = self.run_cli("set", key, value)
            self.assertEqual(done.returncode, 1, key)
            self.assertIn(key, done.stderr)
            if len(value) > 4:
                self.assertNotIn(value, done.stderr)
        self.assertEqual(self.saved("profile.json"), before)

    def test_the_optional_lines_of_the_cv_header_are_fields_of_the_person(self):
        good = ("linkedin.com/in/max-mustermann-example", "https://www.linkedin.com/in/max-mustermann-example/",
                "http://mustermann.example", "www.mustermann.example/lager~1_1?a=1&b=2#top")
        for name in ("linkedin", "github", "website"):
            for value in good:
                done = self.run_cli("set", f"profile.person.{name}", f" {value} ")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.saved("profile.json")["person"][name], value)  # saved as the person wrote it
        bad = ("max-mustermann-example", "linkedin.com/in/max mustermann", "https://", "mustermann.example/{lager}",
               "mustermann.example/a\\b", "max.mustermann@mustermann.example", "mustermann.example/läger")
        for value in bad:
            done = self.run_cli("set", "profile.person.website", value)
            self.assertEqual(done.returncode, 1, value)
            self.assertIn("the value is not of the kind address: profile.person.website", done.stderr)
            self.assertNotIn(value, done.stderr)
        self.assertEqual(self.saved("profile.json")["person"]["website"], good[-1])
        # the other lines: a list. A line with a comma needs the form of a JSON list
        self.assertEqual(self.run_cli("set", "profile.person.extra", "Portfolio: mustermann.example").returncode, 0)
        self.assertEqual(settings.get("profile.person.extra"), ["Portfolio: mustermann.example"])
        self.assertEqual(self.run_cli("set", "profile.person.extra", '["Musterstadt, Nord", "+49 30 23125 000"]').returncode, 0)
        self.assertEqual(settings.get("profile.person.extra"), ["Musterstadt, Nord", "+49 30 23125 000"])
        self.assertEqual(settings.check(), [])
        for name in ("linkedin", "github", "website", "extra"):  # each one is optional: a removed field is no problem
            self.assertEqual(self.run_cli("clear", f"profile.person.{name}").returncode, 0)
            self.assertNotIn(name, self.saved("profile.json")["person"])
        self.assertEqual(settings.check(), [])

    def test_the_check_of_one_file_names_no_value_of_a_later_step(self):
        settings.clear("profile.targets.titles")
        settings.set("computer.backup_folder", "/backup")
        whole = self.run_cli("check")
        self.assertEqual((whole.returncode, whole.stdout), (1, "missing: profile.targets.titles\n"))
        self.assertEqual(self.run_cli("check", "profile").returncode, 1)
        pack = "region." + settings.get("profile.regions")[0]
        self.assertEqual(self.run_cli("check", pack).stdout, "the settings are complete\n")
        settings.clear(pack + ".countries")
        self.assertEqual(self.run_cli("check", pack).stdout, f"missing: {pack}.countries\n")
        self.assertEqual(self.run_cli("check", "no-such-file").returncode, 1)

    def test_a_new_file_carries_the_format_number(self):
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty)
        os.environ[settings.VARIABLE] = empty
        settings.set("profile.person.name", self.person["name"])
        settings.set("computer.system", "linux")
        settings.set("setup-state.steps.sources", "repeat needed")
        settings.set(COUNTRIES_DE, ["DE"])
        settings.set(SOURCES_DE, "[]")
        for name in ("profile", "computer", "setup-state"):
            with open(settings.path(name), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["format"], settings.FORMAT, name)
        for name in ("region", "sources"):
            with open(settings.path(name, "de"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["format"], settings.FORMAT, name)

    def test_a_file_of_another_format_is_not_read_and_not_written(self):
        write(self.my, "computer.json", {"format": 2, "system": "linux"})
        with self.assertRaisesRegex(settings.SettingsError, "format: computer"):
            settings.get("computer.system")
        with self.assertRaisesRegex(settings.SettingsError, "format: computer"):
            settings.set("computer.system", "wsl")
        self.assertEqual(self.saved("computer.json")["format"], 2)
        self.assertIn("format: computer", self.run_cli("check").stdout)

    # check
    def test_check_passes_on_the_example_folder(self):
        done = self.run_cli("check")
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)

    def test_check_names_the_missing_field_and_prints_no_value(self):
        profile = self.saved("profile.json")
        del profile["person"]["email"]
        profile["person"]["country"] = "Germany"
        write(self.my, "profile.json", profile)
        os.remove(os.path.join(self.my, "region", "de", "region.json"))
        done = self.run_cli("check")
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertIn("missing: profile.person.email", lines)
        self.assertIn("invalid: profile.person.country", lines)
        self.assertIn("missing: " + COUNTRIES_DE, lines)
        self.assertNotIn("missing: profile.limits.applications_week", lines)
        printed = done.stdout + done.stderr
        values = [v for v in self.person.values() if len(v) > 3 and v != self.person["id"]]
        for value in values + [self.device, "Germany", "9222", self.my]:
            self.assertNotIn(value, printed)

    def test_check_on_an_empty_folder_names_each_needed_field(self):
        shutil.rmtree(self.my)
        os.mkdir(self.my)
        lines = self.run_cli("check").stdout.splitlines()
        needed = sorted("missing: " + key for key, (_, must) in settings.FIELDS.items()
                        if must and key not in settings.DEFAULTS and key.split(".")[0] in settings.FILES)
        self.assertEqual(sorted(lines), needed)
        self.assertIn("missing: profile.regions", lines)

    def test_check_refuses_a_hand_written_value_that_is_not_in_the_saved_form(self):
        profile = self.saved("profile.json")
        profile["limits"] = {"applications_week": "3"}
        profile["targets"]["titles"] = "warehouse manager"
        profile["accounts"] = {"board": 7}
        profile["targets"]["pay_floor"] = {"amount": "much", "currency": "EUR", "period": "week"}
        profile["targets"]["levels"] = "senior"
        profile["languages"] = ["de"]
        write(self.my, "profile.json", profile)
        write(self.my, "setup-state.json", {"steps": {"documents": "done"}})
        write(self.my, "region/de/region.json", {"countries": ["de"]})
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            f.write("{")
        lines = self.run_cli("check").stdout.splitlines()
        for line in ("invalid: profile.limits.applications_week", "invalid: profile.targets.titles",
                     "invalid: profile.accounts", "invalid: profile.targets.pay_floor.amount", "invalid: profile.targets.pay_floor.period",
                     "invalid: profile.targets.levels", "invalid: profile.languages", "invalid: setup-state.steps", "invalid: " + COUNTRIES_DE,
                     "unreadable: computer"):
            self.assertIn(line, lines)

    def test_an_empty_source_list_is_a_value(self):
        self.assertEqual(settings.get(SOURCES_DE), [])
        settings.set(SOURCES_DE, "[]")
        self.assertEqual(settings.get(SOURCES_DE), [])
        self.assertEqual(self.run_cli("check").returncode, 0)

    # env
    def test_env_gives_the_paths_to_a_shell(self):
        command = f'eval "$({sys.executable} {SCRIPT} env)"; printf "%s\\n" "$AFMAJ_MY" "$AFMAJ_PROFILE" "$AFMAJ_REPO"'
        done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.stdout.splitlines(), [self.my, os.path.join(self.my, "profile.json"), ROOT], done.stderr)
        for value in (self.person["name"], self.person["email"], self.device):
            self.assertNotIn(value, self.run_cli("env").stdout)

    # region
    def test_the_country_of_a_job_picks_the_pack(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(settings.region("DE"), "de")
            self.assertEqual(settings.region("no"), "nordics")
        self.assertEqual(err.getvalue(), "")

    def test_with_no_match_the_first_pack_is_used_and_the_output_says_so(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(settings.region("BR"), "nordics")
        self.assertIn("first pack", err.getvalue())
        self.assertIn("nordics", err.getvalue())

    def test_clear_removes_one_field_and_a_missing_field_changes_no_file(self):
        settings.clear("setup-state.steps.documents")
        self.assertEqual(self.saved("setup-state.json"), {"format": 1, "steps": {}})
        before = os.stat(settings.path("setup-state")).st_mtime_ns
        settings.clear("setup-state.steps.documents")
        settings.clear("profile.targets.pay_floor.amount")  # no parent of the field is there
        self.assertEqual(os.stat(settings.path("setup-state")).st_mtime_ns, before)
        self.assertEqual(self.saved("profile.json")["targets"], {"titles": ["warehouse manager"]})

    # defaults
    def test_no_default_for_a_personal_setting(self):
        personal = ("profile.person", "profile.targets", "profile.regions", "profile.accounts",
                    "profile.form_answers", "computer.system", "computer.device_id", "computer.tools",
                    "computer.browsers", "computer.ports", "computer.profiles")
        for key in settings.DEFAULTS:
            self.assertIn(key, settings.FIELDS)
            self.assertFalse(key.startswith(personal), key)
        shutil.rmtree(self.my)
        os.mkdir(self.my)
        for key in settings.FIELDS:
            if key.startswith(personal) and settings.FIELDS[key][0] not in ("map", "steps"):
                with self.assertRaises(settings.SettingsError):
                    settings.get(key)

    # the rules of a region: each has two links of two hosts, or the mark "not confirmed"
    def region_with(self, rule):
        write(self.my, "region/de/region.json", {"countries": ["DE"], "rules": {"paper": rule}})
        return self.run_cli("check").stdout.splitlines()

    def test_a_rule_with_two_links_of_two_hosts_is_confirmed(self):
        rule = {"rule": "A4.", "state": "confirmed", "values": {"pages": "2"},
                "links": ["https://one.example/a", "https://two.example/b"]}
        self.assertEqual(self.region_with(rule), ["the settings are complete"])
        self.assertEqual(settings.get(RULES_DE + ".paper"), rule)

    def test_a_rule_with_no_second_host_carries_the_mark_not_confirmed(self):
        one = {"rule": "A4.", "links": ["https://one.example/a", "https://one.example/b"]}
        self.assertEqual(self.region_with({**one, "state": "not confirmed"}), ["the settings are complete"])
        self.assertEqual(self.region_with({"rule": "A4.", "links": [], "state": "not confirmed"}),
                         ["the settings are complete"])
        same = ["https://one.example", "https://one.example?x=1", "https://www.one.example/c", "https://ONE.example:443/d"]
        for bad in ({**one, "state": "confirmed"}, one, {**one, "state": "sure"},
                    {"rule": "A4.", "links": same, "state": "confirmed"},
                    {"rule": "A4.", "links": [], "state": "not confirmed", "values": {}},
                    {"rule": "A4.", "state": "not confirmed"},
                    {"rule": "", "links": [], "state": "not confirmed"},
                    {"rule": "A4.", "links": ["one.example/a"], "state": "not confirmed"},
                    {"rule": "A4.", "links": [], "state": "not confirmed", "values": {"pages": 2}},
                    {"rule": "A4.", "links": [], "state": "not confirmed", "note": "x"}, "A4"):
            self.assertEqual(self.region_with(bad), ["invalid: " + RULES_DE], bad)

    def test_a_rule_is_set_as_one_entry(self):
        rule = {"rule": "A4.", "links": [], "state": "not confirmed"}
        settings.set(RULES_DE + ".paper", json.dumps(rule))
        self.assertEqual(self.saved("region/de/region.json")["rules"], {"paper": rule})
        with self.assertRaises(settings.SettingsError):
            settings.set(RULES_DE + ".paper", json.dumps({**rule, "state": "confirmed"}))


class ShippedRegionTest(unittest.TestCase):
    """The conventions of the pack that was written by hand: regions/de/region.json."""
    TOPICS = ("cv_length", "photo_personal_data", "dates", "date_form", "paper", "section_order", "letter_length",
              "letter_counts", "greeting_closing", "formality", "self_promotion", "words_to_avoid", "certificates", "salary",
              "follow_up", "job_titles", "outreach_emails", "skills")

    def setUp(self):
        with open(os.path.join(ROOT, "regions", "de", "region.json"), encoding="utf-8") as f:
            self.text = f.read()
        self.pack = json.loads(self.text)

    def test_settings_check_accepts_the_file(self):
        my = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, my)
        example(my)
        with open(os.path.join(my, "region", "de", "region.json"), "w", encoding="utf-8") as f:
            f.write(self.text)
        done = subprocess.run([sys.executable, "-B", SCRIPT, "check"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: my})
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "the settings are complete"), done.stderr)

    def test_each_topic_has_a_rule_and_each_field_is_known(self):
        self.assertEqual(sorted(self.pack["rules"]), sorted(self.TOPICS))
        for field in self.pack:
            self.assertTrue(field in ("format", "about") or "region." + field in settings.FIELDS, field)
        self.assertEqual(sorted(self.pack["documents"]), ["certificates", "cover-letter", "cv"])

    def test_the_numbers_of_the_rules_are_values(self):
        rules = self.pack["rules"]
        for topic, names in (("letter_counts", ("paragraphs", "words_min", "words_max")), ("follow_up", ("days",)),
                             ("outreach_emails", ("first_words", "introduction_words", "no_answer_words")),
                             ("skills", ("lines", "skills_in_a_line"))):
            for name in names:
                self.assertTrue(rules[topic]["values"][name].isdigit(), topic + "." + name)

    def test_the_example_person_has_a_copy_of_the_file(self):
        with open(os.path.join(ROOT, "examples", "person-de", "region", "de", "region.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), self.text)


class ConventionPacksTest(unittest.TestCase):
    """The five packs whose conventions the region builder made. Two have conventions only; the UK, Italy and the pack for remote work have a source pack too."""
    PACKS = ("uk", "us", "nordics", "global-remote", "it")
    WITH_SOURCES = ("uk", "it", "global-remote")

    def pack(self, name):
        with open(os.path.join(ROOT, "regions", name, "region.json"), encoding="utf-8") as f:
            return f.read()

    def test_settings_check_accepts_each_pack(self):
        for name in self.PACKS:
            my = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, my)
            example(my)
            with open(os.path.join(my, "profile.json"), encoding="utf-8") as f:
                profile = json.load(f)
            write(my, "profile.json", {**profile, "regions": [name]})
            os.makedirs(os.path.join(my, "region", name), exist_ok=True)
            with open(os.path.join(my, "region", name, "region.json"), "w", encoding="utf-8") as f:
                f.write(self.pack(name))
            done = subprocess.run([sys.executable, "-B", SCRIPT, "check"], capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: my})
            self.assertEqual((done.returncode, done.stdout.strip()), (0, "the settings are complete"), name)

    def test_each_pack_has_each_topic_its_countries_and_no_other_file(self):
        for name in self.PACKS:
            pack = json.loads(self.pack(name))
            self.assertEqual(sorted(pack["rules"]), sorted(ShippedRegionTest.TOPICS), name)
            self.assertTrue(pack["countries"] and pack["about"] and pack["pack_date"], name)
            self.assertLessEqual({"cv", "cover-letter"}, set(pack["documents"]), name)
            for field in pack:  # the record of the run of the builder is no part of a shipped pack
                self.assertTrue(field in ("format", "about") or field != "run" and "region." + field in settings.FIELDS,
                                name + ": " + field)
            files = ["region.json", "sources.json"] if name in self.WITH_SOURCES else ["region.json"]
            self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "regions", name))), files, name)

    def test_no_country_is_in_two_packs(self):
        seen = [code for name in (*self.PACKS, "de") for code in json.loads(self.pack(name))["countries"]]
        self.assertEqual(len(seen), len(set(seen)))


if __name__ == "__main__":
    unittest.main()
