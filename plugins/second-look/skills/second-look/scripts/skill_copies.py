#!/usr/bin/env python3
"""Compare skills that share a name across skill folders, by content.

Usage: python3 skill_copies.py [FOLDER ...]
With no folders it reads ~/.claude/skills, ~/.agents/skills, ~/.cursor/skills and ~/.gemini/config/skills.
Prints JSON. "linked" names are one folder reached from several places, "same" names are
separate copies with the same contents, and "differ" names are copies to report.
"no_skill_md" lists folders with no SKILL.md, which no app loads. Each one names the
working copies of the same skill ("working": other folders or enabled Claude Code plugins
that have a SKILL.md). With a working copy the empty folder breaks nothing: it is cleanup.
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


def plugin_skills(home="~"):
    """Skills in enabled Claude Code plugins, as {skill name: [skill folders]}."""
    home = os.path.expanduser(home)
    try:
        with open(os.path.join(home, ".claude/plugins/installed_plugins.json")) as f:
            installed = json.load(f).get("plugins", {})
    except (OSError, ValueError):
        return {}
    try:
        with open(os.path.join(home, ".claude/settings.json")) as f:
            enabled = json.load(f).get("enabledPlugins", {})
    except (OSError, ValueError):
        enabled = {}
    found = {}
    for plugin, installs in installed.items():
        if enabled.get(plugin) is False:
            continue
        for install in installs if isinstance(installs, list) else [installs]:
            skills = os.path.join(install.get("installPath", ""), "skills")
            if not os.path.isdir(skills):
                continue
            for name in sorted(os.listdir(skills)):
                if os.path.isfile(os.path.join(skills, name, "SKILL.md")):
                    found.setdefault(name, []).append(os.path.join(skills, name))
    return found


def short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


def compare(folders, plugins=None):
    plugins = plugin_skills() if plugins is None else plugins
    places = {}   # skill name -> {real folder: [where it was found]}
    empty = []    # (name, folder) with no SKILL.md
    for folder in folders:
        folder = os.path.expanduser(folder)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith(".") or not os.path.isdir(path):
                continue
            if not os.path.isfile(os.path.join(path, "SKILL.md")):
                empty.append((name, short(path)))
                continue
            places.setdefault(name, {}).setdefault(os.path.realpath(path), []).append(short(path))
    result = {"linked": [], "same": [], "differ": [], "no_skill_md": []}
    for name, folder in empty:
        working = [found[0] for found in places.get(name, {}).values()]
        working += [short(p) for p in plugins.get(name, [])]
        result["no_skill_md"].append({"name": name, "folder": folder, "working": working})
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
