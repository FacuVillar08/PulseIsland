"""Optional Microsoft Graph integration. Tokens stay in memory."""
import json
import time
from datetime import datetime, timedelta, timezone
from threading import Thread
from urllib.request import Request, urlopen
from urllib.parse import urlencode


def graph(token, path, params):
    url = "https://graph.microsoft.com/v1.0/" + path + "?" + urlencode(params)
    req = Request(url, headers={"Authorization": "Bearer " + token})
    with urlopen(req, timeout=15) as response:
        return json.load(response)


class Teams:
    def __init__(self):
        self.status = "Sin conectar"
        self.notices = []
        self.token = None
        self.generation = 0

    def disconnect(self):
        self.generation += 1
        self.token = None
        self.notices = []
        self.status = "Sin conectar"

    def login(self, client_id, show_code):
        import msal
        app = msal.PublicClientApplication(client_id, authority="https://login.microsoftonline.com/organizations")
        flow = app.initiate_device_flow(scopes=["Calendars.Read", "Chat.Read"])
        if "user_code" not in flow:
            raise RuntimeError("No se pudo iniciar el acceso de Microsoft")
        show_code(flow["message"])
        generation = self.generation
        self.status = "Esperando autorización"
        def run():
            result = app.acquire_token_by_device_flow(flow)
            if generation != self.generation:
                return
            if "access_token" not in result:
                self.status = "Acceso rechazado o vencido"
                return
            token = result["access_token"]
            self.token = token
            expires = time.time() + result.get("expires_in", 3600)
            seen = set()
            first = True
            while generation == self.generation and time.time() < expires - 60:
                try:
                    now = datetime.now(timezone.utc)
                    events = graph(token, "me/calendarView", {
                        "startDateTime": now.isoformat(),
                        "endDateTime": (now + timedelta(minutes=15)).isoformat(),
                        "$select": "id,subject,start,isOnlineMeeting", "$top": "50"
                    }).get("value", [])
                    notices = []
                    for e in events:
                        if e.get("isOnlineMeeting"):
                            notices.append(("Reunión", e.get("subject") or "Teams", e["start"]["dateTime"]))
                    chats = graph(token, "me/chats", {"$top": "30", "$expand": "lastMessagePreview"}).get("value", [])
                    for chat in chats:
                        msg = chat.get("lastMessagePreview") or {}
                        key = msg.get("id")
                        if key and key not in seen and not first:
                            notices.append(("Mensaje", chat.get("topic") or "Chat de Teams", "Nuevo"))
                        if key:
                            seen.add(key)
                    if generation == self.generation:
                        self.notices = notices[:8]
                        self.status = "Conectado"
                    first = False
                except Exception as exc:
                    self.status = "Error de Graph · " + type(exc).__name__
                for _ in range(30):
                    if generation != self.generation:
                        return
                    time.sleep(1)
            if generation == self.generation:
                self.status = "Sesión vencida · reconectar"
                self.token = None
        Thread(target=run, daemon=True).start()
