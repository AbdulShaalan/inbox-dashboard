import json
import subprocess


class ToolError(Exception):
    """A failure with a message worth showing in the widget."""


def run_json(command, app, stdin=None, timeout=900, **options):
    """Runs a helper script and returns the JSON it prints."""
    try:
        done = subprocess.run(command, input=stdin, capture_output=True, timeout=timeout, **options)
    except subprocess.TimeoutExpired:
        raise ToolError(f"{app} took too long to answer.")
    try:
        result = json.loads(done.stdout.decode("utf-8-sig"))
    except ValueError:
        detail = done.stderr.decode("utf-8", "replace").strip()[:200]
        raise ToolError(f"Could not use {app}. {detail}")
    if not result.get("ok", True):
        raise ToolError(f"{app}: {result['message']}")
    return result
