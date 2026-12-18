"""Standalone hook. Only the standard library is loaded by the host."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid

ROOT = Path(os.getenv("LOCALAPPDATA", Path.home())) / "Isla"
EVENTS = {
    "claude": "SessionStart UserPromptSubmit PermissionRequest Notification PostToolUse PostToolUseFailure Stop SessionEnd",
    "codex": "SessionStart UserPromptSubmit PermissionRequest PostToolUse Stop SessionEnd",
    "cursor": "sessionStart beforeSubmitPrompt postToolUse stop sessionEnd",
}


def connect(root=ROOT):
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "events.db", timeout=0.6)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, source TEXT, brand TEXT, label TEXT,
        state TEXT, updated REAL, since REAL)""")
    db.execute("CREATE TABLE IF NOT EXISTS prompts (id TEXT PRIMARY KEY, text TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS links (id TEXT PRIMARY KEY, thread_id TEXT)")
    return db


def record(db, source, data, now=None):
    now = time.time() if now is None else now
    event = data.get("hook_event_name") or data.get("_isla_event", "")
    if event not in EVENTS[source].split() or data.get("agent_id"):
        return
    sid = data.get("conversation_id") or data.get("session_id")
    if not sid:
        return
    key = hashlib.sha256(f"{source}/{sid}".encode()).hexdigest()[:16]
    state = "working"
    if event.lower() == "sessionend":
        with db:
            db.execute("DELETE FROM sessions WHERE id=?", (key,))
            db.execute("DELETE FROM prompts WHERE id=?", (key,))
            db.execute("DELETE FROM links WHERE id=?", (key,))
        return
    if event.lower() in ("stop", "sessionstart"):
        state = "done" if event.lower() == "stop" else "ready"
    if str(data.get("status") or data.get("stop_reason") or "").lower() in ("aborted", "cancelled", "canceled", "interrupted"):
        state = "stopped"
    if event == "Notification":
        if data.get("notification_type") not in ("idle_prompt", "permission_prompt", "elicitation_dialog"):
            return
        state = "waiting" if data["notification_type"] == "idle_prompt" else "urgent"
    if event == "PermissionRequest":
        state = "urgent"
    model = str(data.get("model") or "").lower()
    brand = source
    if source == "cursor":
        if any(m in model for m in ("claude", "sonnet", "opus", "haiku")):
            brand = "claude"
        elif "codex" in model:
            brand = "codex"
    path = data.get("cwd") or (data.get("workspace_roots") or [""])[0]
    label = str(path).replace("\\", "/").rstrip("/").split("/")[-1][:60]
    with db:
        db.execute("DELETE FROM sessions WHERE updated < ?", (now - 86400,))
        db.execute("DELETE FROM prompts WHERE id NOT IN (SELECT id FROM sessions)")
        db.execute("DELETE FROM links WHERE id NOT IN (SELECT id FROM sessions)")
        if source in ("codex", "claude"):
            try:
                thread_id = str(uuid.UUID(str(sid)))
                db.execute("INSERT OR REPLACE INTO links VALUES (?,?)", (key, thread_id))
            except ValueError:
                pass
        if event.lower() in ("userpromptsubmit", "beforesubmitprompt"):
            prompt = data.get("prompt") or data.get("user_prompt")
            if isinstance(prompt, str) and prompt.strip():
                db.execute("INSERT OR REPLACE INTO prompts VALUES (?,?)", (key, prompt))
        old = db.execute("SELECT * FROM sessions WHERE id=?", (key,)).fetchone()
        since = now
        if old:
            label = label or old["label"]
            if old["state"] == "working" and state == "working":
                since = old["since"]
            if not model:
                brand = old["brand"]
            if old["state"] in ("waiting", "urgent") and state in ("waiting", "urgent"):
                since = old["since"]
                if old["state"] == "urgent":
                    state = "urgent"
        db.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?,?,?,?,?)",
                   (key, source, brand, label or source.title(), state, now, since))


def active(db, now):
    stale = db.execute("SELECT id FROM sessions WHERE source IN ('chatgpt','claude_web') AND updated <= ?", (now-35,)).fetchall()
    if stale:
        with db:
            for row in stale:
                for table in ("prompts", "links", "sessions"):
                    db.execute(f"DELETE FROM {table} WHERE id=?", (row["id"],))
    return [dict(row) for row in db.execute("""
        SELECT sessions.*, prompts.text AS prompt, links.thread_id AS thread_id
        FROM sessions LEFT JOIN prompts USING(id) LEFT JOIN links USING(id)
        WHERE updated > ? - CASE WHEN source IN ('chatgpt','claude_web') THEN 35 ELSE CASE state
        WHEN 'done' THEN 300 WHEN 'stopped' THEN 300 WHEN 'ready' THEN 900 WHEN 'working' THEN 14400 ELSE 86400 END
        END
        ORDER BY CASE state WHEN 'urgent' THEN 0 WHEN 'waiting' THEN 1
        WHEN 'working' THEN 2 ELSE 3 END, updated DESC""", (now,))]


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin.buffer)
        for arg in sys.argv[2:]:
            if arg.startswith("--event="):
                payload["_isla_event"] = arg.partition("=")[2]
        record(connect(), sys.argv[1], payload)
    except Exception:
        pass  # The host must keep running even when Isla is unavailable.
    print("{}")
