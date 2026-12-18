"""Track completed turns until their session is viewed in Isla."""
import json
import time


class UnreadTurns:
    def __init__(self, path=None):
        self.path = path
        self.started = time.time()
        self.states = {}
        self.markers = {}
        self.pending = {}
        if path:
            try:
                data = json.loads(path.read_text(encoding="utf8"))
                if isinstance(data, dict):
                    self.pending = data
            except (OSError, ValueError):
                pass

    def save(self):
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.pending), encoding="utf8")
            tmp.replace(self.path)
        except OSError:
            pass

    def observe(self, rows):
        completed = []
        for row in rows:
            key, state = row["id"], row["state"]
            previous = self.states.get(key)
            marker = row.get("turn_marker")
            old_marker = self.markers.get(key)
            if marker:
                self.markers[key] = marker
            self.states[key] = state
            if state != "done" or (previous == "done" and (not marker or marker == old_marker)):
                continue
            # Existing completed sessions are historical on startup.
            if previous is None and row.get("since", 0) < self.started:
                continue
            self.pending[key] = row["brand"]
            completed.append(row)
        if completed:
            self.save()
        return completed

    def count(self, brand):
        return sum(value == brand for value in self.pending.values())

    def read(self, ids):
        changed = False
        for key in ids:
            if key in self.pending:
                del self.pending[key]
                changed = True
        if changed:
            self.save()
        return changed
