import tempfile
import unittest
from pathlib import Path

from unread import UnreadTurns


class UnreadTests(unittest.TestCase):
    def test_completion_persists_until_viewed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "unread.json"
            tracker = UnreadTurns(path)
            row = dict(id="a", brand="codex", state="working", since=1)
            self.assertFalse(tracker.observe([row]))
            row["state"] = "done"
            self.assertEqual(tracker.observe([row]), [row])
            self.assertFalse(tracker.observe([row]))
            restored = UnreadTurns(path)
            self.assertEqual(restored.count("codex"), 1)
            restored.read(["a"])
            self.assertEqual(UnreadTurns(path).count("codex"), 0)

    def test_old_completions_do_not_notify_on_start(self):
        tracker = UnreadTurns()
        self.assertFalse(tracker.observe([dict(id="a", brand="claude", state="done", since=1)]))
