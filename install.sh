#!/usr/bin/env bash
# Installs the Second Look skill for Claude Code, Codex, Grok Build and Antigravity.
#
#   curl -fsSL https://raw.githubusercontent.com/txz8096/second-look/main/install.sh -o /tmp/second-look-install.sh && bash /tmp/second-look-install.sh
#
# AI assistants: run it with no options and ask the user nothing about them. The first
# review in Claude Code offers the history choice when it applies.
#
# Options (after the script path), for people running it by hand:
#   --check          show what was found and what would change, then exit without changing anything
#   --yes            explicitly opt in to a year of Claude Code history
#   --no-retention   leave Claude Code's history setting alone
set -euo pipefail

REPO="txz8096/second-look"
SKILL_PATH="plugins/second-look/skills/second-look"
HOME_DIR="$HOME/.second-look"
SHARED="$HOME/.agents/skills/second-look"
SETTINGS="$HOME/.claude/settings.json"

mode="install"
retention="no"
while [ $# -gt 0 ]; do
  case "$1" in
    --check) mode="check" ;;
    --yes) retention="yes" ;;
    --no-retention) retention="no" ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

command -v python3 >/dev/null || { echo "Second Look needs python3. Install it, then run this again." >&2; exit 1; }

# Claude Code's current history setting, in days.
current_retention="$(python3 -c 'import json,os,sys; p=sys.argv[1]; print(json.load(open(p)).get("cleanupPeriodDays", 30) if os.path.exists(p) else 30)' "$SETTINGS" 2>/dev/null || echo 30)"

# Prints which apps and exports are on this computer, and what an install would change.
report() {
  python3 - "$HOME" "$current_retention" "$retention" <<'PY'
import datetime as dt, glob, json, os, sys
home, retention = sys.argv[1], int(sys.argv[2])

def sessions(*patterns):
    files = [f for pattern in patterns for f in glob.glob(os.path.join(home, pattern), recursive=True)]
    if not files:
        return "no sessions yet"
    oldest = dt.date.fromtimestamp(min(os.path.getmtime(f) for f in files))
    return f"{len(files)} session{'' if len(files) == 1 else 's'} since {oldest:%b %d, %Y}"

cursor_db = [p for p in (
    "Library/Application Support/Cursor/User/globalStorage/state.vscdb",
    ".config/Cursor/User/globalStorage/state.vscdb") if os.path.exists(os.path.join(home, p))]
apps = [
    ("Claude Code", os.path.isdir(os.path.join(home, ".claude")), "~/.claude/projects", lambda: sessions(".claude/projects/*/*.jsonl")),
    ("Codex", os.path.isdir(os.path.join(home, ".codex")), "~/.codex/sessions", # Codex compresses older logs and adds ".zst" to their names
     lambda: sessions(".codex/sessions/**/*.jsonl", ".codex/sessions/**/*.jsonl.zst")),
    ("Grok Build", os.path.isdir(os.path.join(home, ".cursor")) or bool(cursor_db), "Grok Build's local database",
     lambda: "chat database found" if cursor_db else "no chat database yet"),
    ("Antigravity", any(os.path.isdir(os.path.join(home, ".gemini", d)) for d in ("antigravity-cli", "antigravity", "antigravity-ide")),
     "~/.gemini/antigravity-cli", lambda: sessions(".gemini/antigravity*/brain/*/.system_generated/logs")),
]
LINKED = {"Claude Code": "~/.claude", "Codex": "~/.codex", "Grok Build": "~/.cursor",
          "Antigravity": "~/.gemini/config"}
exports = [(name, os.path.join(home, ".second-look/exports", rel)) for name, rel in
           (("claude.ai export", "claude/conversations.json"), ("ChatGPT export", "chatgpt/conversations.json"),
            ("Gemini export", "gemini/MyActivity.json"))]

print("Found on this computer (Second Look reads these when you ask for a review):")
found = []
for name, present, where, detail in apps:
    if present:
        found.append(name)
        print(f"  {name:<18}{where}: {detail()}")
    else:
        print(f"  {name:<18}not installed")
for name, path in exports:
    print(f"  {name:<18}" + ("found" if os.path.exists(path) else "not added (optional)"))

print("\nAn install will:")
print("  Copy the skill to ~/.agents/skills/second-look")
for name in found:
    if name not in LINKED:
        continue
    folder = LINKED[name]
    print(f"  Link it into {folder}/skills for {name}")
print("  Create ~/.second-look for your profile, reports and exports")
if "Claude Code" in found and 0 < retention < 365:
    if sys.argv[3] == "yes":
        print(f"  Change Claude Code's history from {retention} to 365 days")
    else:
        print("  Leave Claude Code history settings as they are")
schedule = os.path.join(home, ".second-look", "schedule.json")
state = json.load(open(schedule)) if os.path.exists(schedule) else {}
if state.get("enabled"):
    n = state["every_days"]
    print("  Keep your recurring review " + ("every day" if n == 1 else f"every {n} days"))
PY
}

