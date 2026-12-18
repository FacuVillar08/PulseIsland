"""Read recent Claude Desktop Code session metadata and transcript tails."""
import hashlib
import json
import os
from pathlib import Path
import time
from threading import Thread
import uuid


def desktop_roots():
    home = Path.home()
    local = Path(os.getenv("LOCALAPPDATA", home / "AppData/Local"))
    roaming = Path(os.getenv("APPDATA", home / "AppData/Roaming"))
    yield roaming / "Claude"
    yield from (local / "Claude-Data").glob("claude_*")
    yield from (local / "Packages").glob("Claude_*/LocalCache/Roaming/Claude")


def transcript_tail(path, with_marker=False):
    """Read only the end of a transcript. Never modify Claude files."""
    with path.open("rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - 262144))
        if size > 262144:
            f.readline()
        lines = f.readlines()
    prompt, state, marker = "", None, None
    for line in lines:
        try:
            item = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if item.get("isSidechain"):
            continue
        kind = item.get("type")
        if kind == "last-prompt" and isinstance(item.get("lastPrompt"), str):
            prompt = item["lastPrompt"][:24000]
        elif kind in ("user", "assistant"):
            msg = item.get("message") or {}
            content = msg.get("content")
            if kind == "user":
                if isinstance(content, str):
                    prompt = content[:24000]
                elif isinstance(content, list):
                    texts = [b.get("text", "") for b in content
                             if isinstance(b, dict) and b.get("type") == "text"]
                    if texts:
                        prompt = "\n".join(texts)[:24000]
                state = "working"
            else:
                state = "done" if msg.get("stop_reason") == "end_turn" else "working"
                if state == "done":
                    marker = item.get("uuid") or msg.get("id")
    return (prompt, state, marker) if with_marker else (prompt, state)


def session_rows(now=None):
    now = time.time() if now is None else now
    projects = Path(os.getenv("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
    rows = {}
    for root in desktop_roots():
        for path in (root / "claude-code-sessions").glob("*/*/local_*.json"):
            try:
                if now - path.stat().st_mtime > 86400:
                    continue
                data = json.loads(path.read_text(encoding="utf-8"))
                sid = str(uuid.UUID(str(data["cliSessionId"])))
                desktop_id = str(data["sessionId"]).removeprefix("local_")
                uuid.UUID(desktop_id)
                if data.get("isArchived"):
                    continue
                key = hashlib.sha256(f"claude/{sid}".encode()).hexdigest()[:16]
                updated = float(data.get("lastActivityAt") or 0) / 1000
                prompt, state, marker = "", None, None
                for transcript in projects.glob(f"*/{sid}.jsonl"):
                    stat = transcript.stat()
                    updated = max(updated, stat.st_mtime)
                    prompt, state, marker = transcript_tail(transcript, with_marker=True)
                    break
                if not state:
                    continue  # Metadata alone does not establish a running turn.
                if state == "working" and now - updated > 900:
                    continue
                rows[key] = dict(id=key, source="claude_desktop_code", brand="claude",
                                 label=str(data.get("title") or "Claude Code")[:100],
                                 state=state, updated=updated, since=updated,
                                 prompt=prompt, desktop_id=desktop_id, thread_id=sid,
                                 turn_marker=marker)
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return list(rows.values())


class ClaudeCodeSessions:
    def __init__(self):
        self.rows = []
        from threading import Event
        self.wake = Event()

    def refresh(self):
        self.wake.set()

    def start(self):
        Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                fresh = session_rows()
                previous = {r["id"]: r for r in self.rows}
                for row in fresh:
                    old = previous.get(row["id"])
                    if old and old["state"] == row["state"] and old.get("turn_marker") == row.get("turn_marker"):
                        row["since"] = old["since"]
                    elif old:
                        row["since"] = time.time()
                self.rows = fresh
            except Exception:
                pass
            self.wake.wait(3)
            self.wake.clear()
