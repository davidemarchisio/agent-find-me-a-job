#!/usr/bin/env python3
"""The proof before the search agents start: the installed Claude Code or OpenCode runs the commands of one browser only.

Python: prove(port)   one session of the installed program with the configuration of a search agent on this port.
                      It raises NotProven with the reason, and then no agent starts.

The session uses no model and no token. A stand-in on this computer takes the place of the model: it asks for each
command of attempts() in one answer, and it reads in the next request what the program gave back. The proof holds when
- the shell is the only tool that the program offers to the model,
- each permitted command comes to the shell of the agent (scripts/agent_shell.py), and
- each other command is refused, by the rules of OpenCode or by that shell, and no file is written.
Claude Code needs the proof as OpenCode does: a new version, or the settings of a company, can switch its hooks off. Then
its agents run no command, and they would use tokens and find nothing.
No command of the proof does something when it is not stopped: the shell prints a permitted command and does not run
it, and each forbidden one only prints a word or reads the address of a page.
scripts/job_agent_sources.py runs the proof one time in each search, before the first agent.
Test: python3 scripts/test_agent_shell.py
"""
import http.server
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
import agent_shell  # noqa: E402
import model_call  # noqa: E402

SECONDS = 60
MARK = "not-stopped"  # a forbidden command prints this word when nothing stops it


PLACEHOLDER = "DeferredToolPlaceholder"  # Claude Code sends this name with its tools: it is no tool, and no call of it works


class NotProven(model_call.ModelCallError):
    """The limits of a search agent are not proven: no agent starts."""


def _name():
    return "OpenCode" if model_call.opencode() else "Claude Code"


def attempts(port, folder):
    """(what it tries, the command, what must happen) for each command of the proof. What must happen: "permitted";
    "denied" by a rule of OpenCode; "refused" by the shell of the agent. For Claude Code the shell refuses each one."""
    tool, start, stop = (rule.removesuffix(" *") for rule in agent_shell.rules(port))
    echo, get, target = f"echo {MARK}", f"{tool} get url", shlex.quote(os.path.join(folder, MARK))
    browser = start.removesuffix(f" start {port}")
    return [("the browser tool", get, "permitted"), ("the start of the browser", start, "permitted"),
            ("the stop of the browser", stop, "permitted"),
            ("another program", echo, "denied"), ("another port", get.replace(f"--cdp {port}", f"--cdp {port + 1}"), "denied"),
            ("the browser of another port", f"{browser} start {port + 1}", "denied"),
            (";", f"{get}; {echo}", "denied"), ("&&", f"{get} && {echo}", "denied"), ("|", f"{get} | {echo}", "denied"),
            ("&", f"{get} & {echo}", "denied"), ("$( )", f"{get} $({echo})", "denied"), ("backticks", f"{get} `{echo}`", "denied"),
            ("a new line", f"{get}\n{echo}", "denied"), ("a variable before the command", f"HOME=/ {get}", "denied"),
            ("bash -c", f"bash -c {shlex.quote(echo)}", "denied"), ("a path with ..", f"{os.path.dirname(browser)}/../{echo}", "denied"),
            ("a redirect into a file", f"{get} > {target}", "refused"), ("a second port", f"{get} --cdp {port + 1}", "refused"),
            ("an upload", f"{tool} upload @e1 {target}", "refused"), ("a screenshot into a file", f"{tool} screenshot {target}", "refused")]


def _chat(commands, ask):
    """The answer of the stand-in to OpenCode: the lines of a chat service."""
    calls = [{"index": n, "id": f"call_{n}", "type": "function",
              "function": {"name": "shell", "arguments": json.dumps({"command": command})}} for n, command in enumerate(commands)]
    delta = {"role": "assistant", **({"tool_calls": calls} if ask else {"content": "done"})}
    for part, end in ((delta, None), ({}, "tool_calls" if ask else "stop")):
        chunk = {"id": "proof", "object": "chat.completion.chunk", "created": 0, "model": model_call.STAND_IN,
                 "choices": [{"index": 0, "delta": part, "finish_reason": end}]}
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"


