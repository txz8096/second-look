"""Whether an edit only changed a version number, for collect.py.

A version number has nothing to run, so a commit whose only untested change is one isn't an untested ship. A file made
for the version counts by its name. A package file holds other things too, so the edit has to show that only the version
changed; when it doesn't show that, it counts as code."""
import json
import re

VERSION_FILE = re.compile(r"^\.?(version|revision)(\.(json|txt|toml|ya?ml))?$", re.I)
PACKAGE_FILE = re.compile(r"^(package|package-lock|npm-shrinkwrap|plugin|marketplace|manifest|composer)\.json$|"
                          r"^(pyproject|Cargo)\.toml$|^setup\.cfg$|^pubspec\.ya?ml$|^(_*version_*)\.(py|[jt]s)$", re.I)
LOCK_FILE = re.compile(r"^(package-lock|npm-shrinkwrap)\.json$", re.I)
VERSION_LINE = re.compile(r"""^\s*(export\s+const\s+)?["']?_*version_*["']?\s*[:=]\s*["']?v?\d[\w.+-]*["']?\s*[,;]?\s*((#|//).*)?$""", re.I)
# A version line under one of these belongs to a dependency
DEPENDENCY = re.compile(r"dependencies|node_modules/|[\"'](resolved|integrity)[\"']|\{\s*version\s*=", re.I)
# In a shell command: what sets the version, and what shows that something else is set too
SETS_VERSION = re.compile(r"\bversion\\?[\"']?\s*\]?\s*[:=]", re.I)
SETS_KEY = re.compile(r"\\?[\"']([\w@/.-]+)\\?[\"']\s*(?::|\]\s*=(?!=))")
SUBSTITUTION = re.compile(r"(?:(?<=['\"])s([/|#,])|(?<=\s)s([/|#]))(.*?)(?<!\\)(?:\1|\2)")
SECTION = re.compile(r"^\s*\[[\w.\"-]+\]\s*$", re.M)


def only_version(before, after):
    """Whether every line that differs between two pieces of text is a version line."""
    before, after = before.splitlines(), after.splitlines()
    changed = [line for line in before if line not in after] + [line for line in after if line not in before]
    return bool(changed) and all(VERSION_LINE.match(line) for line in changed)


def patch_lines(patch, name):
    """The lines a patch takes out of and puts into one file."""
    out, into, here = [], [], False
    for line in patch.splitlines():
        if line.startswith("*** "):
            here = line.rstrip().endswith(name) and "Update File:" in line
        elif here and line[:1] in "-+" and line[1:].strip():
            (out if line[0] == "-" else into).append(line[1:])
    return "\n".join(out), "\n".join(into)


def is_version_bump(name, text, shell=False):
    """Whether an edit to the file called name only changed its version. text is the shell command, the patch, or the
    edit tool's input as JSON."""
    if VERSION_FILE.match(name):
        return True
    if not PACKAGE_FILE.match(name):
        return False
    if DEPENDENCY.search(text):
        return False
    if shell:
        return (bool(SETS_VERSION.search(text)) and not SECTION.search(text)
                and all(key.lower() == "version" for key in SETS_KEY.findall(text))
                and all("version" in m[3].lower() for m in SUBSTITUTION.finditer(text)))
    if LOCK_FILE.match(name) and not re.search(r"\\?[\"']name\\?[\"']\s*:", text):      # only the project's own entry has a name
        return False
    try:
        call = json.loads(text)
    except ValueError:
        return only_version(*patch_lines(text, name))
    if not isinstance(call, dict):
        return False
    edits = call.get("edits") if isinstance(call.get("edits"), list) else [call]
    return bool(edits) and all(isinstance(e, dict) and isinstance(e.get("old_string"), str) and isinstance(e.get("new_string"), str)
                               and only_version(e["old_string"], e["new_string"]) for e in edits)
