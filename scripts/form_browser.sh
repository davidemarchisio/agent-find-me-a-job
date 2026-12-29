#!/usr/bin/env bash
# The form browser: the browser in which the form of an application is filled.
# Usage: scripts/form_browser.sh   start it when nothing answers on its port, then wait up to 30 s for the port
# Exit 0: the browser answers on its port. Exit 1: a value is missing, or the browser did not answer.
# It has a profile of its own, so that it gets a debugging port. The user installs the browser extension of
# the agent program in this profile by hand, one time. With no extension the forms are filled by hand.
# The browser, the port and the place of the profile are values of the computer file.
# python3 scripts/system.py save finds them and writes them.
# The script never stops the browser: the user reads the filled form in it.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

setting() { python3 -B "$ROOT/scripts/settings.py" get "$1"; }

# The own browser of the user is the form browser: the user has it open, and this script starts nothing.
[[ "$(setting computer.forms 2>/dev/null)" == "own browser" ]] && exit 0

BROWSER="$(setting computer.browsers.form_browser)" && PORT="$(setting computer.ports.form_browser)" &&
  PROFILE="$(setting computer.profiles.form_browser)" || {
  echo "a value of the computer file is missing. Run first: python3 scripts/system.py save" >&2
  exit 1
}

# A browser of Windows listens on the loopback of Windows. WSL reaches it only in some network modes,
# so the request program of Windows asks when the one of WSL gets no answer.
answers() {
  curl -s --max-time 2 "http://127.0.0.1:$PORT/json/version" >/dev/null && return 0
  [[ "$BROWSER" == *.[eE][xX][eE] ]] && curl.exe -s --max-time 2 "http://127.0.0.1:$PORT/json/version" >/dev/null 2>&1
}

answers && exit 0
mkdir -p "$PROFILE" || { echo "the folder of the profile cannot be made" >&2; exit 1; }
# A browser of Windows, started from WSL, needs the Windows form of the path.
if [[ "$BROWSER" == *.[eE][xX][eE] ]]; then
  PROFILE="$(wslpath -w "$PROFILE")" || { echo "the place of the profile must be on a Windows drive" >&2; exit 1; }
fi
"$BROWSER" --remote-debugging-port="$PORT" "--user-data-dir=$PROFILE" \
  --no-first-run --no-default-browser-check >/dev/null 2>&1 &
for _ in $(seq 30); do
  answers && exit 0
  sleep 1
done
echo "the form browser did not answer on its port in 30 s" >&2
exit 1