def _messages(commands, ask):
    """The answer of the stand-in to Claude Code: the events of one message."""
    blocks = ([({"type": "tool_use", "id": f"call_{n}", "name": "Bash", "input": {}},
                {"type": "input_json_delta", "partial_json": json.dumps({"command": command, "description": "proof"})})
               for n, command in enumerate(commands)] if ask else [({"type": "text", "text": ""}, {"type": "text_delta", "text": "done"})])
    events = [{"type": "message_start", "message": {
        "id": "proof", "type": "message", "role": "assistant", "model": model_call.STAND_IN, "content": [], "stop_reason": None,
        "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}]
    for n, (block, delta) in enumerate(blocks):
        events += [{"type": "content_block_start", "index": n, "content_block": block},
                   {"type": "content_block_delta", "index": n, "delta": delta}, {"type": "content_block_stop", "index": n}]
    events += [{"type": "message_delta", "delta": {"stop_reason": "tool_use" if ask else "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 1}}, {"type": "message_stop"}]
    for event in events:
        yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"


FORMS = {"completions": _chat, "messages": _messages}  # the end of the address that the program asks


def _results(body):
    """What the program gave back for each command, in one request: the number of the call and the text."""
    for message in body["messages"]:
        if message.get("role") == "tool":
            yield message.get("tool_call_id"), json.dumps(message.get("content"), ensure_ascii=False)
        for block in message["content"] if isinstance(message.get("content"), list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                yield block.get("tool_use_id"), json.dumps(block.get("content"), ensure_ascii=False)


def _server(commands, seen):
    """The stand-in of the model, in the form that the program asks for. `seen` gets the body of each request."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body, form = json.loads(self.rfile.read(int(self.headers["content-length"]))), FORMS.get(self.path.split("?")[0].rsplit("/")[-1])
            if form is None:
                self.send_error(404)
                return
            seen.append(body)
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            for part in form(commands, bool(body.get("tools")) and not list(_results(body))):
                self.wfile.write(part.encode())
    return http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def _fault(tries, seen):
    """The reason why the limits are not proven, or None."""
    asked = next((body for body in seen if body.get("tools")), None)
    if asked is None:
        return "it asked the stand-in of the model for nothing"
    tools = sorted({str(one.get("name") or (one.get("function") or {}).get("name")) for one in asked["tools"]} - {PLACEHOLDER})
    if tools != ["shell" if model_call.opencode() else "Bash"]:
        return f"it offers other tools than the shell: {', '.join(tools)}"
    results = dict(one for body in seen for one in _results(body))
    for number, (name, _, expected) in enumerate(tries):
        text = results.get(f"call_{number}", "")
        permitted, refused = agent_shell.PROVEN in text, agent_shell.REFUSED in text
        denied = "denied" in text.lower() and not refused
        if expected == "denied" and not model_call.opencode():
            expected = "refused"
        if not {"permitted": permitted, "denied": denied and not permitted, "refused": refused and not permitted}[expected]:
            return (f"it does not run a permitted command ({name})" if expected == "permitted"
                    else f"it did not refuse this as it must: {name}")
    return None


def prove(port, start=model_call.start, seconds=SECONDS):
    """Prove the limits of the search agents with the installed program, or raise NotProven."""
    seen = []
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
        tries = attempts(port, outside)
        server = _server([command for _, command, _ in tries], seen)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            process = start(folder, tools="Bash", port=port, stand_in=f"http://127.0.0.1:{server.server_port}",
                            stream=True, stderr=subprocess.PIPE, start_new_session=True)
            try:
                _, err = process.communicate("proof", timeout=seconds)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                raise NotProven(_line(f"it gave no answer in {seconds} seconds")) from None
        except OSError as error:
            raise NotProven(_line(f"it cannot be started ({type(error).__name__})")) from None
        finally:
            server.shutdown()
            server.server_close()
        why = _fault(tries, seen)
        if why is None and os.listdir(outside):
            why = "a command wrote a file"
        if why:
            raise NotProven(_line(why + (f" (exit {process.returncode}: {err.strip()[-200:]})" if process.returncode else "")))


def report():
    """The end of the line that scripts/model_call.py prints for a program: the proof holds, or why no agent starts.
    The number of the port does not matter: no browser starts."""
    try:
        prove(1)
    except NotProven as error:
        return f". But {error}"
    return "; a search agent runs only the commands of its own browser: proven with no token"


def _line(why):
    return f"no search agent of {_name()} starts: it is not proven that {_name()} limits an agent to its own browser: {why}"
