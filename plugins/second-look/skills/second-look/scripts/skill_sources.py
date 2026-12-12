#!/usr/bin/env python3
"""Compare installed skills with the source repo they were installed from.

Usage: python3 skill_sources.py [--home DIR] [FOLDER ...]
With no folders it reads the same skill folders as skill_copies.py.

Installed skills record their source in ~/.agents/.skill-lock.json: the GitHub repo, the
skill's folder in it, and the git tree hash of that folder when it was installed. This script
asks GitHub for each repo's current tree once and compares hashes, so the answer doesn't
depend on how a shell line is written. It uses `gh` when it's installed and signed in, and
GitHub's public API otherwise, so it needs nothing beyond python3.

Prints JSON. Each entry in "skills" has the skill's name, its "source" repo, "installed"
(the date it was installed or last updated), and a "status":
  "behind"       the source folder changed since install; "source_updated" is the date of
                 the latest commit that touched it
  "same"         the installed copy matches the source
  "missing"      the source repo no longer has that folder
  "unreachable"  the source couldn't be checked; "reason" says why
"no_source" names skill folders with no recorded source (written by the user, or installed
another way); there is nothing to compare them with.
"""
import json, os, re, shutil, subprocess, sys, urllib.error, urllib.request

DEFAULT = ("~/.claude/skills", "~/.agents/skills", "~/.cursor/skills", "~/.gemini/config/skills")
LOCK = "~/.agents/.skill-lock.json"
API = "https://api.github.com/"


class Unreachable(Exception):
    pass


def gh_fetch(path):
    run = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if run.returncode != 0:
        raise Unreachable("gh api: " + (run.stderr.strip().splitlines() or ["failed"])[-1])
    return json.loads(run.stdout)


def api_fetch(path):
    request = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "second-look"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        if e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0":
            raise Unreachable("GitHub API rate limit reached")
        raise Unreachable("GitHub API: HTTP %d" % e.code)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Unreachable("GitHub API: %s" % getattr(e, "reason", e))


def default_fetch():
    """`gh` when it is signed in, GitHub's public API otherwise."""
    if shutil.which("gh"):
        try:
            if subprocess.run(["gh", "auth", "status"], capture_output=True, timeout=20).returncode == 0:
                return gh_fetch, "gh"
        except (OSError, subprocess.SubprocessError):
            pass
    return api_fetch, "api"


def skill_name(folder):
    """The name in a SKILL.md frontmatter, or None."""
    try:
        with open(os.path.join(folder, "SKILL.md"), encoding="utf-8", errors="replace") as f:
            head = f.read(4000)
    except OSError:
        return None
    match = re.search(r"(?m)^name:\s*['\"]?([^'\"\n]+?)['\"]?\s*$", head.split("\n---", 1)[0])
    return match.group(1) if match else None


def inventory(folders):
    """{folder name: frontmatter name} for every skill folder with a SKILL.md."""
    found = {}
    for folder in folders:
        folder = os.path.expanduser(folder)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith(".") or not os.path.isfile(os.path.join(path, "SKILL.md")):
                continue
            found.setdefault(name, skill_name(path))
    return found


def read_lock(path):
    try:
        with open(os.path.expanduser(path)) as f:
            return json.load(f).get("skills", {})
    except (OSError, ValueError, AttributeError):
        return {}


def compare(lock, installed, fetch):
    """lock: the lock file's "skills"; installed: inventory(); fetch: GitHub path -> JSON."""
    trees, results = {}, []
    for name, entry in sorted(lock.items()):
        source = entry.get("source") or ""
        row = {"name": name, "source": source,
               "installed": (entry.get("updatedAt") or entry.get("installedAt") or "")[:10] or None}
        results.append(row)
        if entry.get("sourceType", "github") != "github" or source.count("/") != 1:
            row.update(status="unreachable", reason="source is not a GitHub repo")
            continue
        if not entry.get("skillFolderHash"):
            row.update(status="unreachable", reason="no folder hash recorded at install")
            continue
        if source not in trees:
            try:
                tree = fetch("repos/%s/git/trees/HEAD?recursive=1" % source)
                if tree.get("truncated"):
                    raise Unreachable("repo tree too large to read in one request")
                folders = {t["path"]: t["sha"] for t in tree.get("tree", []) if t.get("type") == "tree"}
                folders[""] = tree.get("sha")
                trees[source] = folders
            except Unreachable as e:
                trees[source] = e
            except (KeyError, TypeError, AttributeError, ValueError):
                trees[source] = Unreachable("unexpected reply from GitHub")
        tree = trees[source]
        if isinstance(tree, Unreachable):
            row.update(status="unreachable", reason=str(tree))
            continue
        folder = os.path.dirname(entry.get("skillPath") or "")
        if folder not in tree:
            row["status"] = "missing"
        elif tree[folder] == entry["skillFolderHash"]:
            row["status"] = "same"
        else:
            row["status"] = "behind"
            path = "repos/%s/commits?per_page=1" % source + ("&path=" + folder if folder else "")
            try:
                row["source_updated"] = fetch(path)[0]["commit"]["committer"]["date"][:10]
            except (Unreachable, LookupError, TypeError):
                row["source_updated"] = None
    recorded = set(lock) | {n.replace(":", "-") for n in lock}
    no_source = sorted(folder for folder, name in installed.items()
                       if folder not in recorded and name not in recorded)
    summary = {}
    for row in results:
        summary[row["status"]] = summary.get(row["status"], 0) + 1
    return {"skills": results, "summary": summary, "no_source": no_source}


def main(argv):
    home = "~"
    if argv[:1] == ["--home"]:
        home, argv = argv[1], argv[2:]
    home = os.path.expanduser(home)
    folders = argv or [os.path.join(home, f[2:]) for f in DEFAULT]
    fetch, via = default_fetch()
    result = compare(read_lock(os.path.join(home, LOCK[2:])), inventory(folders), fetch)
    result["via"] = via
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
