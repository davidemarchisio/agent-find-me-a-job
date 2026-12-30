#!/usr/bin/env bash
# One browser for each search agent, with its own profile and its own debugging port: agents never share a browser.
# Usage: scripts/browser.sh start PORT   start the browser on PORT and wait until it answers
#        scripts/browser.sh stop PORT    stop that browser and its child processes, and no other
#        scripts/browser.sh self-test    the checks of the arguments and of the file:// block (starts no browser)
# The browser, the first port and the place of the profiles are values of the computer file.
# python3 scripts/system.py save finds them and writes them. PORT is one of the 100 ports from the first port on.
# Then: agent-browser --cdp PORT ...  Always stop what you started.
# stop matches the command line of a process on the profile folder of its port: no other browser has it.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COUNT=100
NAME=search-agent
SIGN="" PAGE=json/version

setting() { python3 -B "$ROOT/scripts/settings.py" get "$1" 2>/dev/null; }

tool() { python3 -B "$ROOT/scripts/system.py" tool; }  # the same program for each part of the system

load() {
  BROWSER="$(setting computer.browsers.search_agents)" && FIRST="$(setting computer.ports.search_agents)" &&
    PROFILES="$(setting computer.profiles.search_agents)" || { ready; return 1; }
  # Firefox has no version page: it is asked for another page, and only its own words count as its answer (scripts/system.py).
  SIGN="$(python3 -B "$ROOT/scripts/system.py" sign search)" || return 1
  [ -z "$SIGN" ] || PAGE=session
}

# With no browser on this computer, the line names the browsers to install (scripts/system.py).
ready() { python3 -B "$ROOT/scripts/system.py" ready search; }

# A browser of Windows, started from WSL. Only this case uses a Windows command.
windows() { [[ "$BROWSER" == *.[eE][xX][eE] ]]; }

# The agent reads untrusted pages: block file:// in its profile, so that a page cannot make it read local files.
# Written before each start. All that the profile saved stays.
block_files() {
  local f="$PROFILES/$NAME-$1/Default/Preferences"
  mkdir -p "$(dirname "$f")" || return 1
  [ -s "$f" ] || echo '{}' > "$f"
  jq '.policy.url_blocklist = ["file://*"]' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
}

valid_port() {
  [[ "${1:-}" =~ ^[1-9][0-9]{0,4}$ ]] && [ "$1" -ge "$FIRST" ] && [ "$1" -lt "$((FIRST + COUNT))" ]
}

answers() {
  local said
  said="$(curl -s --max-time 2 "http://127.0.0.1:$1/$PAGE")" && [[ "$said" == *"$SIGN"* ]]
}

# The proof that a page cannot make this browser open a local file. Firefox needs more than one question (scripts/firefox_agent.py).
proven() {
  if [ -n "$SIGN" ]; then
    python3 -B "$ROOT/scripts/firefox_agent.py" proof "$1"
  else
    "$TOOL" --cdp "$1" open "file:///" 2>&1 | grep -q ERR_BLOCKED_BY_ADMINISTRATOR
  fi
}

matching_pids() {  # the browser processes that were started with the profile of this port
  if windows; then
    powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='$(basename "$BROWSER")'\" | Where-Object { \$_.CommandLine -match '$NAME-$1(\D|\$)' } | ForEach-Object { \$_.ProcessId }" | tr -d '\r'
  else
    pgrep -f -- "$NAME-$1([^0-9]|\$)"
  fi
}

end_processes() {  # $1: the port, $2: "hard" when a process did not end by itself
  local pid
  for pid in $(matching_pids "$1"); do
    if windows; then
      taskkill.exe /T /F /PID "$pid" >/dev/null 2>&1
    elif [ "${2:-}" = hard ]; then
      kill -9 "$pid" 2>/dev/null
    else
      kill "$pid" 2>/dev/null
    fi
  done
}

stop() {
  local try
  end_processes "$1"
  for try in 1 2 3 4 5 6; do
    if ! answers "$1" && [ -z "$(matching_pids "$1")" ]; then
      TOOL="$(tool 2>/dev/null)" && "$TOOL" close >/dev/null 2>&1  # the process of the tool for this port ends too
      echo "stopped $1"
      return 0
    fi
    sleep 1
    [ "$try" = 3 ] && end_processes "$1" hard
  done
  echo "port $1 is still in use after stop" >&2
  return 1
}

