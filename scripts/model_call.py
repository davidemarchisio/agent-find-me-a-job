#!/usr/bin/env python3
"""The one place that starts a model call.

Python:  ask(prompt, system=None, source="")   one call to its end: the answer and its token counts
         start(folder, ...)                    the process of one call, for a caller that reads its stream
         record(source, usage, cost, model)    one line in the token record
         first_event(...)                      what a call can see: its tools and its connections, with no answer
Command: model_call.py [--source NAME] [--model NAME] [--tools LIST] [--allowed LIST]
         The prompt comes on standard input, the answer goes to standard output.

Each call runs filtered:
- No settings, no project file, no skill, no hook, no MCP server, no saved session, no memory.
- No tool, but the ones that the caller names. A search agent gets the shell only, with the commands of its own
  browser: a hook of this system and one rule send each command to scripts/agent_shell.py.
- One exception, for a caller that asks for `connections`: the connections of the account of the user (mail,
  calendar) load only with the settings file of the user. Such a call gets that file, with its hooks and its
  plugins. It still gets no project file and no saved session, each tool that the caller does not name is
  refused, and the caller passes deny rules for the tools that a rule of that file could permit.
- Few environment values: the names of ENV, the language values (LC_*) and the names that the caller
  of start() adds, never a name of NEVER. A page or an ad
  is untrusted text, and it could make a model send any other value out.
- The API key and the login tokens of the user are never passed, to no call. The program logs in from its own
  file in the home folder, so the user must be logged in with a plan.

The model name is the setting computer.models.default when the caller gives none: the value of the
computer file, or the one of the default block of scripts/settings.py.
The token record is the file model-calls.jsonl in the logs folder of the personal folder.

The program is the setting computer.models.program: `claude` when the computer file names none.

OpenCode (`opencode`) needs no arguments of the user: this file holds them. Such a call gets a configuration of
its own (opencode_environment) and the login of the user, which OpenCode reads from its own data folder:
- An empty configuration folder: no plugin, no connection, no instruction file, no memory, no skill and no agent of
  the user, and no file of a project. Each tool is denied by a rule. A search agent gets the shell only, with the
  commands of its own browser: the rules of OpenCode, and scripts/agent_shell.py as its shell. scripts/agent_proof.py
  proves both before each search.
- The model is the one that the user has in OpenCode. A name of the settings counts only when it has the form
  provider/model and OpenCode knows it: `sonnet` is no name there.
- OpenCode reports its tokens and its cost, so they are in the record and the limits of the user hold.
- What this file cannot switch off: the managed settings that a company sets for a computer or an account,
  and the session, which OpenCode keeps in its own database. It is stored as archived.

For each other program, and for a user of OpenCode with saved arguments, the computer file gives the arguments:
- computer.models.arguments         the arguments of a call with no tool (scoring, the title list, an alert email)
- computer.models.agent_arguments   the arguments of a call that runs shell commands (a search agent in a browser)
In an argument, {model} is replaced by the model name. The prompt goes to the standard input of the
program, with the system text before it, and the answer is all that the program prints. The rules
above hold with these limits: the environment is filtered in the same way, so no key and no token of
the user is passed, and the program logs in from its own file in the home folder; the lists of tools
are options of `claude`, so the arguments of the user must give the other program no tool for a call
with no tool; a call with `connections` and first_event() need `claude` and raise for another program.
Such a program reports no token count here: its line of the token record has zero tokens and the
mark "measured": false, and the run list shows "not measured".

Command: model_call.py program [NAME [ARGUMENTS [AGENT_ARGUMENTS]]]
         Save the program of the user (the two lists as JSON; `claude` and `opencode` need none), make one small call
         with no tool, and print the result in one line. Exit 1: the call gave no answer, and the
         program and the arguments from before are saved again. With no name: test the saved program.
"""
import argparse
import datetime
import functools
import json
import os
import subprocess
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
import agent_shell  # noqa: E402
import settings  # noqa: E402

ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "TERM", "TMPDIR", "XDG_RUNTIME_DIR",
       "CLAUDE_CONFIG_DIR", "WSLENV", "WSL_DISTRO_NAME", "WSL_INTEROP"}
