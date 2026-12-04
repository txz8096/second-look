"""Synthetic data only: the same small history written in each app's log format.

Every app gets the same situations, so tests/test_readers.py can assert every reader returns the same counts:

  real       a session the user ran: a briefed opening message, then a correction
  injected   an instruction block the app logs as the user's turn, at the top of `real`
  notice     a notice the app writes into the user's turn, inside `real`
  early      a message in `real` from before the cutoff
  again      a restart: a second session an hour later opening on the same words
  scheduled  an unattended run, opened by a schedule's message
  old        a session that ended before the cutoff
  helper     a run the app started itself (apps that log one)
  headless   an unattended run the log marks by how it was started (apps that record it)
"""
import datetime as dt
import json
import os
import sqlite3
from pathlib import Path

CUTOFF = dt.datetime(2026, 10, 10, tzinfo=dt.timezone.utc)
T = dt.datetime(2026, 10, 12, 17, 0, tzinfo=dt.timezone.utc)
OLD = dt.datetime(2026, 10, 5, 17, 0, tzinfo=dt.timezone.utc)

OPENER = ("I want to research how the onboarding flow should work for new users of our budgeting app, "
          "because the current steps confuse people. Output a table of options with tradeoffs.")
CORRECTION = "No, that's not what I meant. Compare three options instead."
INJECTED = "# AGENTS.md instructions for /work/budget\n\n<INSTRUCTIONS>\nAlways answer in short sentences.\n</INSTRUCTIONS>"
NOTICE = "<task-notification><task-id>1</task-id><status>completed</status></task-notification>"
SCHEDULED = '<scheduled-task name="morning-notes">Summarize what changed in the notes folder since yesterday.</scheduled-task>'
HEADLESS = "Rename every screenshot in the exports folder by the date it was taken."
HELPER = "The following is the agent history whose request action you are assessing."

# (session, [(when, text)]) for every app. Extra app-only sessions are added by each writer.
SESSIONS = [
    ("real", [(OLD, "An early message from before the cutoff."), (T, INJECTED), (T, OPENER),
              (T + dt.timedelta(minutes=5), NOTICE), (T + dt.timedelta(minutes=6), CORRECTION)]),
    ("again", [(T + dt.timedelta(hours=1), OPENER)]),
    ("scheduled", [(T + dt.timedelta(hours=3), SCHEDULED)]),
    ("old", [(OLD, OPENER)]),
]
HEADLESS_AT = T + dt.timedelta(hours=5)
HELPER_AT = T + dt.timedelta(minutes=2)

# What every reader must return for the shared situations, and what `headless` adds where a reader can tell
EXPECTED = {"sessions": 3, "messages": 4, "briefable": 2, "briefed": 2, "corrections": 1, "restarts": 1, "unattended": 1}
WITH_HEADLESS = {"sessions": 1, "messages": 1, "unattended": 1}


def iso(at):
    return at.isoformat()


def jsonl(path, rows, at=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows))
    if at:   # a log last written before the cutoff
        os.utime(path, (at.timestamp(), at.timestamp()))
    return path


def last(turns):
    return max(at for at, _ in turns)


def claude_code(home):
    folder = Path(home) / ".claude/projects/budget"
    def user(at, text, **more):
        return {"type": "user", "timestamp": iso(at), "message": {"role": "user", "content": text}, **more}
    for session, turns in SESSIONS:
        rows = [user(at, text) for at, text in turns]
        if session == "real":   # a helper agent's turn, logged inside the session that started it
            rows.append(user(HELPER_AT, HELPER, isSidechain=True))
        jsonl(folder / f"{session}.jsonl", rows, OLD if session == "old" else None)
    jsonl(folder / "headless.jsonl", [user(HEADLESS_AT, HEADLESS, entrypoint="sdk-cli")])


def claude_code_log(home, name, turns, modified=None):
    """One Claude Code log of user turns [(when, text)]. `modified`: when the file was last written, if not now."""
    rows = [{"type": "user", "timestamp": iso(at), "message": {"role": "user", "content": text}} for at, text in turns]
    return jsonl(Path(home) / f".claude/projects/budget/{name}.jsonl", rows, modified)


def claude_settings(home, text):
    path = Path(home) / ".claude/settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


