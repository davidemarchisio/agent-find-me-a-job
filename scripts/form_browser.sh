#!/usr/bin/env bash
# The form browser: the browser in which the form of an application is filled.
# Usage: scripts/form_browser.sh   start it when nothing answers on its port, then wait up to 30 s for the port
# Exit 0: the browser answers on its port. Exit 1: a value is missing, or the browser did not answer.
# It has a profile of its own, so that it gets a debugging port. The user installs the browser extension of
# the agent program in this profile by hand, one time. With no extension, scripts/form_port.py
# fills the forms through the port.
# The browser, the port and the place of the profile are values of the computer file.
# python3 scripts/system.py save finds them and writes them.
# The script never stops the browser: the user reads the filled form in it.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

setting() { python3 -B "$ROOT/scripts/settings.py" get "$1" 2>/dev/null; }
# With no browser on this computer, the line names the browsers to install (scripts/system.py).
ready() { python3 -B "$ROOT/scripts/system.py" ready form; }

# The own browser of the user is the form browser: the user has it open, and this script starts nothing.
[[ "$(setting computer.forms)" == "own browser" ]] && exit 0

BROWSER="$(setting computer.browsers.form_browser)" && PORT="$(setting computer.ports.form_browser)" &&
  setting computer.profiles.form_browser >/dev/null || {
  ready
  exit 1
}

# One browser has no version page: it is asked for another page, and only its own words count as its answer.
# The question takes no control session of it, because it has only one (scripts/system.py).
SIGN="$(python3 -B "$ROOT/scripts/system.py" sign form)"
PAGE="http://127.0.0.1:$PORT/json/version"
[[ -n "$SIGN" ]] && PAGE="http://127.0.0.1:$PORT/session"
# A browser of Windows listens on the loopback of Windows. WSL reaches it only in some network modes,
# so the request program of Windows asks when the one of WSL gets no answer.
page() {
  curl -s --max-time 2 "$PAGE" && return 0
  [[ "$BROWSER" == *.[eE][xX][eE] ]] && curl.exe -s --max-time 2 "$PAGE" 2>/dev/null
}
answers() {
  local said
  said="$(page)" && [[ "$said" == *"$SIGN"* ]]
}

answers && exit 0
command -v "$BROWSER" >/dev/null || { ready; exit 1; }
# The folder of the profile and the options of the start: scripts/system.py knows the kinds of browser.
START="$(python3 -B "$ROOT/scripts/system.py" start)" || exit 1
OPTIONS=()
while IFS= read -r option; do OPTIONS+=("$option"); done <<< "$START"
"$BROWSER" "${OPTIONS[@]}" >/dev/null 2>&1 &
for _ in $(seq 30); do
  answers && exit 0
  sleep 1
done
echo "the form browser did not answer on its port in 30 s" >&2
exit 1
