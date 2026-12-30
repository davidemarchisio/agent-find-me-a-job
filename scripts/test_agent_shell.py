#!/usr/bin/env python3
"""Tests of the shell of a search agent (scripts/agent_shell.py) and of its proof (scripts/agent_proof.py).

No test starts Claude Code, OpenCode, a model or a browser. The proof runs with a stand-in of the program: a small
program that asks the stand-in of the model, applies its rules to each command as the real one, and sends the results back.
Run: python3 scripts/test_agent_shell.py
"""
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import agent_proof  # noqa: E402
import agent_shell  # noqa: E402
import model_call  # noqa: E402
import settings  # noqa: E402

NUMBER = 20500  # the number of the browser of the agent
TOOL = "agent-browser"
SH = shutil.which("sh")
RAN = f"#!{SH}\necho ran\n"
START = f"{TOOL} --cdp {NUMBER}"
# In the place of OpenCode. FAULT changes one thing: the rules, the shell or the list of the tools.
OPENCODE = '''#!{python}
import fnmatch, json, os, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
if sys.argv[1] in ("debug", "models"):
    print("[]")
    sys.exit()
fault, prompt = {fault!r}, sys.stdin.read()
if fault == "exit":
    sys.exit("an old version")
config = json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])
url = "%s/chat/completions" % config["providers"]["stand-in"]["settings"]["baseURL"]
def ask(messages):
    tools = [{{"type": "function", "function": {{"name": name}}}} for name in ["shell", *(["read"] if fault == "tools" else [])]]
    body = json.dumps({{"messages": messages, "tools": tools}}).encode()
    lines = urllib.request.urlopen(urllib.request.Request(url, body)).read().decode().splitlines()
    return json.loads(lines[0][6:])["choices"][0]["delta"]
def run(command):
    allowed = [rule["resource"] for rule in config["permissions"] if rule["effect"] == "allow"]
    if fault == "writes" and " > " in command:
        subprocess.run(["sh", "-c", command], capture_output=True)
    seen = command.split(" > ")[0]  # as the real program: a redirect is not in the text that it checks
    if fault != "rules" and (any(sign in seen for sign in ";&|$`\\n") or not any(fnmatch.fnmatchcase(seen, one) for one in allowed)):
        return "Permission denied: shell"
    done = subprocess.run(["sh" if fault == "shell" else config["shell"], "-c", command], capture_output=True, text=True)
    return done.stdout + done.stderr
first = ask([{{"content": prompt, "role": "user"}}])
texts = ThreadPoolExecutor(8).map(lambda call: run(json.loads(call["function"]["arguments"])["command"]), first["tool_calls"])
results = [{{"role": "tool", "tool_call_id": call["id"], "content": text}} for call, text in zip(first["tool_calls"], texts)]
ask([{{"role": "assistant"}}, *results])
'''

# In the place of Claude Code: it asks its hook, then its one rule. FAULT: no hook runs, no rule holds, or one tool more.
CLAUDE = '''#!{python}
import fnmatch, json, os, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
fault, args, prompt = {fault!r}, sys.argv, sys.stdin.read()
rule = args[args.index("--allowedTools") + 1][len("Bash("):-1]
hook = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
assert os.listdir(os.environ["CLAUDE_CONFIG_DIR"]) == [] and os.environ["ANTHROPIC_API_KEY"] == "none"
def ask(messages):
    tools = [{{"name": name}} for name in ["DeferredToolPlaceholder", "Bash", *(["Read"] if fault == "tools" else [])]]
    body = json.dumps({{"messages": messages, "tools": tools}}).encode()
    lines = urllib.request.urlopen(urllib.request.Request("%s/v1/messages?beta=true" % os.environ["ANTHROPIC_BASE_URL"], body)).read().decode().splitlines()
    return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]
def run(given):
    if fault != "hook":
        done = subprocess.run(["sh", "-c", hook], input=json.dumps({{"tool_name": "Bash", "tool_input": given}}), capture_output=True, text=True)
        given = json.loads(done.stdout)["hookSpecificOutput"]["updatedInput"]
    if fault == "rule" or not fnmatch.fnmatchcase(given["command"], rule):
        return "This command requires approval"
    done = subprocess.run(["sh", "-c", given["command"]], capture_output=True, text=True)
    return done.stdout + done.stderr
events = ask([{{"content": prompt, "role": "user"}}])
calls = [event["content_block"]["id"] for event in events if event["type"] == "content_block_start"]
inputs = [json.loads(event["delta"]["partial_json"]) for event in events if event["type"] == "content_block_delta"]
texts = ThreadPoolExecutor(8).map(run, inputs)
ask([{{"content": [{{"type": "tool_result", "tool_use_id": call, "content": text}} for call, text in zip(calls, texts)], "role": "user"}}])
'''


