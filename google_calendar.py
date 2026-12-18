"""Optional Google Calendar read-only integration."""
import json
from datetime import datetime, timedelta, timezone
from threading import Thread
import time
from bridge import ROOT

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


class GoogleCalendar:
    def __init__(self, auto=True):
        self.status = "Sin conectar"
        self.generation = 0
        self.notices = []
        self.credentials = None
        if auto and (ROOT / "google-token.json").exists():
            self.connect()

    def disconnect(self):
        self.generation += 1
        self.credentials = None
        self.notices = []
        self.status = "Sin conectar"
        (ROOT / "google-token.json").unlink(missing_ok=True)

    def connect(self, client_file=None):
        generation = self.generation
        self.status = "Autorizando"
        def run():
            try:
                from google.oauth2.credentials import Credentials
                from google_auth_oauthlib.flow import InstalledAppFlow
                from google.auth.transport.requests import Request
                import urllib.request
                import urllib.parse
                token = ROOT / "google-token.json"
                if client_file:
                    flow = InstalledAppFlow.from_client_secrets_file(client_file, SCOPES)
                    creds = flow.run_local_server(port=0, open_browser=True)
                else:
                    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
                if generation != self.generation:
                    return
                while generation == self.generation:
                    if not creds.valid:
                        creds.refresh(Request())
                    ROOT.mkdir(parents=True, exist_ok=True)
                    token.write_text(creds.to_json(), encoding="utf8")
                    self.credentials = creds
                    now = datetime.now(timezone.utc)
                    params = urllib.parse.urlencode(dict(timeMin=now.isoformat(),
                        timeMax=(now+timedelta(minutes=15)).isoformat(), singleEvents="true",
                        orderBy="startTime", maxResults=50))
                    req = urllib.request.Request("https://www.googleapis.com/calendar/v3/calendars/primary/events?"+params,
                        headers={"Authorization": "Bearer " + creds.token})
                    with urllib.request.urlopen(req, timeout=15) as response:
                        events = json.load(response).get("items", [])
                    notices = []
                    for event in events:
                        start = event.get("start", {}).get("dateTime")
                        if not start or event.get("status") == "cancelled":
                            continue
                        kind = "Google Meet" if event.get("hangoutLink") else "Google Calendar"
                        notices.append((kind, event.get("summary", "Reunión"), start))
                    if generation == self.generation:
                        self.notices = notices
                        self.status = "Conectado"
                    for _ in range(60):
                        if generation != self.generation:
                            return
                        time.sleep(1)
            except Exception as exc:
                self.status = "Error · " + type(exc).__name__
        Thread(target=run, daemon=True).start()
