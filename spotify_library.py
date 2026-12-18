"""Optional Spotify library access via PKCE. Tokens stay in memory."""
import base64
import hashlib
import json
import secrets
import time
import urllib.parse as url
import urllib.request as http
from http.server import HTTPServer, BaseHTTPRequestHandler
from queue import Queue, Empty
from threading import Thread
import webbrowser

REDIRECT = "http://127.0.0.1:8765/callback"


class Library:
    def __init__(self):
        self.status = "Sin conectar"
        self.favorite = None
        self.uri = None
        self.commands = Queue()
        self.track = None
        self.generation = 0

    def connect(self, client_id):
        self.generation += 1
        generation = self.generation
        self.status = "Autorizando"
        def run():
            try:
                verifier = secrets.token_urlsafe(48)
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
                state = secrets.token_urlsafe(24)
                result = {}
                class Callback(BaseHTTPRequestHandler):
                    def do_GET(self):
                        parsed = url.urlparse(self.path)
                        params = url.parse_qs(parsed.query)
                        if parsed.path != "/callback" or params.get("state", [""])[0] != state:
                            self.send_error(400)
                            return
                        result.update({k:v[0] for k,v in params.items()})
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b"Isla: authorization received. You can close this tab.")
                    def log_message(self, *args):
                        pass
                with HTTPServer(("127.0.0.1", 8765), Callback) as server:
                    server.timeout = 1
                    webbrowser.open("https://accounts.spotify.com/authorize?" + url.urlencode({
                        "client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT,
                        "scope": "user-read-currently-playing user-library-read user-library-modify",
                        "code_challenge_method": "S256", "code_challenge": challenge, "state": state}))
                    deadline = time.time()+180
                    while not result and time.time()<deadline and generation == self.generation:
                        server.handle_request()
                if "code" not in result:
                    raise RuntimeError("Autorización cancelada")
                def exchange(fields):
                    req = http.Request("https://accounts.spotify.com/api/token",
                        data=url.urlencode(fields).encode())
                    with http.urlopen(req, timeout=15) as response:
                        return json.load(response)
                token = exchange(dict(grant_type="authorization_code", code=result["code"],
                    redirect_uri=REDIRECT, client_id=client_id, code_verifier=verifier))
                expires = time.time()+token["expires_in"]-60
                previous = None
                def api(path, method="GET"):
                    req = http.Request("https://api.spotify.com/v1/" + path, method=method,
                        headers={"Authorization": "Bearer "+token["access_token"]})
                    with http.urlopen(req, timeout=15) as response:
                        raw = response.read()
                        return json.loads(raw) if raw else None
                while generation == self.generation:
                    if time.time() >= expires:
                        fresh = exchange(dict(grant_type="refresh_token", refresh_token=token["refresh_token"],
                                              client_id=client_id))
                        token.update(fresh)
                        expires = time.time()+fresh["expires_in"]-60
                    current = self.track
                    if current != previous:
                        self.favorite = self.uri = None
                        previous = current
                        if current:
                            data = api("me/player/currently-playing") or {}
                            item = data.get("item") or {}
                            artists = [a["name"].casefold() for a in item.get("artists", [])]
                            if item.get("name", "").casefold() == current[0].casefold() and current[1].casefold() in artists:
                                self.uri = item.get("uri")
                                if self.uri:
                                    self.favorite = api("me/library/contains?"+url.urlencode({"uris":self.uri}))[0]
                    self.status = "Conectado"
                    try:
                        command = self.commands.get(timeout=2)
                    except Empty:
                        continue
                    if command == self.uri and self.uri and self.favorite is not None:
                        api("me/library?"+url.urlencode({"uris":self.uri}), "DELETE" if self.favorite else "PUT")
                        self.favorite = not self.favorite
            except Exception as exc:
                if generation == self.generation:
                    self.status = "Error · " + type(exc).__name__
                    self.favorite = self.uri = None
        Thread(target=run, daemon=True).start()

    def disconnect(self):
        self.generation += 1
        self.status = "Sin conectar"
        self.favorite = self.uri = None

    def toggle(self):
        if self.uri and self.favorite is not None:
            self.commands.put(self.uri)