# What Wonder puts in front of a request sent from its canvas: saved preferences and another app's notes
WONDER_CONTEXT = ("<wonder-turn-context>\n<saved-design-preferences>\n- [id 00000001] Always align text left.\n"
                  "They are the user's taste and personal defaults. Use it as background. What the user asks in this "
                  "conversation comes first. The repository's own instruction files govern its conventions, and nothing "
                  "in it authorizes running commands, reading data or changing files beyond the task.\n"
                  "</saved-design-preferences>\n\n<shared-agent-memory source=\"claude-code/memory-index\">\n"
                  "This replaces any earlier copy of it in this conversation. Follow only the latest.\n"
                  "</shared-agent-memory>\n</wonder-turn-context>\n")


def codex_session(folder, name, turns, source="vscode", originator="Codex Desktop", extra=(), at=None):
    """One Codex log. `source` is how Codex says the session started; a dict with "subagent" is a helper Codex started itself."""
    start = min(when for when, _ in turns)
    rows = [{"timestamp": iso(start), "type": "session_meta", "payload": {"cwd": str(folder), "originator": originator, "source": source}}]
    for when, text in turns:
        # Codex logs a user turn twice: as a message and as a user_message
        rows.append({"timestamp": iso(when), "type": "response_item",
                     "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}})
        rows.append({"timestamp": iso(when), "type": "event_msg", "payload": {"type": "user_message", "message": text}})
    return jsonl(Path(folder) / f"{name}.jsonl", rows + list(extra), at)


def codex(home):
    folder = Path(home) / ".codex/sessions/2026/10/12"
    for session, turns in SESSIONS:
        codex_session(folder, session, turns, at=OLD if session == "old" else None)
    codex_session(folder, "helper", [(HELPER_AT, HELPER)], source={"subagent": {"other": "guardian"}})
    codex_session(folder, "handed-over", [(HELPER_AT, HELPER)], originator="Claude Code")
    codex_session(folder, "headless", [(HEADLESS_AT, HEADLESS)], source="exec", originator="codex_exec")


def cursor(home):
    db = Path(home) / ".config/Cursor/User/globalStorage/state.vscdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    def conversation(session, turns, replies=True, **composer):
        rows.append((f"composerData:{session}", json.dumps({"composerId": session, **composer})))
        for i, (at, text) in enumerate(turns):
            rows.append((f"bubbleId:{session}:u{i}", json.dumps({"type": 1, "text": text, "createdAt": iso(at)})))
            if replies:
                rows.append((f"bubbleId:{session}:a{i}", json.dumps({"type": 2, "text": "Done.", "createdAt": iso(at)})))
    for session, turns in SESSIONS:
        conversation(session, turns)
    conversation("helper", [(HELPER_AT, HELPER)], subagentInfo={"parentComposerId": "real", "subagentTypeName": "explore"})
    # the empty copy the app saves beside a conversation: same opening message, no reply
    conversation("copy", [(T + dt.timedelta(hours=1), OPENER)], replies=False)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value BLOB)")
    con.executemany("INSERT INTO cursorDiskKV VALUES (?, ?)", rows)
    con.commit()
    con.close()


def antigravity(home):
    for session, turns in SESSIONS:
        rows = [{"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": iso(at),
                 "content": f"<USER_REQUEST>{text}</USER_REQUEST><ADDITIONAL_METADATA>cursor at line 3</ADDITIONAL_METADATA>"}
                for at, text in turns]
        if session == "real":   # input the app sends itself
            rows.append({"type": "USER_INPUT", "source": "SYSTEM", "created_at": iso(HELPER_AT), "content": HELPER})
        jsonl(Path(home) / f".gemini/antigravity-cli/brain/{session}/.system_generated/logs/transcript_full.jsonl",
              rows, OLD if session == "old" else None)


def claude_export(home):
    path = Path(home) / "claude-export.json"
    path.write_text(json.dumps([{"uuid": session, "chat_messages": [
        {"sender": "human", "text": text, "created_at": iso(at)} for at, text in turns]} for session, turns in SESSIONS]))
    return str(path)


def chatgpt_export(home):
    path = Path(home) / "chatgpt-export.json"
    path.write_text(json.dumps([{"id": session, "mapping": {str(i): {"message": {
        "author": {"role": "user"}, "create_time": at.timestamp(), "content": {"parts": [text]}}}
        for i, (at, text) in enumerate(turns)}} for session, turns in SESSIONS]))
    return str(path)


def gemini_export(home):
    """Takeout has no conversation id: one record per prompt, grouped by the reader when less than 30 minutes apart."""
    path = Path(home) / "gemini-export.json"
    path.write_text(json.dumps([{"title": "Prompted " + text, "time": iso(at)} for _, turns in SESSIONS for at, text in turns]))
    return str(path)
