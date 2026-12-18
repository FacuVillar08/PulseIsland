"""Opt-in, loopback-only bridge for the ChatGPT browser extension."""
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from queue import SimpleQueue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from bridge import ROOT, connect

PORT = 47631
TOKEN_FILE = ROOT / "chatgpt-pairing.txt"
CLAUDE_TOKEN_FILE = ROOT / "claude-pairing.txt"


def pairing_token(provider="chatgpt"):
    ROOT.mkdir(parents=True, exist_ok=True)
    path = CLAUDE_TOKEN_FILE if provider == "claude_web" else TOKEN_FILE
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32), encoding="ascii")
    return path.read_text(encoding="ascii").strip()


class WebBridge:
    def __init__(self):
        self.server = None
        self.tokens = {}
        self.viewed = SimpleQueue()

    def start(self, providers=("chatgpt",)):
        tokens = {provider: pairing_token(provider) for provider in providers
                  if provider in ("chatgpt", "claude_web")}
        if self.server:
            self.tokens.update(tokens)
            return
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                auth = self.headers.get("Authorization", "")
                origin = self.headers.get("Origin", "")
                provider = next((name for name, token in bridge.tokens.copy().items()
                                 if hmac.compare_digest(auth, "Bearer " + token)), None)
                if (self.path != "/event" or not provider
                        or (origin and not origin.startswith("chrome-extension://"))):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 131072:
                        raise ValueError()
                    data = json.loads(self.rfile.read(size))
                    sid = str(uuid.UUID(str(data["id"])))
                    state = data.get("state")
                    if state not in ("working", "done", "ready", "stopped"):
                        raise ValueError()
                    prompt = str(data.get("prompt") or "")[:24000]
                    key = hashlib.sha256((provider + "/" + sid).encode()).hexdigest()[:16]
                    if data.get("viewed") is True and state == "done":
                        bridge.viewed.put(key)
                    now = time.time()
                    db = connect()
                    try:
                        with db:
                            old = db.execute("SELECT state,since FROM sessions WHERE id=?", (key,)).fetchone()
                            since = old["since"] if old and old["state"] == state else now
                            db.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?,?,?,?,?)",
                                       (key, provider, provider, "Claude" if provider == "claude_web" else "ChatGPT", state, now, since))
                            db.execute("INSERT OR REPLACE INTO links VALUES (?,?)", (key, sid))
                            if prompt:
                                db.execute("INSERT OR REPLACE INTO prompts VALUES (?,?)", (key, prompt))
                    finally:
                        db.close()
                    self.send_response(204)
                    self.end_headers()
                except (ValueError, KeyError, TypeError, OSError):
                    self.send_error(400)
                except Exception:
                    self.send_error(500)

        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        self.tokens.update(tokens)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def disable(self, provider):
        self.tokens.pop(provider, None)
        self.clear(provider)
        (CLAUDE_TOKEN_FILE if provider == "claude_web" else TOKEN_FILE).unlink(missing_ok=True)
        if not self.tokens:
            self.stop()

    @staticmethod
    def clear(provider):
        db = connect()
        with db:
            db.execute("DELETE FROM prompts WHERE id IN (SELECT id FROM sessions WHERE source=?)", (provider,))
            db.execute("DELETE FROM links WHERE id IN (SELECT id FROM sessions WHERE source=?)", (provider,))
            db.execute("DELETE FROM sessions WHERE source=?", (provider,))
        db.close()

    def stop(self, revoke=False):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.tokens.clear()
        for provider in ("chatgpt", "claude_web"):
            self.clear(provider)
        if revoke:
            TOKEN_FILE.unlink(missing_ok=True)
