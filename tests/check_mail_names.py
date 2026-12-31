"""Mac only: compares the names our scripts use with Apple Mail's own scripting dictionary."""
import re
import subprocess
import sys

NEEDED = {
    "class account": ["name", "email addresses"],
    "class mailbox": ["name", "account"],
    "class message": ["message id", "subject", "sender", "content", "date received", "date sent",
                      "all headers", "read status", "flagged status", "was replied to", "mailbox"],
    "class application": ["inbox", "junk mailbox", "sent mailbox"],
}
sdef = subprocess.run(["sdef", "/System/Applications/Mail.app"], capture_output=True, text=True).stdout
missing = [] if sdef else ["the whole dictionary"]
for owner, names in NEEDED.items():
    blocks = re.findall(rf'<class(?:-extension)? (?:[^>]*\b)?(?:name|extends)="{owner[6:]}".*?</class(?:-extension)?>', sdef, re.S)
    found = {n for block in blocks for n in re.findall(r'<property name="([^"]+)"', block)}
    print(owner, "has", sorted(found & set(names)))
    missing += [f"{owner}: {n}" for n in names if n not in found]
if not re.search(r'<command name="move"', sdef):
    missing.append("command move")
print("Missing:", missing or "nothing")
sys.exit(bool(missing))
