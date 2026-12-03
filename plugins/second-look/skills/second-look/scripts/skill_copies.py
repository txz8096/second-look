#!/usr/bin/env python3
"""Compare skills that share a name across skill folders, by content.

Usage: python3 skill_copies.py [FOLDER ...]
With no folders it reads ~/.claude/skills, ~/.agents/skills, ~/.cursor/skills and ~/.gemini/config/skills.
Prints JSON. "linked" names are one folder reached from several places, "same" names are
separate copies with the same contents, and "differ" names are the only ones to report.
"""
import hashlib, json, os, sys

DEFAULT = ("~/.claude/skills", "~/.agents/skills", "~/.cursor/skills", "~/.gemini/config/skills")
SKIP = {".DS_Store", ".git", "__pycache__", "node_modules"}


def files(folder):
    """Every file in a skill folder, as {relative path: content hash}."""
    found = {}
    for root, dirs, names in os.walk(folder, followlinks=True):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in names:
            if name in SKIP or name.endswith(".pyc"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, "rb") as f:
                    found[os.path.relpath(path, folder)] = hashlib.sha256(f.read()).hexdigest()
            except OSError:
                found[os.path.relpath(path, folder)] = "unreadable"
    return found


def short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


def compare(folders):
    places = {}   # skill name -> {real folder: [where it was found]}
    for folder in folders:
        folder = os.path.expanduser(folder)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith(".") or not os.path.isdir(path):
                continue
            places.setdefault(name, {}).setdefault(os.path.realpath(path), []).append(short(path))
    result = {"linked": [], "same": [], "differ": []}
    for name, copies in sorted(places.items()):
        if len(copies) == 1:
            if len(next(iter(copies.values()))) > 1:
                result["linked"].append(name)
            continue
        contents = {real: files(real) for real in copies}
        every = sorted(set().union(*contents.values()))
        changed = [f for f in every if len({c.get(f) for c in contents.values()}) > 1]
        if changed:
            result["differ"].append({"name": name, "copies": [found[0] for found in copies.values()], "files": changed})
        else:
            result["same"].append(name)
    return result


if __name__ == "__main__":
    print(json.dumps(compare(sys.argv[1:] or DEFAULT), indent=2))
