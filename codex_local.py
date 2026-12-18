"""Read lifecycle metadata from local Codex session files. No transcript storage."""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from threading import Thread
import time


def user_text(content):
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content
                         if isinstance(part, dict) and part.get("type") in ("text", "input_text")).strip()
    return ""


def timestamp(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError, AttributeError):
        return 0


def read_session(path, now):
    try:
        with path.open("rb") as f:
            meta = json.loads(f.readline(65536)).get("payload", {})
            sid = meta.get("id")
            if not sid or meta.get("source") not in ("vscode", "cli", "appServer", "exec"):
                return None
            f.seek(max(0, path.stat().st_size-262144))
            if f.tell():
                f.readline()
            state = None
            stamp = 0
            prompt = ""
            for line in f:
                if b'"response_item"' in line and b'"user"' in line:
                    try:
                        item = json.loads(line).get("payload") or {}
                        if item.get("role") == "user" and item.get("type") == "message":
                            candidate = user_text(item.get("content"))
                            if candidate and not candidate.startswith(("<environment_context>", "<user_instructions>", "<system-reminder>", "<permissions instructions>", "<skills_instructions>")):
                                prompt = candidate
                    except (ValueError, TypeError, AttributeError):
                        pass
                if b'"event_msg"' not in line:
                    continue
                try:
                    event = json.loads(line)
                    if event.get("type") != "event_msg":
                        continue
                    kind = event.get("payload", {}).get("type")
                    if kind in ("task_started", "task_complete", "turn_aborted"):
                        state = {"task_started":"working", "task_complete":"done",
                                 "turn_aborted":"stopped"}[kind]
                        stamp = timestamp(event.get("timestamp"))
                except (ValueError, TypeError):
                    continue
            ttl = 1800 if state == "working" else 300
            if not state or not -1 <= now-stamp < ttl:
                return None
            key = hashlib.sha256(f"codex/{sid}".encode()).hexdigest()[:16]
            label = str(meta.get("cwd") or "Codex").replace("\\", "/").rstrip("/").split("/")[-1][:60]
            return dict(id=key, source="codex", brand="codex", label=label,
                        state=state, updated=stamp, since=stamp, thread_id=sid, prompt=prompt)
    except (OSError, ValueError, TypeError):
        return None


class CodexLocal:
    def __init__(self):
        self.rows = []
        self.enabled = True
        from threading import Event
        self.wake = Event()

    def refresh(self):
        self.wake.set()

    def start(self):
        Thread(target=self.run, daemon=True).start()

    def run(self):
        root = Path(os.getenv("CODEX_HOME", Path.home()/".codex"))/"sessions"
        cache = {}
        while True:
            try:
                if not self.enabled:
                    self.rows = []
                    self.wake.wait(3)
                    self.wake.clear()
                    continue
                # Rollout filenames begin with their creation time.
                paths = sorted(root.rglob("rollout-*.jsonl"), key=lambda p:p.name, reverse=True)[:60]
                fresh = {}
                now = time.time()
                for path in paths:
                    stat = path.stat()
                    signature = (stat.st_size, stat.st_mtime_ns)
                    previous = cache.get(path)
                    if previous and previous[0] == signature:
                        row = previous[1]
                    else:
                        row = read_session(path, now)
                    fresh[path] = (signature, row)
                cache = fresh
                self.rows = [r for _,r in cache.values() if r and
                             now-r["updated"] < (1800 if r["state"] == "working" else 300)]
            except OSError:
                pass
            self.wake.wait(3)
            self.wake.clear()
