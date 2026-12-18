import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from bridge import active, connect, record
from hooks import update


class Integration(unittest.TestCase):
    def test_latest_prompt_and_usage(self):
        from usage import summarize
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        path = self.root / "usage.jsonl"
        records = [
            {"type": "user", "sessionId": "abc", "timestamp": now.isoformat(),
             "message": {"content": "ultimo pedido"}},
            {"type": "assistant", "timestamp": now.isoformat(),
             "message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 5}}},
        ]
        path.write_text("\n".join(map(json.dumps, records)), encoding="utf8")
        counts, rate, prompts = summarize(path, "claude", now.date()-timedelta(days=6))
        self.assertEqual(sum(counts.values()), 15)
        self.assertEqual(list(prompts.values()), ["ultimo pedido"])

    def test_hook_replaces_prompt(self):
        self.send("codex", "UserPromptSubmit", prompt="primero")
        self.send("codex", "UserPromptSubmit", now=2, prompt="ultimo")
        self.assertEqual(active(self.db, 3)[0]["prompt"], "ultimo")
        self.send("codex", "SessionEnd", now=4)
        self.assertEqual(self.db.execute("SELECT count(*) FROM prompts").fetchone()[0], 0)

    def test_local_codex_lifecycle(self):
        from codex_local import read_session
        from datetime import datetime, timezone
        now = time.time()
        stamp = datetime.fromtimestamp(now, timezone.utc).isoformat()
        path = self.root / "rollout-test.jsonl"
        meta = {"type":"session_meta", "payload":{"id":"test", "source":"vscode", "cwd":"C:/test"}}
        event = {"type":"event_msg", "timestamp":stamp, "payload":{"type":"task_started"}}
        path.write_text(json.dumps(meta)+"\n"+json.dumps(event)+"\n", encoding="utf8")
        self.assertEqual(read_session(path, now)["state"], "working")
        event["payload"]["type"] = "task_complete"
        with path.open("a", encoding="utf8") as f:
            f.write(json.dumps(event)+"\n")
        self.assertEqual(read_session(path, now)["state"], "done")

    def test_cover_never_reused_for_another_track(self):
        from music import Music
        music = Music()
        music.cover = b"old cover"
        music.cover_key = ("Old", "Artist")
        self.assertEqual(music.cover_for(("Old", "Artist")), b"old cover")
        self.assertEqual(music.cover_for(("New", "Artist")), b"")
        self.assertEqual(music.cover_for(("Old", "Other")), b"")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = connect(self.root)
        self.addCleanup(self.db.close)

    def send(self, source, event, sid="1", now=1, **fields):
        record(self.db, source, dict(session_id=sid, hook_event_name=event, **fields), now)

    def test_six_conversations(self):
        for i in range(3):
            self.send("cursor", "beforeSubmitPrompt", conversation_id=str(i), model="claude-sonnet")
            self.send("cursor", "postToolUse", conversation_id=str(i))
        self.send("claude", "UserPromptSubmit")
        self.send("codex", "UserPromptSubmit")
        self.send("codex", "UserPromptSubmit", "2")
        self.send("claude", "Stop", agent_id="child")
        rows = active(self.db, 2)
        self.assertEqual(len(rows), 6)
        self.assertEqual(sum(row["brand"]=="claude" for row in rows), 4)
        self.assertTrue(all(row["state"]=="working" for row in rows))

    def test_attention(self):
        self.send("claude", "PermissionRequest")
        self.send("claude", "Notification", now=10, notification_type="permission_prompt")
        self.send("claude", "Notification", now=12, notification_type="idle_prompt")
        self.assertEqual(active(self.db, 13)[0]["since"], 1)
        self.assertEqual(active(self.db, 13)[0]["state"], "urgent")
        self.send("claude", "PostToolUse", now=14)
        self.assertEqual(active(self.db, 14)[0]["state"], "working")
        self.send("claude", "Stop", now=15)
        self.assertEqual(active(self.db, 15)[0]["state"], "done")
        self.assertFalse(active(self.db, 316))
        self.send("codex", "PermissionRequest", now=330)
        self.send("codex", "SessionEnd", now=331)
        self.assertFalse(active(self.db, 332))

    def test_no_guesses(self):
        self.send("cursor", "beforeSubmitPrompt", model="auto")
        self.assertEqual(active(self.db, 2)[0]["brand"], "cursor")

    def test_hook_process(self):
        payload = dict(session_id="xyz", hook_event_name="PermissionRequest",
                       cwd="C:/Private/Isla", prompt="not-saved")
        r = subprocess.run([sys.executable, "-I", "-S", "bridge.py", "codex"],
                           input=json.dumps(payload), text=True, capture_output=True,
                           env={**os.environ, "LOCALAPPDATA": str(self.root)}, check=True)
        self.assertEqual(json.loads(r.stdout), {})
        db = connect(self.root / "Isla")
        self.addCleanup(db.close)
        rows = active(db, time.time())
        self.assertEqual(rows[0]["label"], "Isla")
        self.assertEqual(rows[0]["state"], "urgent")
        self.assertNotIn("not-saved", str(rows))
        self.assertNotIn("xyz", str(rows))

    def test_reversible(self):
        for app in ("claude", "codex", "cursor"):
            path = self.root / (app+".json")
            old = {"hooks":{"stop" if app=="cursor" else "Stop":
                   [{"command":"other"}] if app=="cursor" else [{"hooks":[{"type":"command","command":"other"}]}]},
                   "existing":True}
            if app == "cursor":
                old["version"] = 1
            path.write_text(json.dumps(old))
            update(app, path)
            first = path.read_bytes()
            update(app, path)
            self.assertEqual(first, path.read_bytes())
            update(app, path, True)
            self.assertEqual(json.loads(path.read_bytes()), old)

    def test_invalid_config_untouched(self):
        path = self.root / "bad.json"
        path.write_text("{")
        with self.assertRaises(ValueError):
            update("claude", path)
        self.assertEqual(path.read_text(), "{")


class Interface(unittest.TestCase):
    def test_missing_cover_renders_neutral_placeholder(self):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QImage, QPainter
        import art
        image = QImage(96, 96, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        art.cover(painter, QRectF(0, 0, 96, 96), QImage())
        painter.end()
        self.assertGreater(image.pixelColor(48, 48).alpha(), 0)
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)

    def test_panels(self):
        from isla import QApplication, Island
        app = QApplication.instance() or QApplication([])
        window = Island(True)
        window.timer.stop()
        self.addCleanup(window.tray.hide)
        for panel, size in [("",(212,36)), ("claude",(366,240)), ("codex",(366,148)),
                            ("all",(366,332)), ("music",(340,120))]:
            window.open_panel(panel)
            self.assertEqual(window.goal()[:2], size)
            window.geometry_now = window.goal()
            self.assertFalse(window.grab().isNull())
        self.assertEqual(len(window.clicks),4)
        for _ in range(3):
            window.cycle()
        self.assertEqual(window.goal()[:2], (124,36))
        self.assertFalse(window.rows)
        window.close()


if __name__ == "__main__":
    unittest.main()

