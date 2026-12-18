import json
from pathlib import Path
import tempfile
import unittest

from bridge import connect, record, active
from claude_sessions import transcript_tail


class ClaudeSessionTests(unittest.TestCase):
    def test_transcript_turns(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            events = [
                {"type": "user", "message": {"content": "Última pregunta"}},
                {"type": "assistant", "message": {"stop_reason": "end_turn"}},
            ]
            path.write_text("\n".join(map(json.dumps, events)), encoding="utf8")
            self.assertEqual(transcript_tail(path), ("Última pregunta", "done"))
            with path.open("a", encoding="utf8") as f:
                f.write("\n" + json.dumps({"type": "user", "message": {"content": "Otra"}}))
            self.assertEqual(transcript_tail(path), ("Otra", "working"))

    def test_cursor_event_argument_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            db = connect(Path(folder))
            record(db, "cursor", {"_isla_event": "beforeSubmitPrompt",
                                  "conversation_id": "abc", "prompt": "Hola"}, 10)
            record(db, "cursor", {"_isla_event": "stop", "conversation_id": "abc"}, 11)
            row = active(db, 12)[0]
            self.assertEqual((row["state"], row["prompt"]), ("done", "Hola"))
            db.close()
