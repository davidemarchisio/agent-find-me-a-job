#!/usr/bin/env python3
"""Tests of the one place that starts a model call.

No test calls a model: a small program with the name of the real one stands first in
the search path. It writes what it got (environment, arguments, input, folder) to a
file beside itself. The planted values are invented.
Run: python3 scripts/test_model_call.py
"""
import ast
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import model_call  # noqa: E402
import settings  # noqa: E402

MODULE = "scripts/model_call.py"
# The program name, then its print option, in a command line or in a list of arguments.
CALL = re.compile(r"""claude["',\s]+-p\b""")
STAND_IN = '''#!{python}
import json, os, sys
prompt = sys.stdin.read()
seen = {{"env": dict(os.environ), "args": sys.argv[1:], "prompt": prompt, "files": os.listdir(".")}}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.json"), "w") as f:
    json.dump(seen, f)
if prompt == "exit":
    sys.exit(3)
usage = {{"input_tokens": 11, "output_tokens": 7, "cache_read_input_tokens": 5}}
print(json.dumps({{"result": "the answer", "is_error": prompt == "error", "subtype": "planted",
                  "usage": usage, "total_cost_usd": 0.5}}))
'''
OTHER = '''#!{python}
import json, os, sys
seen = {{"env": dict(os.environ), "args": sys.argv[1:], "prompt": sys.stdin.read(), "files": os.listdir(".")}}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.json"), "w") as f:
    json.dump(seen, f)
print("ok")
'''


class ModelCallTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        program = os.path.join(self.folder.name, "claude")
        with open(program, "w", encoding="utf-8") as f:
            f.write(STAND_IN.format(python=sys.executable))
        os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
        self.my = os.path.join(self.folder.name, "my")
        patch = mock.patch.dict(os.environ, {
            "PATH": self.folder.name + os.pathsep + os.environ["PATH"], settings.VARIABLE: self.my,
            "AFMAJ_PLANTED": "planted-value", "ANTHROPIC_API_KEY": "planted-key", "LC_ALL": "C.UTF-8"})
        patch.start()
        self.addCleanup(patch.stop)

    def seen(self):
        with open(os.path.join(self.folder.name, "seen.json"), encoding="utf-8") as f:
            return json.load(f)

    def rows(self):
        log = os.path.join(self.my, "logs", model_call.RECORD)
        if not os.path.exists(log):
            return []
        with open(log, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def test_a_planted_variable_does_not_reach_a_model_call(self):
        model_call.ask("the prompt")
        env = self.seen()["env"]
        self.assertNotIn("AFMAJ_PLANTED", env)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn(settings.VARIABLE, env)
        self.assertNotIn("planted-value", env.values())
        self.assertNotIn("planted-key", env.values())
        self.assertEqual(env["PATH"], os.environ["PATH"])
        self.assertEqual(env["LC_ALL"], "C.UTF-8")
        self.assertLessEqual(set(env) - {"LC_ALL", "CLAUDE_CODE_DISABLE_AUTO_MEMORY"} - model_call.ENV,
                             {"PWD", "OLDPWD", "SHLVL", "_", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"})

    def test_a_caller_cannot_pass_the_api_key(self):
        with mock.patch.dict(os.environ, dict.fromkeys(model_call.NEVER, "planted-key")):
            env = model_call.environment(more=("AFMAJ_PLANTED", *model_call.NEVER))
        self.assertEqual(env["AFMAJ_PLANTED"], "planted-value")
        self.assertFalse(model_call.NEVER & set(env))
        self.assertNotIn("planted-key", env.values())

    def test_a_call_has_no_settings_no_tool_and_an_empty_folder(self):
        answer, usage = model_call.ask("the prompt", system="the system text")
        seen = self.seen()
        args = seen["args"]
        self.assertEqual(answer, "the answer")
        self.assertEqual(usage, {"input_tokens": 11, "output_tokens": 7, "cache_creation_input_tokens": 0,
                                 "cache_read_input_tokens": 5})
        self.assertEqual(seen["prompt"], "the prompt")
        self.assertEqual(seen["files"], [])
        self.assertEqual(args[0], "-p")
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertEqual(args[args.index("--setting-sources") + 1], "")
        self.assertEqual(args[args.index("--model") + 1], settings.DEFAULTS["computer.models.default"])
        self.assertEqual(args[args.index("--system-prompt") + 1], "the system text")
        for option in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(option, args)
        self.assertNotIn("--allowedTools", args)

    def test_the_caller_names_the_model_and_the_tools(self):
        model_call.ask("the prompt", model="other-model", tools="Bash", allowed="Bash(echo *)")
        args = self.seen()["args"]
        self.assertEqual(args[args.index("--model") + 1], "other-model")
        self.assertEqual(args[args.index("--tools") + 1], "Bash")
        self.assertEqual(args[args.index("--allowedTools") + 1], "Bash(echo *)")

    def test_a_call_with_connections_gets_the_user_settings_and_the_deny_rules(self):
        model_call.ask("the prompt", tools="ToolSearch", allowed="one", denied="two,three", connections=True)
        args = self.seen()["args"]
        self.assertEqual(args[args.index("--setting-sources") + 1], "user")
        self.assertEqual(args[args.index("--permission-mode") + 1], "default")
        self.assertEqual(args[args.index("--disallowedTools") + 1], "two,three")
        self.assertNotIn("--strict-mcp-config", args)
        self.assertIn("--no-session-persistence", args)

    def test_the_first_event_names_the_tools_and_the_call_is_stopped(self):
        lines = ["no json\n", json.dumps({"type": "system", "subtype": "init", "tools": ["one"]}) + "\n", "later\n"]
        process = mock.Mock(stdout=iter(lines))
        first = model_call.first_event(tools="ToolSearch", connections=True, popen=mock.Mock(return_value=process))
        self.assertEqual(first["tools"], ["one"])
        process.kill.assert_called()
        process = mock.Mock(stdout=iter(["no json\n"]))
        with self.assertRaises(model_call.ModelCallError):
            model_call.first_event(popen=mock.Mock(return_value=process))

    def test_a_stream_call_gives_its_process_to_the_caller(self):
        process = model_call.start(self.folder.name, stream=True)
        out, _ = process.communicate("the prompt")
        args = self.seen()["args"]
        self.assertEqual(args[args.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", args)
        self.assertEqual(json.loads(out)["result"], "the answer")
        self.assertEqual(self.rows(), [], "the caller of a stream writes the record")

    def test_each_call_writes_one_line_of_the_token_record(self):
        model_call.ask("the prompt", source="scorer")
        model_call.ask("the prompt", source="titles", model="other-model")
        first, second = self.rows()
        self.assertEqual((first["source"], first["model"]),
                         ("scorer", settings.DEFAULTS["computer.models.default"]))
        self.assertEqual((second["source"], second["model"]), ("titles", "other-model"))
        self.assertEqual([first[key] for key in model_call.KEYS], [11, 7, 0, 5])
        self.assertEqual(first["cost_usd"], 0.5)
        self.assertRegex(first["time"], r"^\d{4}-\d\d-\d\dT")

    def test_a_failed_call_raises_and_its_tokens_are_recorded(self):
        with self.assertRaises(model_call.ModelCallError):
            model_call.ask("exit")
        self.assertEqual(self.rows(), [])
        with self.assertRaises(model_call.ModelCallError) as caught:
            model_call.ask("error")
        self.assertIn("API key is not passed", str(caught.exception))
        self.assertEqual(len(self.rows()), 1)

    def test_a_call_with_no_answer_in_time_raises(self):
        process = mock.Mock()
        process.communicate.side_effect = [subprocess.TimeoutExpired("x", 1), ("", "")]
        with mock.patch.object(model_call, "start", return_value=process):
            with self.assertRaises(model_call.ModelCallError):
                model_call.ask("the prompt", seconds=1)
        process.kill.assert_called_once()

    def test_the_command_reads_the_prompt_and_prints_the_answer(self):
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, MODULE), "--source", "timer"],
                              input="the prompt", capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout, "the answer\n")
        self.assertEqual(self.seen()["prompt"], "the prompt")
        self.assertEqual([row["source"] for row in self.rows()], ["timer"])
        failed = subprocess.run([sys.executable, "-B", os.path.join(ROOT, MODULE)],
                                input="exit", capture_output=True, text=True)
        self.assertEqual((failed.returncode, failed.stdout), (1, ""))

    def other_program(self):
        """The user set a second program: a stand-in that prints its answer as text and reports no tokens."""
        program = os.path.join(self.folder.name, "other-agent")
        with open(program, "w", encoding="utf-8") as f:
            f.write(OTHER.format(python=sys.executable))
        os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
        self.assertIn("answered (1 word(s)); it reports no token count", model_call.set_program(
            "other-agent", ["run", "--model", "{model}"], ["run", "--shell", "--model", "{model}"]))

    def test_the_program_and_its_arguments_come_from_the_settings_and_claude_is_the_default(self):
        self.assertEqual((model_call.program(), model_call.other()), ("claude", False))
        self.assertIn("the model program claude answered (2 word(s)); its tokens are counted", model_call.set_program())
        self.other_program()
        self.assertEqual((model_call.program(), model_call.other()), ("other-agent", True))
        answer, usage = model_call.ask("the prompt", system="the system text", tools="", source="scoring")
        seen = self.seen()
        self.assertEqual((answer, usage["measured"], sum(usage[key] for key in model_call.KEYS)), ("ok", False, 0))
        self.assertEqual(seen["args"], ["run", "--model", settings.DEFAULTS["computer.models.default"]])
        self.assertEqual((seen["prompt"], seen["files"]), ("the system text\n\nthe prompt", []))
        self.assertNotIn("AFMAJ_PLANTED", seen["env"])  # the same filter: no value, no key and no token of the user
        self.assertFalse(model_call.NEVER & set(seen["env"]))
        self.assertNotIn("planted-key", seen["env"].values())
        with open(os.path.join(self.my, "logs", model_call.RECORD), encoding="utf-8") as f:
            row = json.loads(f.read().splitlines()[-1])
        self.assertEqual((row["source"], row["measured"], row["input_tokens"]), ("scoring", False, 0))

    def test_the_command_saves_two_lists_as_json_and_a_failed_test_call_leaves_the_old_program(self):
        def command(*args):
            return subprocess.run([sys.executable, "-B", os.path.join(ROOT, MODULE), "program", *args], capture_output=True, text=True)

        def saved():
            return [settings._value(settings._load("computer"), name.split(".")[1:])
                    for name in (model_call.PROGRAM, model_call.ARGUMENTS, model_call.AGENT_ARGUMENTS)]
        broken = command("no-such-agent", '["run"]', '["run", "--shell"]')  # the first program of the user, and it fails
        self.assertEqual((broken.returncode, broken.stdout, saved()), (1, "", [None, None, None]))
        self.other_program()
        done = command("other-agent", '["run", "--fast", "{model}"]', '["run", "--shell", "a, b"]')
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("the model program other-agent answered (1 word(s))", done.stdout)
        self.assertEqual(self.seen()["args"], ["run", "--fast", settings.DEFAULTS["computer.models.default"]])
        good = ["other-agent", ["run", "--fast", "{model}"], ["run", "--shell", "a, b"]]
        self.assertEqual(saved(), good)
        for args in (("no-such-agent", '["x"]', '["y"]'),  # cannot be started
                     ("false", '["x"]'),  # starts, and gives no answer
                     ("other-agent", '["x"', '["y"]')):  # the list is no JSON
            failed = command(*args)
            self.assertEqual((failed.returncode, failed.stdout, saved()), (1, "", good), args)
            self.assertIn("The program and the arguments from before this command are saved again", failed.stderr, args)
        self.assertNotIn("saved again", command("other-agent", '["run"]').stderr)
        self.assertEqual(saved(), ["other-agent", ["run"], good[2]])

    def test_a_scoring_call_a_title_list_call_and_a_search_agent_run_with_the_second_program(self):
        import job_agent_sources  # here: only this test needs the three callers
        import job_aliases
        import job_scorer
        self.other_program()
        self.assertEqual(job_scorer._ask("the rules", "the ad", "small-model")[0], "ok")
        self.assertEqual(self.seen()["args"], ["run", "--model", "small-model"])
        self.assertEqual(job_aliases.model_ask("the titles"), "ok")
        log = os.path.join(self.folder.name, "agent_tokens.jsonl")
        quiet = mock.Mock(return_value=mock.Mock(returncode=0, stdout="", stderr=""))
        text = job_agent_sources.claude_agent("agent task", 9555, None, log, run=quiet, source="agent:x", ceiling=10)
        self.assertEqual(text, "ok")  # each line that the program printed
        seen = self.seen()
        self.assertEqual(seen["args"], ["run", "--shell", "--model", settings.DEFAULTS["computer.models.default"]])
        self.assertNotIn("Bash", " ".join(seen["args"]))  # no list of tools of the default program is passed
        self.assertFalse(model_call.NEVER & set(seen["env"]))
        with open(log, encoding="utf-8") as f:
            row = json.loads(f.read().splitlines()[-1])
        self.assertEqual((row["source"], row["measured"]), ("agent:x", False))

    def test_the_second_program_needs_its_arguments_and_gets_no_call_with_the_connections_of_the_account(self):
        settings.set(model_call.PROGRAM, "other-agent")
        with self.assertRaisesRegex(model_call.ModelCallError, "computer.models.arguments"):
            model_call.ask("the prompt")
        with self.assertRaisesRegex(model_call.ModelCallError, "needs the program claude"):
            model_call.ask("the prompt", connections=True)
        with self.assertRaisesRegex(model_call.ModelCallError, "needs the program claude"):
            model_call.first_event()
        failed = subprocess.run([sys.executable, "-B", os.path.join(ROOT, MODULE), "program"], capture_output=True, text=True)
        self.assertEqual((failed.returncode, failed.stdout), (1, ""))
        self.assertIn("the model program gave no answer", failed.stderr)

    def test_one_function_only_starts_a_model_call(self):
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout.splitlines()
        found = {}
        for path in listed:
            try:
                with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            lines = [text.count("\n", 0, match.start()) + 1 for match in CALL.finditer(text)]
            if lines:
                found[path] = lines
        self.assertEqual(list(found), [MODULE])
        with open(os.path.join(ROOT, MODULE), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        start = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "start")
        self.assertEqual(len(found[MODULE]), 1)
        self.assertTrue(start.lineno <= found[MODULE][0] <= start.end_lineno)


if __name__ == "__main__":
    unittest.main()