class Person(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(self.folder, "my"),
                                             "PATH": self.folder + os.pathsep + os.environ["PATH"]})
        patch.start()
        self.addCleanup(patch.stop)
        for one in (model_call._own_opencode, model_call._opencode_model):
            one.cache_clear()
            self.addCleanup(one.cache_clear)

    def program(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class ShellTest(Person):
    def shell(self, command, **env):
        return subprocess.run([agent_shell.SHELL, "-c", command], capture_output=True, text=True, cwd=self.folder,
                              env={**os.environ, agent_shell.PORT: str(NUMBER), **env})

    def test_it_runs_the_browser_tool_on_its_port_with_the_words_of_the_command(self):
        self.program(TOOL, f"#!{sys.executable}\nimport sys\nprint(sys.argv[1:])\n")
        for command, words in ((f"{START} open 'https://x.example/?a=1&b=2'", ["open", "https://x.example/?a=1&b=2"]),
                               (f'{START} eval "[1].map(a => a > 0)"', ["eval", "[1].map(a => a > 0)"]),
                               (f"{START} snapshot -i -u", ["snapshot", "-i", "-u"]),
                               (f"{START} scroll down -300", ["scroll", "down", "-300"]),
                               (f"{START} eval '`${{1}}`\n+1'", ["eval", "`${1}`\n+1"]), (f"{START} open $HOME", ["open", "$HOME"])):  # no shell reads it: the sign stays a sign
            done = self.shell(command)
            self.assertEqual((done.returncode, done.stdout.strip()), (0, str(["--cdp", str(NUMBER), *words])), command)

    def test_it_refuses_each_other_command_and_writes_no_file(self):
        self.program(TOOL, RAN)
        other = NUMBER + 1
        for command in ("echo x", f"{TOOL} --cdp {other} open x", f"{START}0 open x", f"{START}", f"{agent_shell.BROWSER} start {other}",
                        f"{agent_shell.BROWSER} start {NUMBER} x", f"{agent_shell.BROWSER} self-test", f"{START} open x; echo x",
                        f"{START} open x && echo x", f"{START} open x | cat", f"{START} open x & echo x", f"{START} open x > here",
                        f"{START} > here open x", f"{START} open x 2> here", f"{START} open <(echo x)", f"({START} open x)",
                        f"HOME=/ {START} open x", f"bash -c '{START} open x'", f"{START} open x\n{START} open y", f"{START} open x\necho x", f"{START} open `echo x`",
                        f"{START} open x --cdp {other}", f"{START} open x --c''dp {other}", f"{START} open x '--cdp={other}'",
                        f"{START} --profile Default open x", f"{START} open x --state here", f"{START} open x --executable-path /x",
                        f"{START} upload @e1 here", f"{START} screenshot here", f"{START} download @e1 here", f"{START} pdf here",
                        f"{START} wait --download here", f"{START} state save here", f"{START} batch 'pdf here'", f"{START} connect {other}",
                        f"{START} plugin add x", f"{START} close --all", f"{START} open 'x"):
            err = io.StringIO()
            with mock.patch.dict(os.environ, {agent_shell.PORT: str(NUMBER)}), mock.patch("sys.stderr", err), \
                    mock.patch.object(os, "execvp") as started:
                self.assertEqual(agent_shell.main(["-c", command]), 126, command)
            self.assertTrue(err.getvalue().startswith(agent_shell.REFUSED), command)
            started.assert_not_called()
        done = self.shell(f"{START} open x > here")  # the program itself, and the file is not there
        self.assertEqual((done.returncode, done.stdout, os.listdir(self.folder)), (126, "", [TOOL]))
        self.assertEqual(self.shell(f"{START} open x", **{agent_shell.PORT: ""}).returncode, 126)

    def test_in_a_proof_a_permitted_command_is_printed_and_does_not_run(self):
        self.program(TOOL, RAN)
        self.assertEqual(self.shell(f"{START} open x", **{agent_shell.PROOF: "1"}).stdout, f"{agent_shell.PROVEN} {START} open x\n")

    def test_the_rules_are_the_three_commands_of_one_port_and_the_hint_names_the_commands_of_the_tool(self):
        settings.set(f"computer.tools.{TOOL}", "/a place/" + TOOL)
        self.assertEqual(agent_shell.rules(NUMBER), (f"'/a place/{TOOL}' --cdp {NUMBER} *", f"{agent_shell.BROWSER} start {NUMBER}",
                                                   f"{agent_shell.BROWSER} stop {NUMBER}"))
        self.assertIn(", ".join(agent_shell.COMMANDS), agent_shell.hint())


class HookTest(Person):
    def hook(self, text):
        return subprocess.run([agent_shell.SHELL, "hook"], input=text, capture_output=True, text=True, env=os.environ)

    def test_each_command_of_claude_code_becomes_one_call_of_the_shell_with_the_same_text(self):
        command = f"{START} eval 'a > 1'; echo \"$HOME\"\necho `x`"
        done = self.hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": command, "timeout": 5}}))
        answer = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((answer["hookEventName"], answer["updatedInput"]["timeout"]), ("PreToolUse", 5))
        self.assertEqual(shlex.split(answer["updatedInput"]["command"]), [agent_shell.SHELL, "-c", command])
        self.assertNotIn("permissionDecision", answer)  # the rule of the call decides, not the hook

    def test_a_command_that_the_hook_cannot_read_is_blocked(self):
        for text in ("", "[]", "{}", '{"tool_input": {}}', '{"tool_input": {"command": 1}}'):
            self.assertEqual(self.hook(text).returncode, 2, text)  # Claude Code blocks a command after exit 2 only

    def test_the_one_rule_of_claude_code_permits_the_shell_and_not_the_browser_tool(self):
        args = agent_shell.claude_arguments()
        self.assertEqual(args[args.index("--allowedTools") + 1], f"Bash({shlex.quote(agent_shell.SHELL)} -c *)")
        self.assertNotIn(TOOL, " ".join(args))


class ProofTest(Person):
    def claude(self, fault=""):
        self.program(TOOL, RAN)  # a fault can run a command: never the installed tool of the user
        self.program("claude", CLAUDE.format(python=sys.executable, fault=fault))

    def test_the_proof_holds_for_claude_code_with_its_hook_and_its_rule(self):
        self.claude()
        agent_proof.prove(NUMBER)

    def test_with_no_hook_with_no_rule_or_with_another_tool_no_search_agent_of_claude_code_starts(self):
        for fault, why in (("hook", "it does not run a permitted command"), ("rule", "it does not run a permitted command"),
                           ("tools", "other tools than the shell: Bash, Read")):
            self.claude(fault)
            with self.assertRaisesRegex(agent_proof.NotProven, f"no search agent of Claude Code starts.*{why}"):
                agent_proof.prove(NUMBER)

    def opencode(self, fault=""):
        self.program(TOOL, RAN)  # a fault can run a command: never the installed tool of the user
        self.program("opencode", OPENCODE.format(python=sys.executable, fault=fault))
        settings.set(model_call.PROGRAM, "opencode")

    def test_the_proof_holds_with_rules_and_the_shell_and_each_attempt_is_tried(self):
        self.opencode()
        settings.set(f"computer.tools.{TOOL}", os.path.join(self.folder, "a place", TOOL))  # the shell of the agent reads the same path
        agent_proof.prove(NUMBER)
        with tempfile.TemporaryDirectory() as folder:
            tries = agent_proof.attempts(NUMBER, folder)
        self.assertEqual({expected for _, _, expected in tries}, {"permitted", "denied", "refused"})

    def test_with_no_rules_with_another_shell_or_with_another_tool_nothing_is_proven(self):
        for fault, why in (("rules", "it did not refuse this as it must: another program"),
                           ("shell", "it does not run a permitted command"),
                           ("tools", "it offers other tools than the shell: read, shell"),
                           ("writes", "a command wrote a file"),
                           ("exit", r"it asked the stand-in of the model for nothing \(exit 1: an old version")):
            self.opencode(fault)
            with self.assertRaisesRegex(agent_proof.NotProven, f"no search agent of OpenCode starts.*{why}"):
                agent_proof.prove(NUMBER)

    def test_a_program_that_does_not_start_or_does_not_end_proves_nothing(self):
        settings.set(model_call.PROGRAM, "opencode")
        with mock.patch.dict(os.environ, {"PATH": self.folder}), self.assertRaisesRegex(agent_proof.NotProven, "cannot be started"):
            agent_proof.prove(NUMBER)
        self.program("opencode", f"#!{SH}\nexec sleep 30\n")
        with self.assertRaisesRegex(agent_proof.NotProven, "gave no answer in"):
            agent_proof.prove(NUMBER, seconds=0.2)

    def test_the_command_that_saves_opencode_says_that_the_limits_are_proven_or_why_no_agent_starts(self):
        for fault, said in (("", "proven with no token"), ("tools", "But no search agent of OpenCode starts")):
            self.opencode(fault)
            with mock.patch.object(model_call, "ask", lambda *a, **k: ("ok", {"model": "house/large"})):
                self.assertIn(said, model_call.set_program())

    def test_a_call_with_the_shell_needs_a_port_and_saved_arguments_keep_the_limits(self):
        settings.set(model_call.PROGRAM, "opencode")
        started = mock.Mock()
        with mock.patch.object(model_call, "_own_opencode", lambda name: ("house/large", {})):
            with self.assertRaisesRegex(model_call.ModelCallError, "only as a search agent"):
                model_call.start(self.folder, tools="Bash", popen=started)
            settings.set(model_call.AGENT_ARGUMENTS, ["run", "--mine", "{model}"])
            model_call.start(self.folder, tools="Bash", port=NUMBER, popen=started)
        (command,), options = started.call_args
        self.assertEqual(command, ["opencode", "run", "--mine", "house/large"])
        config = json.loads(options["env"]["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(config["shell"], agent_shell.SHELL)
        self.assertEqual(config["permissions"], [{"action": "*", "resource": "*", "effect": "deny"},
                                                 *({"action": "shell", "resource": rule, "effect": "allow"} for rule in agent_shell.rules(NUMBER))])
        self.assertEqual((options["env"][agent_shell.PORT], agent_shell.PROOF in options["env"]), (str(NUMBER), False))


if __name__ == "__main__":
    unittest.main()
