#!/bin/bash
# Checks what the dashboard needs, starts the widget at login and adds a desktop link.
# Changes only your own account.
cd "$(dirname "$0")" || exit 1
root="$PWD"
label="local.inbox-dashboard"
agent="$HOME/Library/LaunchAgents/$label.plist"

stop() { printf '\nNot installed: %s\n' "$1"; exit 1; }

python=""
for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/Current/bin/python3 "$(command -v python3)"; do
  if [ -x "$candidate" ] && "$candidate" -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    python="$candidate"; break
  fi
done
[ -n "$python" ] || stop "Python 3.9 or later with tkinter is needed. Get it from https://www.python.org/downloads/"

claude=""
for candidate in "$HOME/.local/bin/claude" /opt/homebrew/bin/claude /usr/local/bin/claude "$(command -v claude)"; do
  [ -x "$candidate" ] && { claude="$candidate"; break; }
done
[ -n "$claude" ] || stop "Claude Code is needed. See https://code.claude.com/docs/en/setup"
"$claude" auth status 2>/dev/null | grep -Eq '"loggedIn": *true' || stop 'sign in to Claude Code first: run "claude" in Terminal and follow the steps.'

[ -f config.json ] || cp config.example.json config.json
mkdir -p data "$HOME/Library/LaunchAgents"
chmod 700 data

# plistlib escapes any characters in the folder name.
"$python" - "$agent" "$label" "$python" "$root" <<'PY' || stop "could not write the login item."
import plistlib, sys
path, label, python, root = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({"Label": label, "ProgramArguments": [python, root + "/widget.pyw"],
                   "WorkingDirectory": root, "RunAtLoad": True,
                   "LimitLoadToSessionType": "Aqua", "ProcessType": "Interactive"}, file)
PY
ln -sfn "$root/data/dashboard.html" "$HOME/Desktop/Inbox dashboard.html"

launchctl bootout "gui/$UID/$label" 2>/dev/null
launchctl bootstrap "gui/$UID" "$agent" || stop "macOS did not accept the login item."
printf '\nInstalled. The widget will also open when you log in.\n'
printf 'If macOS asks whether Python may control Mail, choose OK. It needs that to read your mail.\n'