if [ "$mode" = "check" ]; then
  report
  echo
  echo "Nothing was changed. To install, run without --check."
  exit 0
fi

# Use the files next to this script when run from a clone; otherwise download them.
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$here" ] && [ -f "$here/$SKILL_PATH/SKILL.md" ]; then
  src="$here/$SKILL_PATH"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$tmp"
  src="$(echo "$tmp"/*/"$SKILL_PATH")"
fi

report
echo

# One shared copy, linked into each app that's installed.
mkdir -p "$(dirname "$SHARED")"
rm -rf "$SHARED"
cp -R "$src" "$SHARED"
echo "Installed to $SHARED"

link() {
  local tool_dir="$1" name="$2" dest="$1/skills/second-look"
  [ -d "$tool_dir" ] || return 0
  mkdir -p "$tool_dir/skills"
  if [ -e "$dest" ] && [ ! -L "$dest" ]; then
    echo "Skipped $name: $dest already exists and isn't a link. Remove it and run this again."
    return 0
  fi
  ln -sfn "$SHARED" "$dest"
  echo "Linked for $name: $dest"
}
link "$HOME/.claude" "Claude Code"
link "$HOME/.codex" "Codex"
link "$HOME/.cursor" "Grok Build"
# Antigravity loads global skills from ~/.gemini/config/skills.
if ls -d "$HOME"/.gemini/antigravity* >/dev/null 2>&1; then
  mkdir -p "$HOME/.gemini/config"
  link "$HOME/.gemini/config" "Antigravity"
fi

# Honor explicit opt-in without shortening the existing history setting.
if [ -d "$HOME/.claude" ] && [ "$current_retention" -gt 0 ] && [ "$current_retention" -lt 365 ] && [ "$retention" = "yes" ]; then
  python3 - "$SETTINGS" <<'PY'
import json, os, shutil, sys
p = sys.argv[1]
s = json.load(open(p)) if os.path.exists(p) else {}
if os.path.exists(p):
    shutil.copy2(p, p + ".bak")
s["cleanupPeriodDays"] = 365
os.makedirs(os.path.dirname(p), exist_ok=True)
with open(p, "w") as f:
    json.dump(s, f, indent=2)
PY
  echo "Set cleanupPeriodDays to 365 in $SETTINGS (previous file saved as settings.json.bak)"
fi

mkdir -p "$HOME_DIR/exports/claude" "$HOME_DIR/exports/chatgpt" "$HOME_DIR/exports/gemini" "$HOME_DIR/reports"

# A recurring review is set up after the first report, not here. On reinstall, refresh the
# local job's copy of schedule.py if one is running.
python3 "$SHARED/scripts/schedule.py" refresh

# Name the apps that can start a review, so the next step fits this computer.
apps="$(python3 - "$HOME" <<'PY2'
import glob, os, sys
home = sys.argv[1]
found = [name for name, present in (
    ("Claude Code", os.path.isdir(os.path.join(home, ".claude"))),
    ("Codex", os.path.isdir(os.path.join(home, ".codex"))),
    ("Grok Build", os.path.isdir(os.path.join(home, ".cursor"))),
    ("Antigravity", bool(glob.glob(os.path.join(home, ".gemini", "antigravity*"))))) if present]
if len(found) > 1:
    print(", ".join(found))
PY2
)"

echo
echo "Done. To start your first review, ask for \"a Second Look\" in the app you installed it from."
if [ -n "$apps" ]; then
  echo "Any of these apps can start one: $apps. Each review reads them all."
fi
echo "After your first report, Second Look offers to add claude.ai, ChatGPT or Gemini history"
echo "and to repeat the review every two weeks."
