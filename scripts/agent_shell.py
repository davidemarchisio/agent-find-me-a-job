#!/usr/bin/env python3
"""The shell of a search agent: it runs the commands of the browser of that agent, and nothing else.

Each command of an agent comes here as `agent_shell.py -c COMMAND`. scripts/model_call.py arranges that:
- OpenCode gives each command to the program that its configuration names as the shell. Its rules check a command
  before that, but they do not see a redirect: `... > FILE` passes them and writes the file.
- Claude Code has no such setting. It asks a hook before each command, and `agent_shell.py hook` changes the command
  into a call of this file. Its one rule permits only such a call. So a command that no hook changed does not run.
Here no shell reads the command. It is cut into words, and a sign such as > or $ has no meaning. Two commands are permitted:
- scripts/browser.sh start PORT, and stop PORT
- the browser tool with --cdp PORT and one of COMMANDS, with no other option than those of OPTIONS
PORT is the value AFMAJ_AGENT_PORT of the environment, which the agent cannot change. The commands of the browser
tool that read or write a file, start a program or take another browser are not in the list.

Exit 126 and one line that starts with "refused:" when a command is not permitted. With AFMAJ_AGENT_PROOF in the
environment, a permitted command is printed and does not run: scripts/agent_proof.py proves the limits in this way.
Test: python3 scripts/test_agent_shell.py
"""
import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import system  # noqa: E402

PORT, PROOF = "AFMAJ_AGENT_PORT", "AFMAJ_AGENT_PROOF"
REFUSED, PROVEN = "refused:", "proof-permitted:"  # the first word of the line
SHELL = str(Path(__file__).resolve())
BROWSER = Path(SHELL).parent / "browser.sh"
COMMANDS = ("open", "back", "forward", "reload", "snapshot", "click", "fill", "type", "press", "hover", "check", "uncheck",
            "select", "scroll", "scrollintoview", "wait", "get", "is", "find", "eval", "tab", "frame")
OPTIONS = {"-i", "--interactive", "-c", "--compact", "-d", "--depth", "-s", "--selector", "-u", "--urls", "--json",
           "--load", "--text", "--url", "--fn", "--timeout", "--name", "--exact", "--by", "--new-tab"}
SIGNS = set("();<>|&`\n")


def rules(port):
    """The three patterns of the commands that a search agent may run, for the rules of OpenCode."""
    return f"{shlex.quote(system.tool())} --cdp {port} *", f"{BROWSER} start {port}", f"{BROWSER} stop {port}"


def claude_arguments():
    """The arguments of Claude Code that send each command of a search agent to this file, and permit nothing else."""
    call = shlex.quote(SHELL)
    hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": f"{call} hook"}]}
    return ["--allowedTools", f"Bash({call} -c *)", "--settings", json.dumps({"hooks": {"PreToolUse": [hook]}})]


def hook(text):
    """The answer to Claude Code before one command: the same command as a call of this file. The rules of Claude Code
    then check the new command."""
    given = json.loads(text)["tool_input"]
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {
        **given, "command": f"{shlex.quote(SHELL)} -c {shlex.quote(given['command'])}"}}})


def hint():
    """The lines that tell a search agent what this shell runs."""
    return (f"\nRun one command in each call of the shell: no pipe, no redirect, no variable and no second command. The browser "
            f"tool runs only these commands here, right after the number: {', '.join(COMMANDS)}. "
            f"`snapshot -i -u` shows the elements and the links of the page, and `eval '<JavaScript>'` reads many jobs at one time.")


class Refused(Exception):
    """A command that the agent may not run."""


def words(command):
    """The words of one command. A sign of the shell outside quotes is a word of its own."""
    lexer = shlex.shlex(command.strip(), posix=True, punctuation_chars="".join(sorted(SIGNS)))
    lexer.whitespace_split, lexer.commenters, lexer.whitespace = True, "", " \t\r"
    try:
        return list(lexer)
    except ValueError as error:
        raise Refused(f"the command cannot be read ({error})") from None


def permitted(command, port, tool):
    """The words of a permitted command. It raises Refused for each other one."""
    found = words(command)
    if any(word and set(word) <= SIGNS for word in found):
        raise Refused("run one command in each call, with no ; & | < > ( ) ` and no new line outside quotes. Put an address in quotes")
    if found in ([str(BROWSER), "start", port], [str(BROWSER), "stop", port]):
        return found
    if found[:3] != [tool, "--cdp", port] or len(found) < 4:
        raise Refused(f"only the browser tool with --cdp {port}, and the start and the stop of that browser, are permitted")
    name, rest = found[3], found[4:]
    if name not in COMMANDS:
        raise Refused(f"the browser tool runs these commands here, right after the port: {', '.join(COMMANDS)}")
    for word in rest:
        if word.startswith("-") and word not in OPTIONS and not re.fullmatch(r"-\d+", word):
            raise Refused(f"an option of the browser tool that is not permitted here. Permitted: {', '.join(sorted(OPTIONS))}")
    return found


def main(args):
    if args == ["hook"]:
        try:
            print(hook(sys.stdin.read()))
        except (ValueError, KeyError, TypeError):
            print(f"{REFUSED} the hook cannot read the command", file=sys.stderr)
            return 2  # Claude Code runs no command after this exit code
        return 0
    port = os.environ.get(PORT, "")
    try:
        if len(args) != 2 or args[0] != "-c" or not port.isdecimal():
            raise Refused("this is the shell of a search agent: -c COMMAND, with the port in the environment")
        command = permitted(args[1], port, system.tool())
    except Refused as error:
        print(f"{REFUSED} {error}", file=sys.stderr)
        return 126
    if os.environ.get(PROOF):
        print(PROVEN, shlex.join(command))
        return 0
    try:
        os.execvp(command[0], command)
    except OSError as error:
        print(f"the program of the command cannot start ({type(error).__name__})", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