start() {
  local dir="$PROFILES/$NAME-$1" command=() lines line
  if answers "$1"; then
    echo "port $1 is already in use: pick another port or stop it first" >&2
    return 1
  fi
  # The proof of the block needs this tool: with no tool, no browser is started.
  command -v "$BROWSER" >/dev/null || { ready; return 1; }
  TOOL="$(tool)" || return 1
  if [ -n "$SIGN" ]; then  # a copy of Firefox with the block in it, and its options
    lines="$(python3 -B "$ROOT/scripts/firefox_agent.py" start "$1")" || return 1
    while IFS= read -r line; do command+=("$line"); done <<< "$lines"
  else
    block_files "$1" || { echo "could not block file:// in the profile for port $1" >&2; return 1; }
    if windows; then
      dir="$(wslpath -w "$dir")" || { echo "the place of the profiles must be on a Windows drive" >&2; return 1; }
    fi
    command=("$BROWSER" --remote-debugging-port="$1" "--user-data-dir=$dir" --no-first-run --no-default-browser-check about:blank)
  fi
  "${command[@]}" >/dev/null 2>&1 &
  for _ in $(seq 20); do
    if answers "$1"; then
      # Prove the block before an agent uses this browser: a browser that ignores it is stopped, never handed out.
      if ! proven "$1"; then
        echo "file:// is not blocked in the browser on port $1: stopping it" >&2
        stop "$1" >/dev/null
        return 1
      fi
      "$TOOL" --cdp "$1" open about:blank >/dev/null 2>&1
      echo "$1"
      return 0
    fi
    sleep 1
  done
  echo "the browser on port $1 did not answer in 20 s: stopping it" >&2
  stop "$1" >/dev/null
  return 1
}

run() {
  valid_port "${2:-}" || { echo "the port must be one of the $COUNT ports from $FIRST on" >&2; return 1; }
  # A session of the tool for each port, and no check of the version on the web (scripts/system.py, tool_environment).
  export AGENT_BROWSER_SESSION="$NAME-$2" AGENT_BROWSER_NO_VERSION_CHECK=1
  "$1" "$2"
}

self_test() {
  local d bad low high
  d=$(mktemp -d) || return 1
  FIRST=$((20000 + RANDOM)) BROWSER=none PROFILES="$d"
  low=$FIRST high=$((FIRST + COUNT - 1))
  valid_port "$low" && valid_port "$high" || { echo "self-test failed: valid port refused" >&2; rm -rf "$d"; return 1; }
  for bad in "" 80 "$((low - 1))" "$((high + 1))" "0$low" "${low}x" "$low;ls" "-$low"; do
    if valid_port "$bad" || run start "$bad" 2>/dev/null || run stop "$bad" 2>/dev/null; then
      echo "self-test failed: accepted '$bad'" >&2; rm -rf "$d"; return 1
    fi
  done
  if "$0" restart "$low" 2>/dev/null || "$0" 2>/dev/null; then
    echo "self-test failed: an unknown command did not exit 1" >&2; rm -rf "$d"; return 1
  fi
  [ -z "$(ls -A "$d")" ] || { echo "self-test failed: a refused call made a profile" >&2; rm -rf "$d"; return 1; }
  BROWSER=program.EXE; windows || { echo "self-test failed: a Windows browser is not seen" >&2; rm -rf "$d"; return 1; }
  BROWSER=program; ! windows || { echo "self-test failed: Windows commands outside WSL" >&2; rm -rf "$d"; return 1; }
  mkdir -p "$d/$NAME-$low/Default"
  echo '{"keep": 1, "policy": {"other": 2}}' > "$d/$NAME-$low/Default/Preferences"
  block_files "$low" && block_files "$high" || { echo "self-test failed: block_files errored" >&2; rm -rf "$d"; return 1; }
  [ "$(jq -c '[.keep, .policy.other, .policy.url_blocklist]' "$d/$NAME-$low/Default/Preferences")" = '[1,2,["file://*"]]' ] &&
    [ "$(jq -c .policy.url_blocklist "$d/$NAME-$high/Default/Preferences")" = '["file://*"]' ] ||
    { echo "self-test failed: the file:// block is not written" >&2; rm -rf "$d"; return 1; }
  rm -rf "$d"
  echo "self-test passed"
}

case "${1:-}" in
  self-test) self_test ;;
  start|stop) load || exit 1; run "$@" ;;
  *) sed -n '3,5p' "$0" >&2; exit 1 ;;
esac
