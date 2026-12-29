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
- No tool, but the ones that the caller names.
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

The program is the setting computer.models.program: `claude` when the computer file names none. For
another program the computer file gives the arguments, and this file knows no name of a program:
- computer.models.arguments         the arguments of a call with no tool (scoring, the title list, an alert email)
- computer.models.agent_arguments   the arguments of a call that runs shell commands (a search agent in a browser)
In an argument, {model} is replaced by the model name. The prompt goes to the standard input of the
program, with the system text before it, and the answer is all that the program prints. The rules
above hold with these limits: the environment is filtered in the same way, so no key and no token of
the user is passed, and the program logs in from its own file in the home folder; the lists of tools
are options of `claude`, so the arguments of the user must give the other program no tool for a call
with no tool; a call with `connections` and first_event() need `claude` and raise for another program.
Another program reports no token count here: its line of the token record has zero tokens and the
mark "measured": false, and the run list shows "not measured".

Command: model_call.py program [NAME [ARGUMENTS [AGENT_ARGUMENTS]]]
         Save the program of the user (the two lists as JSON; `claude` needs none), make one small call
         with no tool, and print the result in one line. Exit 1: the call gave no answer, and the
         program and the arguments from before are saved again. With no name: test the saved program.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
import settings  # noqa: E402

ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "TERM", "TMPDIR", "XDG_RUNTIME_DIR",
       "CLAUDE_CONFIG_DIR", "WSLENV", "WSL_DISTRO_NAME", "WSL_INTEROP"}
NEVER = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}  # no caller can pass a login value
KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
RECORD = "model-calls.jsonl"
CLAUDE = "claude"  # the program of a call when the computer file names none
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


def _other_command(model, tools):
    """The command line of another program: its name and the arguments of the computer file."""
    name = AGENT_ARGUMENTS if tools else ARGUMENTS
    try:
        arguments = settings.get(name)
    except settings.SettingsError:
        raise ModelCallError(f"the computer file names the program of the model calls and not its arguments: {name}") from None
    return [program(), *(one.replace("{model}", model_name(model)) for one in arguments)]


def start(folder, *, model=None, tools="", allowed="", denied="", connections=False, system=None, stream=False,
          more_env=(), popen=subprocess.Popen, **options):
    """Start one model call in `folder` and return its process. The prompt goes to its standard input.

    `folder` is an empty folder of the caller: the call reads no project file there.
    `tools` and `allowed` are the lists of the program, with commas. With `stream` the output
    is one JSON line for each event; else it is one JSON value at the end.
    With `connections` the call gets the settings of the user and so the connections of the account;
    `denied` is the list of deny rules, with commas.
    """
    if other():
        if connections:
            raise ModelCallError(f"a call with the connections of the account needs the program {CLAUDE}")
        return popen(_other_command(model, tools), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=folder,
                     env=environment(more_env), **options)
    command = ["claude", "-p", "--model", model_name(model),
               "--output-format", "stream-json" if stream else "json", "--tools", tools]
    if stream:
        command.append("--verbose")
    if allowed:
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
    return popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=folder,
                 env=environment(more_env), **options)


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
        for field, value in zip(before, (name, arguments, agent_arguments)):
            if value:
                settings.set(field, value)
        answer, _ = ask("Answer with the one word: ok", source="program-test", seconds=120)
    except BaseException:  # also a stop by the user: a program that gave no answer would fail each later call
        for field, value in before.items():
            settings.clear(field) if value is None else settings.set(field, value)
        raise
    counted = "it reports no token count: the run list shows \"not measured\"" if other() else "its tokens are counted"
    return f"the model program {program()} answered ({len(answer.split())} word(s)); {counted}"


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