NEVER = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}  # no caller can pass a login value
KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
RECORD = "model-calls.jsonl"
CLAUDE = "claude"  # the program of a call when the computer file names none
OPENCODE = "opencode"  # the second program that needs no arguments of the user
OPENCODE_ARGUMENTS = ["run", "--standalone", "--archived", "--title", "agent-find-me-a-job", "--format", "json", "--auto"]
CHAT = "@opencode/ai/providers/deepseek"  # a form of the requests that OpenCode has: it speaks so to the stand-in, at the address of it
STAND_IN = "stand-in"  # the name of the provider and of the model of a proof (scripts/agent_proof.py)
OPENCODE_ENV = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")  # where its login is
PROGRAM, ARGUMENTS, AGENT_ARGUMENTS = "computer.models.program", "computer.models.arguments", "computer.models.agent_arguments"
SECONDS = 900  # one call with no stream gets this time
LOCK = threading.Lock()  # calls in threads write one record


class ModelCallError(Exception):
    """A model call that gave no answer."""


def environment(more=()):
    """The environment of a call: the names of ENV, the language values and the names in `more`."""
    names = (ENV | set(more)) - NEVER
    return {**{k: v for k, v in os.environ.items() if k in names or k.startswith("LC_")},
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def model_name(model=None):
    return model or settings.get("computer.models.default")


def program():
    """The program of the model calls: the one of the computer file, or CLAUDE."""
    return _saved(PROGRAM) or CLAUDE


def other():
    """True when the user set another program than CLAUDE: its calls report no token count."""
    return program() != CLAUDE


def opencode():
    """True when the program of the model calls is OpenCode."""
    return os.path.basename(program()) == OPENCODE


def shipped(agent=False):
    """True when the program is OpenCode and the user saved no arguments for this kind of call: this file has them, and
    it reads the tokens of the call. agent: a call of a search agent."""
    return opencode() and not _saved(AGENT_ARGUMENTS if agent else ARGUMENTS)


def opencode_model(model=None):
    """The name of the model of a call of OpenCode, for the records."""
    return _opencode_model(program(), model_name(model)) or OPENCODE


def _look(arguments, content, folder=None):
    """The output of a command of OpenCode that starts no model. It gets the filtered environment, and it raises when it fails."""
    with tempfile.TemporaryDirectory() as empty:
        env = {**environment(OPENCODE_ENV), "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_CLAUDE_CODE": "1",
               "OPENCODE_CONFIG_CONTENT": json.dumps(content), **({"OPENCODE_CONFIG_DIR": folder} if folder else {})}
        try:
            done = subprocess.run([program(), *arguments, "--standalone"], cwd=empty, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise ModelCallError(f"opencode {arguments[0]} gave no answer in 60 seconds") from None
    if done.returncode:
        raise ModelCallError(f"opencode {arguments[0]} ended with exit {done.returncode}: {done.stderr.strip()[-200:]}")
    return done.stdout


@functools.lru_cache(maxsize=1)
def _own_opencode(name):
    """(the model, the providers) of the configuration of the user in OpenCode. Nothing else of it is taken, and no
    plugin and no connection of it starts here. OpenCode prints each key in it as "***"."""
    quiet = {"plugins": ["-*"], "policies": [{"action": "mcp.use", "resource": "*", "effect": "deny"}]}
    try:
        found = [entry.get("info") or {} for entry in json.loads(_look(["debug", "config"], quiet))]
    except (ValueError, AttributeError, TypeError):
        raise ModelCallError("opencode debug config gave no list of the configuration: OpenCode 2 is needed") from None
    model, providers = None, {}
    for info in found:  # from the lowest to the highest priority
        one = info.get("model")
        model = f"{one['providerID']}/{one['model']}" if isinstance(one, dict) else one or model
        providers.update(info.get("providers") or {})
    return model, providers


@functools.lru_cache(maxsize=8)
def _opencode_model(name, wanted):
    """The model of a call of OpenCode: the wanted one when it has the form provider/model and OpenCode knows it, else
    the one of the user. None: the user named none, and OpenCode takes its own default."""
    own, providers = _own_opencode(name)
    if "/" in wanted and wanted != own:
        with tempfile.TemporaryDirectory() as folder:
            if wanted in _look(["models"], {"providers": _open(providers)}, folder).split():
                return wanted
    return own


def _open(providers):
    """The providers that hold no key: a key never goes through the environment of a call."""
    return {name: one for name, one in providers.items() if "***" not in json.dumps(one)}


def opencode_environment(folder, model, port=None, stand_in=None):
    """The environment of one call of OpenCode. `folder` is an empty folder: it takes the place of the configuration
    folder of the user, with its plugins, connections, instructions, skills and agents. With no `port` the call has no
    tool. `port`: a search agent, with the commands of its browser. `stand_in`: the address that takes the place of the
    model in a proof, and then no command runs."""
    provider = (model or "").split("/")[0]
    if stand_in:
        own = {STAND_IN: {"package": CHAT, "models": {STAND_IN: {"name": STAND_IN}}, "settings": {"apiKey": "none", "baseURL": f"{stand_in}/v1"}}}
    else:
        own = _open(_own_opencode(program())[1])
    commands = agent_shell.rules(port) if port else ()
    content = {"update": "disable", "snapshots": False,
               "permissions": [{"action": "*", "resource": "*", "effect": "deny"},  # the last rule that matches counts
                               *({"action": "shell", "resource": one, "effect": "allow"} for one in commands)],
               **({"shell": agent_shell.SHELL} if port else {}),
               "policies": [{"action": action, "resource": "*", "effect": "deny"} for action in ("mcp.use", "skill.use")],
               **({"providers": {provider: own[provider]}} if provider in own else {})}
    return {**environment(OPENCODE_ENV), "OPENCODE_CONFIG_DIR": folder, "OPENCODE_CONFIG_CONTENT": json.dumps(content),
            "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_CLAUDE_CODE": "1",
            **({agent_shell.PORT: str(port)} if port else {}), **({agent_shell.PROOF: "1"} if stand_in else {})}


def opencode_event(line):
    """What one line of the output of OpenCode says: {"text"}, {"usage", "cost"}, {"error"}, or {} for each other line."""
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    event = event if isinstance(event, dict) else {}
    part = event.get("part") if isinstance(event.get("part"), dict) else {}
    if event.get("type") == "text" and isinstance(part.get("text"), str):
        return {"text": part["text"]}
    if event.get("type") == "step_finish" and isinstance(part.get("tokens"), dict):
        tokens = part["tokens"]
        cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
        whole = lambda n: n if type(n) is int else 0  # noqa: E731
        return {"usage": dict(zip(KEYS, (whole(tokens.get("input")), whole(tokens.get("output")) + whole(tokens.get("reasoning")),
                                         whole(cache.get("write")), whole(cache.get("read"))))),
                "cost": part["cost"] if type(part.get("cost")) in (int, float) else None}
    if event.get("type") == "error":
        error = event.get("error")
        return {"error": str(error.get("message") if isinstance(error, dict) else error)[:300]}
    return {}


def _other_command(model, tools):
    """The command line of another program: its name and the arguments of the computer file."""
    name = AGENT_ARGUMENTS if tools else ARGUMENTS
    try:
        arguments = settings.get(name)
    except settings.SettingsError:
        raise ModelCallError(f"the computer file names the program of the model calls and not its arguments: {name}") from None
    return [program(), *(one.replace("{model}", model_name(model)) for one in arguments)]


def start(folder, *, model=None, tools="", allowed="", denied="", connections=False, system=None, stream=False,
          more_env=(), port=None, stand_in=None, popen=subprocess.Popen, **options):
    """Start one model call in `folder` and return its process. The prompt goes to its standard input.

    `folder` is an empty folder of the caller: the call reads no project file there.
    `tools` and `allowed` are the lists of the program, with commas. With `stream` the output
    is one JSON line for each event; else it is one JSON value at the end.
    With `connections` the call gets the settings of the user and so the connections of the account;
    `denied` is the list of deny rules, with commas.
    `port` is the port of the browser of a search agent. Claude Code and OpenCode then run the commands of that browser
    only, through scripts/agent_shell.py, and `allowed` does not count.
    `stand_in` is for scripts/agent_proof.py only: the address that takes the place of the model.
    """
    if other():
        if connections:
            raise ModelCallError(f"a call with the connections of the account needs the program {CLAUDE}")
        if (opencode() if tools else shipped()):  # saved arguments never take the limits of a search agent away
            if tools and not port:
                raise ModelCallError("OpenCode gets a tool only as a search agent, with the port of its browser")
            model = f"{STAND_IN}/{STAND_IN}" if stand_in else _opencode_model(program(), model_name(model))
            command = ([program(), *OPENCODE_ARGUMENTS, *(["--model", model] if model else [])] if shipped(bool(tools))
                       else _other_command(model, tools))
            own = opencode_environment(tempfile.mkdtemp(prefix="opencode-", dir=folder), model, port, stand_in)
            # the shell of a search agent reads the path of the browser tool from the personal folder
            env = environment((*more_env, settings.VARIABLE) if port else more_env)
            return popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=folder, env={**env, **own}, **options)
        return popen(_other_command(model, tools), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=folder,
                     env=environment(more_env), **options)
    command = ["claude", "-p", "--model", model_name(model),
               "--output-format", "stream-json" if stream else "json", "--tools", tools]
    if stream:
        command.append("--verbose")
    env = environment(more_env)
    if port:
        command += agent_shell.claude_arguments()
        env = {**environment((*more_env, settings.VARIABLE)), agent_shell.PORT: str(port)}
        if stand_in:  # an empty folder in the place of the login of the user: the proof sends no key and no token
            env |= {agent_shell.PROOF: "1", "ANTHROPIC_BASE_URL": stand_in, "ANTHROPIC_API_KEY": "none",
                    "CLAUDE_CONFIG_DIR": tempfile.mkdtemp(prefix="claude-", dir=folder),
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
    elif allowed:
        command += ["--allowedTools", allowed]
    if system:
        command += ["--system-prompt", system]
    if denied:
        command += ["--disallowedTools", denied]
    if connections:  # the mode of the call is fixed here, so that a mode of the settings of the user does not count
        command += ["--setting-sources", "user", "--permission-mode", "default"]
    else:
        command += ["--setting-sources", "", "--strict-mcp-config"]
    command += ["--no-session-persistence", "--disable-slash-commands"]
    return popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=folder, env=env, **options)


def record(source, usage, cost=None, model=None, log=None, measured=True):
    """Add one line to the token record: the time, the source, the model and the four token counts.
    measured=False: the program reported no count, and the line says so."""
    usage = usage if isinstance(usage, dict) else {}
    row = {"time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": source, "model": model_name(model),
           **{key: usage[key] if isinstance(usage.get(key), int) else 0 for key in KEYS}, "cost_usd": cost,
           **({} if measured else {"measured": False})}
    log = log or os.path.join(settings.path("logs"), RECORD)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with LOCK, open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return row


def first_event(*, model=None, tools="", connections=False, seconds=120, popen=subprocess.Popen):
    """The first event of a call: the names of its tools ("tools") and of its connections ("mcp_servers").
    The call is stopped at that event, before an answer."""
    if other():
        raise ModelCallError(f"the list of the tools of a call needs the program {CLAUDE}")
    with tempfile.TemporaryDirectory() as folder:
        process = start(folder, model=model, tools=tools, connections=connections, stream=True,
                        stderr=subprocess.DEVNULL, popen=popen)
        clock = threading.Timer(seconds, process.kill)
        clock.start()
        try:
            process.stdin.write("ok")
            process.stdin.close()
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("subtype") == "init":
                    return event
        finally:
            clock.cancel()
            process.kill()
            process.wait()
    raise ModelCallError("the model program named no tools")


def ask(prompt, *, system=None, model=None, tools="", allowed="", denied="", connections=False, source="",
        seconds=SECONDS, log=None):
    """Run one model call to its end. Returns (the answer text, the token counts). Writes the record."""
    with tempfile.TemporaryDirectory() as folder:
        process = start(folder, model=model, tools=tools, allowed=allowed, denied=denied, connections=connections,
                        system=system, stderr=subprocess.PIPE)
        plain = other()  # another program prints its answer as text and reports no token count
        try:
            out, err = process.communicate(f"{system}\n\n{prompt}" if plain and system else prompt, timeout=seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise ModelCallError(f"the model call gave no answer in {seconds} seconds") from None
    hint = (" (for a login error: the API key is not passed to a model call, log in with the program)"
            if NEVER & set(os.environ) else "")
    if shipped():
        return _opencode_answer(process.returncode, out, err, source, model, log)
    if plain:
        record(source, None, None, model, log, measured=False)
        if process.returncode or not out.strip():
            raise ModelCallError(f"the model call ended with exit {process.returncode} and "
                                 f"{'an' if out.strip() else 'no'} answer: {err.strip()[-300:]}")
        return out.strip(), {**dict.fromkeys(KEYS, 0), "measured": False}
    try:
        result = json.loads(out)
    except ValueError:
        result = None
    if isinstance(result, dict):  # a failed call used tokens too
        record(source, result.get("usage"), result.get("total_cost_usd"), model, log)
    if process.returncode or not isinstance(result, dict):
        raise ModelCallError(f"the model call ended with exit {process.returncode}: {err.strip()[-300:]}{hint}")
    if result.get("is_error") or not isinstance(result.get("result"), str):
        raise ModelCallError(f"the model call failed: {str(result.get('subtype'))[:80]}{hint}")
    return result["result"], {key: (result.get("usage") or {}).get(key, 0) for key in KEYS}


def _opencode_answer(code, out, err, source, model, log):
    """(the answer text, the token counts with the model and the cost) of one call of OpenCode. Writes the record."""
    events = [opencode_event(line) for line in out.splitlines()]
    usage = {key: sum(event["usage"][key] for event in events if "usage" in event) for key in KEYS}
    costs = [event["cost"] for event in events if event.get("cost") is not None]
    name = opencode_model(model)
    counted = any("usage" in event for event in events)
    if counted:  # a failed call used tokens too
        record(source, usage, sum(costs) if costs else None, name, log)
    text = "\n".join(event["text"] for event in events if "text" in event).strip()
    why = next((event["error"] for event in events if "error" in event), err.strip()[-300:])
    if code or not text:
        raise ModelCallError(f"the model call ended with exit {code} and {'an' if text else 'no'} answer: {why}")
    if not counted:
        record(source, None, None, name, log, measured=False)
        return text, {**usage, "measured": False}
    return text, {**usage, "model": name, "cost_usd": sum(costs) if costs else None}


def _saved(field):
    """The value of a field of the computer file, or None when the file has none."""
    try:
        return settings.get(field)
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return None


def set_program(name=None, arguments=None, agent_arguments=None):
    """Save the program of the user, when one is named, and make one small call with no tool: the line of the result.
    When the call or a value fails, the values from before are saved again, and the error goes to the caller."""
    before = {field: _saved(field) for field in (PROGRAM, ARGUMENTS, AGENT_ARGUMENTS)} if name else {}
    try:
        if name and os.path.basename(name) == OPENCODE and name != before[PROGRAM]:
            for field in (ARGUMENTS, AGENT_ARGUMENTS):  # the arguments of the program before are no arguments of OpenCode
                settings.clear(field)
        for field, value in zip(before, (name, arguments, agent_arguments)):
            if value:
                settings.set(field, value)
        answer, usage = ask("Answer with the one word: ok", source="program-test", seconds=120)
    except BaseException:  # also a stop by the user: a program that gave no answer would fail each later call
        for field, value in before.items():
            settings.clear(field) if value is None else settings.set(field, value)
        raise
    counted = "it reports no token count: the run list shows \"not measured\"" if usage.get("measured") is False else "its tokens are counted"
    model = f" with the model {usage['model']}" if usage.get("model") else ""
    return f"the model program {program()} answered{model} ({len(answer.split())} word(s)); {counted}{_agents()}"


def _agents():
    """For OpenCode: the end of the line of the result, about the search agents."""
    if not opencode():
        return ""
    import agent_proof  # here: that file needs this one
    return agent_proof.report()


def main(args):
    if args[:1] == ["program"] and len(args) <= 4:
        again = ". The program and the arguments from before this command are saved again" if args[1:] else ""
        try:
            print(set_program(*args[1:]))
        except (ModelCallError, settings.SettingsError) as error:
            print(f"the model program gave no answer: {error}{again}", file=sys.stderr)
            return 1
        except OSError as error:  # the text of the error holds a path: only its kind is printed
            print(f"the model program gave no answer: it cannot be started ({type(error).__name__}){again}", file=sys.stderr)
            return 1
        return 0
    parser = argparse.ArgumentParser(description="One model call: the prompt on standard input.")
    parser.add_argument("--source", default="", help="the name of the caller, for the token record")
    parser.add_argument("--model", help="default: the model of the settings")
    parser.add_argument("--tools", default="", help="the tools of the call, with commas; default: none")
    parser.add_argument("--allowed", default="", help="the tools that run with no question")
    options = parser.parse_args(args)
    try:
        answer, _ = ask(sys.stdin.read(), **vars(options))
    except (ModelCallError, settings.SettingsError) as error:
        print(f"model call: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"model call: the program or the record cannot be used ({type(error).__name__})", file=sys.stderr)
        return 1
    print(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
