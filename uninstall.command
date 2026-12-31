#!/bin/bash
# Removes what install.command added and closes the widget. Keeps this folder and its results.
label="local.inbox-dashboard"
launchctl bootout "gui/$UID/$label" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/$label.plist"
[ -L "$HOME/Desktop/Inbox dashboard.html" ] && rm "$HOME/Desktop/Inbox dashboard.html"
printf 'Removed. Your saved results are still in the data folder.\n'
