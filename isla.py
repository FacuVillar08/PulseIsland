import json
import math
import sys
import time
from pathlib import Path
import sqlite3
import ctypes
import subprocess
import shutil
import re
import uuid
import os
import hashlib

from PySide6.QtCore import Qt, QRectF as R, QRect, QTimer, QLockFile, QPoint, QPointF, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtGui import QColor as C, QImage, QPixmap, QPainter, QCursor, QIcon, QPen, QFont, QFontMetricsF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QInputDialog, QMessageBox, QFileDialog, QScrollArea, QCheckBox, QToolTip, QGraphicsOpacityEffect, QStackedWidget, QTextBrowser, QComboBox
import art
from bridge import ROOT, connect, active
from music import Music
from teams import Teams
from google_calendar import GoogleCalendar
from fullscreen import fullscreen_rect, foreground_browser
from spotify_library import Library
from codex_local import CodexLocal
from claude_sessions import ClaudeCodeSessions
from usage import Usage
from prompt_popup import PromptPopup, UsagePopup, clean_prompt
from codex_control import Control
from unread import UnreadTurns
from chatgpt_web import WebBridge, pairing_token, TOKEN_FILE
from windows_lifecycle import startup_enabled, set_startup, register_session, session_event

DEFAULT = dict(scale=1., alerts="Media", sound=False, expand=False, icons=3,
               spotify=True, clock=True, advanced=False, width=1., height=1.,
               black="#090909", accent="#ffb324", monitor=0, hide_agents=False,
               hide_spotify=False, hide_meetings=False, hide_alerts=False,
               fullscreen=True, move_monitor=False, browser_fold=True, online_covers=True, local_codex=True, web_enabled=False,
               claude_web_enabled=False, monitor_name="", monitor_all=False)
CONFIG = ROOT / "style.json"


def display_title(title):
    return re.sub(r"\s*\(fav\)\s*$", "", title or "Spotify", flags=re.IGNORECASE)
HOOK_BRANDS = ("claude", "codex", "cursor")
BRANDS = (*HOOK_BRANDS, "chatgpt")
STATES = {"urgent": "Permiso", "waiting": "Te necesita", "done": "Terminó",
          "working": "En curso", "ready": "Disponible"}


class Switch(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(38, 22)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        art.rounded(p, R(0, 0, 38, 22), 11, "#32a663" if self.isChecked() else "#48484f")
        art.rounded(p, R(19 if self.isChecked() else 3, 3, 16, 16), 8, "#ffffff")
        p.end()


class ScreenMirror(QWidget):
    """A second view of the same island. Hovering transfers interaction to it."""
    def __init__(self, owner, name):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.owner, self.name = owner, name
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

    def position_on(self, screen):
        area = screen.geometry()
        self.sx = min(self.owner.sx, area.width()/730)
        self.sy = min(self.owner.sy, area.height()/360)
        width = round(730*self.sx)
        self.setGeometry(area.x()+(area.width()-width)//2, area.y(), width, round(360*self.sy))
        self.sync()
        self.show()

    def sync(self):
        from PySide6.QtGui import QRegion
        w, h, _ = self.owner.geometry_now
        left = -w/2 - (59 + 54*len(self.owner.groups) if self.owner.groups else 12)
        right = w/2+12
        rect = QRect(round(self.width()/2+left*self.sx), 0,
                     max(1, round((right-left)*self.sx)), max(1, round(h*self.sy)))
        if rect != getattr(self, "mask_rect", None):
            self.mask_rect = rect
            self.setMask(QRegion(rect))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        self.owner.paint_content(p, self.width(), self.sx, self.sy)
        p.end()

    def enterEvent(self, event):
        name = self.name
        QTimer.singleShot(0, lambda: self.owner.activate_screen(name))
        super().enterEvent(event)

def settings():
    try:
        raw = json.loads(CONFIG.read_text(encoding="utf8"))
        return {k: raw[k] if type(raw.get(k)) is type(v) else v for k, v in DEFAULT.items()}
    except (OSError, ValueError, TypeError):
        return DEFAULT.copy()


def duration(seconds):
    n = max(0, int(seconds))
    if n < 60:
        return f"{n} s"
    if n < 3600:
        minutes = n // 60
        return f"{minutes} minuto" if minutes == 1 else f"{minutes} minutos"
    if n < 86400:
        hours = n // 3600
        return f"{hours} h"
    return f"{n//86400} d"


def elapsed(seconds):
    if seconds < 60:
        return "ahora"
    return "hace " + duration(seconds)


def status_icon(p, state, x, y, now):
    p.save()
    p.translate(x, y)
    p.scale(1.25, 1.25)
    x = y = 0
    p.setPen(QPen(C("#eeeeef"), 1.35, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if state == "working":
        p.drawArc(R(x, y, 12, 12), int(now*150%360*16), 250*16)
    elif state == "done":
        p.setPen(QPen(C("#eeeeef"), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(x+2, y+6, x+5, y+9)
        p.drawLine(x+5, y+9, x+11, y+3)
    elif state == "stopped":
        p.setPen(Qt.NoPen)
        p.setBrush(C("#414146"))
        p.drawEllipse(R(x, y, 12, 12))
        p.setBrush(C("#eeeeef"))
        p.drawRoundedRect(R(x+4, y+4, 4, 4), 1, 1)
    elif state in ("waiting", "urgent"):
        p.drawEllipse(R(x+1, y+1, 10, 10))
        p.drawLine(x+6, y+3, x+6, y+6)
        p.drawPoint(x+6, y+9)
    else:
        p.drawEllipse(R(x+2, y+2, 8, 8))
    p.restore()


def demo_rows():
    now = time.time()
    return [dict(id=f"demo{i}a2{i}", label=name, source="cursor" if i < 3 else brand,
                 brand=brand, state=state, since=now-age)
            for i, (name, brand, state, age) in enumerate([
                ("Checkout", "claude", "urgent", 128), ("Portfolio", "claude", "working", 53),
                ("API de pagos", "claude", "working", 22), ("Isla", "claude", "ready", 17),
                ("Windows", "codex", "working", 39), ("Tests", "codex", "done", 12)])]


class Island(QWidget):
    def __init__(self, demo=False):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.demo = demo
        self.session_sleeping = False
        self.full_monitor = None
        self.mirrors = {}
        self.active_display_name = ""
        self.groups = []
        self.full_check = 0
        self.browser_window = None
        self.browser_expanded = False
        self.settings_open = False
        self.cfg = DEFAULT.copy() if demo else settings()
        self.db = None if demo else connect()
        self.web = WebBridge()
        web_providers = ["chatgpt"] if self.cfg["web_enabled"] else []
        if web_providers and not demo:
            try:
                self.web.start(web_providers)
            except OSError:
                pass
        QApplication.instance().aboutToQuit.connect(lambda: self.web.stop() if self.web.server else None)
        self.music = Music()
        self.music.lookup_enabled = self.cfg["online_covers"]
        self.library = Library()
        self.codex_local = CodexLocal()
        self.claude_code_sessions = ClaudeCodeSessions()
        self.codex_local.enabled = self.cfg["local_codex"]
        self.codex_states = {}
        self.unread = UnreadTurns(None if demo else ROOT / "unread.json")
        self.hidden_path = ROOT / "hidden-chats.json"
        try:
            hidden = json.loads(self.hidden_path.read_text(encoding="utf8")) if not demo else {}
            self.hidden_versions = (hidden if isinstance(hidden, dict) else
                                    {key: time.time() for key in hidden})
            self.hidden_chats = set(self.hidden_versions)
        except (OSError, ValueError, TypeError):
            self.hidden_chats = set()
            self.hidden_versions = {}
        self.hover_row_id = None
        self.hover_trash = False
        self.trash_entered = 0
        self.notice_times = {}
        self.dot_transitions = {}
        self.working_brands = set()
        self.finished_at = {}
        self.usage = Usage()
        self.usage_hover = None
        self.prompt_popup = PromptPopup()
        self.usage_popup = UsagePopup()
        self.setStyleSheet("QToolTip {background:#202024; color:#eeeeef; border:1px solid #414146; border-radius:10px; padding:9px; font:12px 'Segoe UI';}")
        if not demo:
            self.usage.start()
        self.completion = None
        self.completion_brand = "codex"
        self.completion_count = 0
        self.completion_previous = 0
        self.completion_started = 0
        if not demo:
            self.codex_local.start()
            self.claude_code_sessions.start()
        self.teams = Teams()
        self.google = GoogleCalendar(auto=not demo)
        self.team_seen = set()
        self.images = art.logos()
        self.images["chatgpt"] = QSvgRenderer(str(Path(__file__).parent / "assets" / "openai.svg"))
        self.images["claude_web"] = self.images["claude"]
        self.provider_images = dict(self.images)
        for key, filename in (("teams", "teams.svg"), ("google", "google-meet.svg")):
            self.provider_images[key] = QSvgRenderer(str(Path(__file__).parent / "assets" / filename))
        self.provider_hits = {}
        self.more_providers = []
        self.more_rect = R()
        self.provider_menu = None
        self.configured_providers = []
        self.provider_check = 0
        self.image = QImage()
        self.cover_palette = art.cover_colors(self.image)
        self.artkey = None
        self.track = None
        self.rows = demo_rows() if demo else []
        self.alert = None
        self.panel = self.content = ""
        self.offset = 0
        self.menu_open = self.pinned = False
        self.hover = ""
        self.hover_time = self.last_inside = self.last_poll = self.last_anim = 0
        self.start = time.monotonic()
        self.geometry_now = (124, 36, 0)
        self.target = self.origin = self.geometry_now
        self.chips = {}
        self.clicks = {}
        self.volume_visual = None
        self.volume_target = None
        self.volume_drag = False
        self.volume_sent = 0
        self.volume_preview_until = 0
        self.audio_level = 0.
        self.bar_strength = 0.
        self.bar_level = None
        self.alert_start = 0
        if demo:
            self.image = art.landscape()
            self.cover_palette = art.cover_colors(self.image)
            self.track = ("Midnight Drive", "Neon Coast", True, b"", .80)
        else:
            self.music.enabled = self.cfg["spotify"]
            self.music.start()
        self.tray = QSystemTrayIcon(QIcon(str(Path(__file__).parent/"assets"/"isla.svg")), self)
        self.control = Control(self)
        self.control.result.connect(self.stop_result)
        self.tray.setToolTip("Isla" + (" · Demo" if demo else ""))
        self.tray.activated.connect(lambda reason: self.menu())
        self.tray.show()
        self.arrange()
        QApplication.instance().screenRemoved.connect(self.arrange)
        QApplication.instance().screenAdded.connect(self.arrange)
        QApplication.instance().primaryScreenChanged.connect(self.arrange)
        self.poll()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.last_tick = time.monotonic()
        self.session_hwnd = int(self.winId())
        register_session(self.session_hwnd)
        QApplication.instance().aboutToQuit.connect(lambda: register_session(self.session_hwnd, False))

    def nativeEvent(self, event_type, message):
        try:
            state = session_event(message)
            if state == "sleep" and hasattr(self, "timer"):
                self.session_sleeping = True
                self.timer.stop()
                self.prompt_popup.hide()
                self.usage_popup.hide()
                for mirror in self.mirrors.values():
                    mirror.hide()
                self.hide()
            elif state == "resume" and hasattr(self, "timer"):
                QTimer.singleShot(0, self.recover_session)
        except (ValueError, OSError, AttributeError):
            pass
        return super().nativeEvent(event_type, message)

    def recover_session(self):
        self.session_sleeping = False
        now = time.monotonic()
        self.last_tick = self.start = self.last_inside = self.last_poll = now
        self.full_check = self.provider_check = 0
        self._buttons = False
        self.hover = ""
        self.arrange()
        self.show()
        self.raise_()
        self.update()
        self.timer.start(16)

    def arrange(self, *_):
        screens = QApplication.screens()
        if not screens:
            return
        index = self.cfg["monitor"]
        preferred = next((s for s in screens if s.name() == self.cfg["monitor_name"]),
                         screens[index] if 0 <= index < len(screens) else QApplication.primaryScreen())
        available = [s for s in screens if s.name() != self.full_monitor] or screens
        self.display = (next((s for s in available if s.name() == self.active_display_name), available[0])
                        if self.cfg["monitor_all"] else
                        (available[0] if self.full_monitor else preferred))
        self.active_display_name = self.display.name()
        area = self.display.geometry()
        c = self.cfg
        def factor(key):
            return max(.8, min(1.6, c[key])) if c["advanced"] else 1
        def tint(key):
            return c[key] if c["advanced"] and C.isValidColorName(c[key]) else DEFAULT[key]
        self.black, self.accent = tint("black"), tint("accent")
        scale = max(.8, min(1.5, c["scale"]))
        self.sx = min(scale*factor("width"), area.width()/730)
        self.sy = min(scale*factor("height"), area.height()/360)
        w = round(730*self.sx)
        self.setGeometry(area.x()+(area.width()-w)//2, area.y(), w, round(360*self.sy))
        targets = {s.name(): s for s in available if s.name() != self.display.name()} if c["monitor_all"] else {}
        for name in list(self.mirrors):
            if name not in targets:
                mirror = self.mirrors.pop(name)
                mirror.hide()
                mirror.deleteLater()
        for name, screen in targets.items():
            if name not in self.mirrors:
                self.mirrors[name] = ScreenMirror(self, name)
            self.mirrors[name].position_on(screen)
            if self.session_sleeping:
                self.mirrors[name].hide()
        self.update()

    def activate_screen(self, name):
        if self.cfg["monitor_all"] and not self.session_sleeping and name in self.mirrors:
            self.active_display_name = name
            self.arrange()

    def poll(self):
        if time.monotonic() - self.provider_check > 5 or not self.provider_check:
            from hooks import config_path
            configured = []
            for brand in HOOK_BRANDS:
                try:
                    if "--isla-hook-v1" in config_path(brand).read_text(encoding="utf-8-sig"):
                        configured.append(brand)
                except (OSError, UnicodeError):
                    pass
            if self.teams.token:
                configured.append("teams")
            if self.google.credentials:
                configured.append("google")
            if self.web.server:
                configured.extend(self.web.tokens)
            self.configured_providers = configured
            self.provider_check = time.monotonic()
        for notice in ([] if self.cfg["hide_meetings"] else self.teams.notices + self.google.notices):
            key = tuple(notice)
            if key not in self.team_seen:
                self.team_seen.add(key)
                self.tray.showMessage("Teams · " + notice[0], notice[1] + " · " + notice[2])
        if not self.demo:
            try:
                self.rows = active(self.db, time.time())
            except sqlite3.OperationalError:
                return
            if self.cfg["local_codex"]:
                hooked = {r["id"]: r for r in self.rows if r["source"] == "codex"}
                for row in self.codex_local.rows:
                    if row["id"] in hooked:
                        hooked[row["id"]]["thread_id"] = row["thread_id"]
                        if row.get("prompt"):
                            hooked[row["id"]]["prompt"] = row["prompt"]
                        if row["state"] == "stopped" and row["updated"] >= hooked[row["id"]]["updated"]:
                            hooked[row["id"]].update(state="stopped", since=row["since"])
                    if row["id"] not in hooked:
                        self.rows.append(row)
            old = self.track
            incoming = self.music.track if self.music.enabled else None
            self.track = incoming
            if incoming:
                title, artist, playing, _, volume = incoming
                key = (title, artist)
                verified = self.music.cover_for(key)
                self.track = (title, artist, playing, verified, volume)
                if old and old[:2] != key and not verified:
                    pending = getattr(self, "pending_track", None)
                    if not pending or pending[0] != key:
                        self.pending_track = (key, time.monotonic())
                    if time.monotonic()-self.pending_track[1] < 2.5:
                        self.track = old
                    else:
                        self.pending_track = None
                else:
                    self.pending_track = None
            else:
                self.pending_track = None
            if old and self.track and old[:2] != self.track[:2]:
                self.track_transition = (time.monotonic(), old[0], old[1], self.image.copy(),
                                         getattr(self, "track_direction", 1), self.library.favorite)
            self.library.track = (self.track[0], self.track[1]) if self.track else None
            preview = getattr(self, "_play_preview", None)
            if preview and self.track:
                deadline, playing = preview
                if self.track[2] == playing or time.monotonic() > deadline:
                    self._play_preview = None
                else:
                    title, artist, _, image, volume = self.track
                    self.track = (title, artist, playing, image, volume)
            key = self.track[3] if self.track else None
            if key != self.artkey:
                previous_image = self.image.copy()
                self.artkey = key
                self.image = QImage.fromData(key) if key else QImage()
                self.cover_fade = (time.monotonic(), previous_image) if key and previous_image.isNull() else None
                self.cover_palette = art.cover_colors(self.image)
        if not self.demo:
            existing = {r["id"]: r for r in self.rows}
            for item in self.claude_code_sessions.rows:
                if item["id"] in existing:
                    existing[item["id"]].update(desktop_id=item["desktop_id"])
                else:
                    self.rows.append(dict(item))
        self.rows = [row for row in self.rows if row["source"] not in ("claude_desktop", "claude_web")]
        reactivated = {row["id"] for row in self.rows
                       if row["id"] in self.hidden_chats and row["source"] != "claude_desktop"
                       and isinstance(self.hidden_versions.get(row["id"]), str)
                       and self.chat_revision(row) != self.hidden_versions[row["id"]]}
        if reactivated:
            self.save_hidden_chats(self.hidden_chats - reactivated)
        self.rows = [row for row in self.rows if row["id"] not in self.hidden_chats]
        for key in [k for k, brand in self.unread.pending.items() if brand == "claude_web"]:
            self.unread.read([key])
        for row in self.unread.observe(self.rows):
            brand = row["brand"]
            self.notice_times[brand] = time.monotonic()
            if not self.cfg["hide_alerts"]:
                self.record_completion(brand)
        viewed = []
        while not self.web.viewed.empty():
            viewed.append(self.web.viewed.get_nowait())
        self.unread.read(viewed)
        if self.cfg["hide_agents"]:
            self.rows = []
        if self.cfg["hide_spotify"]:
            self.track = None
        self.groups = [] if self.cfg["hide_agents"] else [b for b in BRANDS if
            any(r["brand"] == b for r in self.rows) or self.unread.count(b)]
        self.groups = self.groups[:max(0, min(5, self.cfg["icons"]))]
        for brand in self.groups:
            working = any(r["brand"] == brand and r["state"] == "working" for r in self.rows)
            if brand in self.working_brands and not working:
                self.finished_at[brand] = time.monotonic()
            if working:
                self.working_brands.add(brand)
            else:
                self.working_brands.discard(brand)
            completed = self.unread.count(brand) and not self.cfg["hide_alerts"]
            if completed:
                color = C({"codex": "#718dff", "claude": "#df8664", "claude_web": "#df8664",
                           "chatgpt": "#63b99a"}.get(brand, "#aeb5bd"))
                color.setAlpha(190)
            elif working:
                color = C("#777780")
                color.setAlpha(165)
            else:
                color = C("#a8a8b2")
                color.setAlpha(150)
            previous = self.dot_transitions.get(brand)
            if not previous or previous[1] != color:
                start = self.dot_color(brand) if previous else color
                self.dot_transitions[brand] = (start, color, time.monotonic())
        new = None if self.cfg["hide_alerts"] else next((r for r in self.rows if r["state"] in ("waiting", "urgent")), None)
        if new and (not self.alert or any(new[k] != self.alert[k] for k in ("id", "state", "since"))):
            self.alert_start = time.monotonic()
            if self.cfg["sound"]:
                QApplication.beep()
                QTimer.singleShot(165, QApplication.beep)
            if self.cfg["expand"] and not self.pinned and not self.panel:
                self.open_panel("all")
                self.last_inside = time.monotonic()+3
        self.alert = new
        if self.panel == "music" and not self.track:
            self.open_panel("")
        signature = (tuple(tuple(sorted(r.items())) for r in self.rows), self.track,
                     tuple(self.groups), repr(self.usage.data), time.strftime("%H:%M"))
        if signature != getattr(self, "_paint_signature", None):
            self._paint_signature = signature
            self.update()

    def filtered(self):
        if self.content in ("teams", "google"):
            return []
        return [r for r in self.rows if self.content == "all" or r["brand"] == self.content]

    @staticmethod
    def chat_revision(row):
        value = [row.get("prompt") or "", row.get("state"), row.get("turn_marker")]
        return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()

    def save_hidden_chats(self, chats, versions=None):
        versions = self.hidden_versions if versions is None else versions
        versions = {key: versions.get(key, time.time()) for key in chats}
        try:
            if not self.demo:
                self.hidden_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.hidden_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(versions), encoding="utf8")
                tmp.replace(self.hidden_path)
        except OSError:
            self.tray.showMessage("Isla", "No se pudo guardar la lista de chats ocultos.")
            return False
        self.hidden_chats = chats
        self.hidden_versions = versions
        return True

    def hide_chat(self, row):
        if row and self.save_hidden_chats(self.hidden_chats | {row["id"]},
                {**self.hidden_versions, row["id"]: self.chat_revision(row)}):
            self.unread.read([row["id"]])
            self.prompt_popup.hide()
            self.rows = [r for r in self.rows if r["id"] != row["id"]]
            self.hover_row_id = None
            self.hover_trash = False
            self.poll()
            self.update()

    @staticmethod
    def session_menu_rect():
        return R(142, 3, 25, 34)

    def refresh_sessions(self):
        # Explicit refresh also restores locally hidden rows. Sources decide
        # which recent sessions are still available.
        if not self.save_hidden_chats(set()):
            return
        self.codex_local.refresh()
        self.claude_code_sessions.refresh()
        self.provider_check = 0
        self.offset = 0
        self.refresh_started = time.monotonic()
        self.poll()
        self.update()
        QTimer.singleShot(800, self.poll)
        QTimer.singleShot(1100, self.update)

    @staticmethod
    def trash_rect(y):
        return R(112, y+8, 26, 26)

    def draw_trash(self, p, rect):
        if self.hover_trash:
            art.rounded(p, rect, 7, "#3a3a40")
        p.save()
        p.translate(rect.center().x(), rect.center().y())
        p.setPen(QPen(C("#b3b3bc" if self.hover_trash else "#85858e"), 1.3,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(-5, -4), QPointF(5, -4))
        p.drawLine(QPointF(-2, -6), QPointF(2, -6))
        p.drawLine(QPointF(-4, -3), QPointF(-3, 5))
        p.drawLine(QPointF(-3, 5), QPointF(3, 5))
        p.drawLine(QPointF(3, 5), QPointF(4, -3))
        p.drawLine(QPointF(-1, -1), QPointF(-1, 3))
        p.drawLine(QPointF(1, -1), QPointF(1, 3))
        p.restore()

    def record_completion(self, brand):
        now = time.monotonic()
        merge = self.completion and self.completion_brand == brand and now-self.completion < 4
        self.completion_previous = self.completion_count if merge else 0
        self.completion_count = self.completion_count + 1 if merge else 1
        if not merge:
            self.completion_started = now
        self.completion_brand = brand
        self.completion = now
        if not merge:
            self.tray.showMessage(f"{brand.replace('_web', '').title()} · Terminó", "Turno completado.")
            if self.cfg["sound"]:
                QApplication.beep()
        self.update()

    def dot_color(self, brand):
        transition = self.dot_transitions.get(brand)
        if not transition:
            return C(176, 176, 184, 125)
        start, end, stamp = transition
        t = 1 - (1-min(1., max(0., (time.monotonic()-stamp)/.28)))**3
        return C(*(round(a + (b-a)*t) for a, b in zip(start.getRgb(), end.getRgb())))

    def open_panel(self, name):
        if name != self.panel:
            # Keep the shared header steady when switching session filters.
            if not self.panel or not name or "music" in (self.panel, name):
                self.panel_changed = time.monotonic()
            self.offset = 0
            self.panel = name
            if name:
                self.content = name
            else:
                self.pinned = False
            self.update()

    def compact_width(self):
        return 212 if self.alert or self.completion or self.track or (not self.cfg["hide_spotify"] and self.cfg["spotify"] and self.music.running) else 124

    def goal(self):
        if self.browser_folded:
            return (38, 22, 0)
        if self.panel == "music":
            return (340, 120, 1)
        if self.panel:
            count = (len(self.teams.notices) if self.content == "teams" else
                     len(self.google.notices) if self.content == "google" else len(self.filtered()))
            return (366, 56 + 46*max(1, min(6, count)), 1)
        return (self.compact_width(), 36, 0)

    @property
    def browser_folded(self):
        return self.cfg["browser_fold"] and self.browser_window is not None and not self.browser_expanded

    def hit(self, pos, click=False):
        x, y = (pos.x()-self.width()/2)/self.sx, pos.y()/self.sy
        for brand, rect in self.chips.items():
            if rect.contains(x, y):
                return brand if click else ""
        w, h, _ = self.geometry_now
        if abs(x) <= w/2+6 and 0 <= y <= h+5:
            if self.panel:
                return self.panel
            if self.track and R(65, 1, 38, 35).contains(x, y):
                return "music"
            return "all"
        return ""

    @staticmethod
    def usage_rect(rect):
        return R(rect.x()+28, rect.y()+5, 20, 20)

    def tick(self):
        now = time.monotonic()
        if now-self.last_tick > 5:
            self.recover_session()
        self.last_tick = now
        if self.completion and now-self.completion > 4:
            self.completion = None
            self.update()
        goal = 1. if self.track and self.track[2] else 0.
        self.bar_strength += (goal-self.bar_strength)*.19
        if abs(goal-self.bar_strength) < .005:
            self.bar_strength = goal
        if self.music.peak is not None and goal:
            self.bar_level = self.audio_level
        peak = self.music.peak
        if peak is not None and self.track and self.track[2]:
            target_level = min(1., math.sqrt(max(0., peak))*1.45)
            self.audio_level += (target_level-self.audio_level) * (.55 if target_level > self.audio_level else .22)
        else:
            self.audio_level = 0.
        if self.track and self.track[4] is not None:
            if self.volume_visual is None:
                self.volume_visual = self.track[4]
            if not self.volume_drag and now > self.volume_preview_until:
                self.volume_target = self.track[4]
            if self.volume_target is not None:
                delta = self.volume_target - self.volume_visual
                if abs(delta) > .001:
                    self.volume_visual += delta * .28
                    self.update()
                    self.timer.setInterval(16)
                else:
                    self.volume_visual = self.volume_target
        elif not self.volume_drag:
            self.volume_visual = self.volume_target = None
        if not self.settings_open and now-self.full_check > .75:
            self.full_check = now
            browser = foreground_browser() if self.cfg["browser_fold"] else None
            window = browser[0] if browser and browser[1].casefold() == self.display.name().casefold() else None
            if window != self.browser_window:
                self.browser_window = window
                self.browser_expanded = False
                self.update()
            device = fullscreen_rect() if self.cfg["fullscreen"] else None
            screens = QApplication.screens()
            index = self.cfg["monitor"]
            preferred = next((s for s in screens if s.name() == self.cfg["monitor_name"]),
                             screens[index] if 0 <= index < len(screens) else QApplication.primaryScreen())
            blocked = bool(device and device.casefold() == preferred.name().casefold())
            alternate = (device if self.cfg["monitor_all"] else
                         device if blocked and self.cfg["move_monitor"] and len(screens)>1 else None)
            if alternate != self.full_monitor:
                self.full_monitor = alternate
                self.arrange()
            if (blocked and not alternate) or (self.cfg["monitor_all"] and device and len(screens) == 1):
                self.hide()
            elif not self.isVisible():
                self.show()
        if not self.isVisible():
            return
        buttons = bool(ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000 or
                       ctypes.windll.user32.GetAsyncKeyState(2) & 0x8000)
        if buttons and not getattr(self, "_buttons", False) and self.panel and not self.menu_open and not self.settings_open:
            pos = self.mapFromGlobal(QCursor.pos())
            x, y = (pos.x()-self.width()/2)/self.sx, pos.y()/self.sy
            w, h, _ = self.geometry_now
            if (abs(x) > w/2+12 or y < 0 or y > h) and not any(
                    popup.isVisible() and popup.geometry().contains(QCursor.pos())
                    for popup in (self.prompt_popup, self.usage_popup)):
                if self.browser_window is not None and self.cfg["browser_fold"]:
                    self.browser_expanded = False
                self.open_panel("")
                self.hover = ""
        self._buttons = buttons
        if now-self.last_poll > .5:
            self.last_poll = now
            self.poll()
        if self.usage_popup.isVisible() and not self.usage_popup.holds_cursor():
            self.usage_popup.hide()
            self.usage_hover = None
        on_popup = any(popup.isVisible() and popup.geometry().contains(QCursor.pos())
                       for popup in (self.prompt_popup, self.usage_popup))
        if not self.panel and not on_popup:
            cursor = self.mapFromGlobal(QCursor.pos())
            x, y = (cursor.x()-self.width()/2)/self.sx, cursor.y()/self.sy
            if any(rect.contains(x, y) for rect in self.chips.values()):
                self.hover_details(QPointF(cursor), x, y)
        if not self.settings_open and not self.browser_folded and not on_popup and not self.menu_open and not self.pinned and not self.volume_drag and now-self.start > .33:
            dest = self.hit(self.mapFromGlobal(QCursor.pos()))
            if dest:
                self.last_inside = now
                if self.hover != dest:
                    self.hover_time = now
                    self.hover = dest
                elif now-self.hover_time > .18:
                    self.open_panel(dest)
            else:
                self.hover = ""
                if now-self.last_inside > .32:
                    self.open_panel("")
        target = self.goal()
        if target != self.target:
            self.start, self.origin, self.target = now, self.geometry_now, target
        t = min(1., (now-self.start)/.34)
        if self.geometry_now != target:
            f = 1-(1-t)**4
            self.geometry_now = tuple(a+(b-a)*f for a, b in zip(self.origin, target)) if t < 1 else target
            self.update()
        if (self.panel and self.content != "music" and not self.browser_folded and not self.settings_open
                and now-getattr(self, "panel_changed", now) > .7):
            visible = self.filtered()[self.offset:self.offset+6]
            if self.unread.read(r["id"] for r in visible):
                self.update()
        pulse = self.alert and (self.cfg["alerts"] == "Alta" or
                               (self.cfg["alerts"] == "Media" and now-self.alert_start < 5))
        notice_anim = any(now-stamp < .7 for stamp in self.notice_times.values()) or any(
            now-entry[2] < .28 for entry in self.dot_transitions.values())
        if notice_anim:
            self.update()
        if self.hover_row_id and now-self.trash_entered < .18:
            self.update()
        compact_working = any(now-stamp < .3 for stamp in self.finished_at.values())
        if compact_working:
            self.update()
        moving = t < 1 or pulse or self.completion or notice_anim or compact_working or (self.track and self.track[2] and
                 (self.panel == "music" or not self.alert)) or (self.panel and
                 any(r["state"] == "working" for r in self.rows))
        interval = 16 if t < 1 or 0 < self.bar_strength < 1 else (33 if moving else 150)
        if 0 < self.bar_strength < 1:
            self.update()
        if self.volume_visual is not None and self.volume_target is not None and abs(self.volume_target-self.volume_visual) > .001:
            interval = 16
        if self.panel and now-getattr(self, "panel_changed", 0) < .2:
            interval = 16
            self.update()
        transition = getattr(self, "track_transition", None)
        if transition and now-transition[0] < .24:
            interval = 16
            self.update()
        cover_fade = getattr(self, "cover_fade", None)
        if cover_fade and now-cover_fade[0] < .3:
            interval = 16
            self.update()
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        if moving:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        self.paint_content(p, self.width(), self.sx, self.sy)
        p.end()
        for mirror in self.mirrors.values():
            mirror.sync()

    def paint_content(self, p, width, sx, sy):
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.translate(width/2, 0)
        p.scale(sx, sy)
        w, h, progress = self.geometry_now
        now = time.monotonic()
        if self.browser_folded:
            p.fillPath(art.notch(w, h), C(self.black))
            x, y = 0, 10
            p.setPen(QPen(C("#b9b9c1"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            direction = 1
            p.drawLine(QPointF(x-4, y-2*direction), QPointF(x, y+2*direction))
            p.drawLine(QPointF(x, y+2*direction), QPointF(x+4, y-2*direction))
            return
        self.clicks, self.chips = {}, {}
        for i, brand in enumerate(self.groups):
            rows = [r for r in self.rows if r["brand"] == brand]
            rect = R(-w/2-59-i*54, 3, 49, 30)
            self.chips[brand] = rect
            art.rounded(p, rect, 12, self.black)
            if any(r["state"] in ("waiting", "urgent") for r in rows):
                art.glow(p, rect.right()-15, 18, 15, self.accent, 65)
            data = self.usage.data.get(brand, {})
            rate = (data.get("rate") or {}).get("primary") or {}
            if isinstance(rate.get("used_percent"), (int, float)) and (rate.get("resets_at") or 0) > time.time():
                fraction = rate["used_percent"]/100
            else:
                fraction = data.get("today", 0)/max(1, data.get("week", 0))
            tint = {"codex": "#718dff", "claude": "#df8664", "cursor": "#aeb5bd"}.get(brand, "#aeb5bd")
            p.save()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C("#34343a"), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawEllipse(R(rect.x()+31, 11, 14, 14))
            if fraction > 0:
                p.setPen(QPen(C(tint), 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(R(rect.x()+31, 11, 14, 14), 90*16, -int(min(1., fraction)*360*16))
            p.save()
            working = any(r["state"] == "working" for r in rows) and not self.unread.count(brand)
            if not working:
                fade = min(1., max(0., (now-self.finished_at.get(brand, -100))/.3))
                p.setOpacity(p.opacity()*fade)
                p.setPen(Qt.NoPen)
                p.setBrush(self.dot_color(brand))
                p.drawEllipse(R(rect.x()+35.5, 15.5, 5, 5))
            p.restore()
            p.restore()
            self.images[brand].render(p, R(rect.x()+6, 9, 18, 18))
        shape = art.notch(w, h)
        p.fillPath(shape, C(self.black))
        p.setClipPath(shape)
        if progress < 1:
            p.setOpacity(max(0, 1-progress*2))
            self.compact(p, now)
        if progress > .35:
            fade = min(1., max(0., (now-getattr(self, "panel_changed", 0))/.18))
            p.setOpacity((progress-.35)/.65 * (1-(1-fade)**3))
            if self.content == "music" and self.track:
                self.player(p, now)
            elif self.content != "music":
                self.sessions(p, now)
        if self.browser_window is not None and self.cfg["browser_fold"] and self.browser_expanded and self.panel == "all":
            p.save()
            p.setOpacity(1)
            p.setPen(QPen(C("#b9b9c1"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(-178, 21), QPointF(-174, 17))
            p.drawLine(QPointF(-174, 17), QPointF(-170, 21))
            p.restore()

    def compact(self, p, now):
        if self.alert:
            level = {"Baja": 0, "Media": 1, "Alta": 2}.get(self.cfg["alerts"], 1)
            phase = (now-self.alert_start)*level
            if level == 1 and phase > 5:
                phase = 0
            urgent = self.alert["state"] == "urgent"
            color = self.accent if not urgent else "#ff9952"
            art.glow(p, -25, 20, 82, color, 28 + 14*math.sin(phase*4))
            art.mascot(p, -79, 19, phase, color)
            art.label(p, R(-61, 0, 81, 35), "needs you", 13, color)
            art.label(p, R(20, 0, 49, 36), elapsed(time.time()-self.alert["since"]), 11, "#dfcfb9")
        elif self.completion:
            age = now-self.completion
            opacity = min(1., max(0., (now-self.completion_started)/.22), max(0., (4-age)/.45))
            p.save()
            p.setOpacity(p.opacity()*opacity)
            brand = self.completion_brand
            color = {"codex": "#718dff", "claude": "#df8664", "claude_web": "#df8664",
                     "chatgpt": "#63b99a"}.get(brand, "#aeb5bd")
            name = {"claude_web": "Claude", "chatgpt": "ChatGPT", "codex": "Codex",
                    "claude": "Claude Code", "cursor": "Cursor"}.get(brand, brand.title())
            art.glow(p, -65, 19, 40 + 8*max(0., 1-age/.4), color, 55)
            self.images[brand].render(p, R(-88, 9, 18, 18))
            if self.completion_count > 1:
                message = f"{name} terminó"
                font = QFont("Segoe UI Variable Text")
                font.setPixelSize(12)
                font.setWeight(QFont.DemiBold)
                width = math.ceil(QFontMetricsF(font).horizontalAdvance(message)) + 1
                art.label(p, R(-63, 0, width, 36), message, 12, "#eef0ff", Qt.AlignLeft)
                number = str(self.completion_count)
                number_width = max(16, math.ceil(QFontMetricsF(font).horizontalAdvance(number)) + 8)
                x = -63 + width + 4
                t = min(1., max(0., age/.42))
                eased = 1-(1-t)**3
                p.save()
                badge = R(x, 9, number_width, 19)
                art.rounded(p, badge, 8, "#303b60" if brand == "codex" else "#34343b")
                p.setClipRect(R(x, 10, number_width, 17), Qt.IntersectClip)
                if t < 1 and self.completion_previous:
                    art.label(p, R(x, 10-17*eased, number_width, 17), str(self.completion_previous), 12, "white")
                art.label(p, R(x, 10+17*(1-eased), number_width, 17), number, 12, "white")
                p.restore()
            else:
                art.label(p, R(-63, 0, 125, 36), f"{name} terminó", 13, "#eef0ff", Qt.AlignLeft)
            p.restore()
        elif self.track:
            art.dots(p, -83, 18, now, self.track[2], self.bar_level, self.bar_strength)
        if not self.alert and not self.completion:
            if self.cfg["clock"]:
                art.label(p, R(-44, 0, 88, 35), time.strftime("%H:%M"), 14)
            else:
                art.dots(p, -10, 18, now, bool(self.rows))
        if self.track:
            art.glow(p, 82, 21, 34, self.cover_palette[0], 105)
            art.glow(p, 72, 18, 22, self.cover_palette[1], 60)
            art.cover(p, R(70, 6, 24, 24), self.image)
        elif not self.cfg["hide_spotify"] and self.cfg["spotify"] and self.music.running:
            art.glow(p, 82, 19, 29, "#1ed760", 65)
            art.spotify(p, R(70, 6, 24, 24))

    def player(self, p, now):
        title, artist, playing, _, volume = self.track
        warm, edge, third = self.cover_palette
        if self.image.isNull() and not self.demo:
            warm, edge, third = C("#303038"), C("#202028"), C("#18181c")
        if self.demo:
            warm, edge = C("#f5b109"), C("#ec7397")
        art.glow(p, 5, 59, 155, warm, 150)
        art.glow(p, 100, 59, 108, edge, 105)
        art.glow(p, -103, 53, 110, third, 110)
        def metadata(t, a, image, favorite):
            rect = R(-158, 12, 96, 96)
            def paint_cover(img):
                art.cover(p, rect, img)
            fade = getattr(self, "cover_fade", None)
            if fade and image is self.image and now-fade[0] < .3:
                paint_cover(fade[1])
                p.save()
                p.setOpacity(p.opacity() * max(0., (now-fade[0])/.3))
                paint_cover(image)
                p.restore()
            else:
                paint_cover(image)
            art.label(p, R(-41, 6, 180, 24), display_title(t), 15, "white", Qt.AlignLeft)
            art.label(p, R(-41, 28, 170, 20), a or "", 12, "#e2ddd4", Qt.AlignLeft, False)
        transition = getattr(self, "track_transition", None)
        progress = min(1., (now-transition[0])/.24) if transition else 1.
        if progress < 1:
            eased = 1-(1-progress)**3
            p.save()
            p.setClipRect(R(-160, 9, 270, 102), Qt.IntersectClip)
            p.save()
            p.setOpacity(p.opacity()*(1-eased))
            p.translate(-transition[4]*16*eased, 0)
            metadata(transition[1], transition[2], transition[3], transition[5])
            p.restore()
            p.setOpacity(p.opacity()*eased)
            p.translate(transition[4]*16*(1-eased), 0)
            metadata(title, artist, self.image, self.library.favorite)
            p.restore()
        else:
            metadata(title, artist, self.image, self.library.favorite)
        p.save()
        p.translate(0, 3)
        p.setPen(C("#aeb5bd"))
        from PySide6.QtGui import QPen, QPainterPath
        p.setPen(QPen(C("#aeb5bd"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        home = QPainterPath()
        home.moveTo(147, 15)
        home.lineTo(153, 10)
        home.lineTo(159, 15)
        home.lineTo(159, 21)
        home.lineTo(155, 21)
        home.lineTo(155, 17)
        home.lineTo(151, 17)
        home.lineTo(151, 21)
        home.lineTo(147, 21)
        home.closeSubpath()
        p.drawPath(home)
        p.restore()
        for x, key in zip((-6, 57, 120), ("prev", "play", "next")):
            art.transport(p, x, 70, "pause" if playing and key == "play" else key)
            self.clicks[key] = R(x-26, 48, 52, 43)
        if volume is not None:
            volume = self.volume_visual if self.volume_visual is not None else volume
            art.speaker(p, -41, False)
            art.speaker(p, 143, True)
            art.rounded(p, R(-22, 100.5, 156, 5), 2.5, "#55ffffff")
            art.rounded(p, R(-22, 100.5, 156*volume, 5), 2.5, "white")
            if self.volume_drag:
                art.rounded(p, R(-22+156*volume-5, 96, 10, 14), 5, "white")
            self.clicks["volume"] = R(-23, 93, 158, 20)
        if volume is None:
            art.label(p, R(-41, 91, 197, 20), self.music.provider, 11, "#cccccc")

    def sessions(self, p, now):
        rows = self.filtered()
        self.offset = min(self.offset, max(0, len(rows)-6))
        name = "Sesiones" if self.content == "all" else self.content.title()
        self.provider_hits = {}
        self.more_rect = R()
        self.more_providers = []
        if self.content != "music":
            counts = {b: sum(r["brand"] == b for r in self.rows) for b in BRANDS}
            counts.update(teams=len(self.teams.notices), google=len(self.google.notices))
            providers = [b for b in ("cursor", "claude", "codex", "chatgpt", "teams", "google")
                         if b in self.configured_providers or counts.get(b, 0)]
            visible, self.more_providers = providers[:3], providers[3:]
            for i, brand in enumerate(visible):
                rect = R(-161+i*53, 6, 51, 30)
                self.provider_hits[brand] = rect
                p.save()
                if self.content == brand:
                    art.rounded(p, rect, 9, "#303036")
                if not counts[brand]:
                    p.setOpacity(p.opacity()*.43)
                count_text = "+99999" if counts[brand] > 99999 else str(counts[brand])
                font = QFont("Segoe UI Variable Text")
                font.setPixelSize(10)
                font.setWeight(QFont.DemiBold)
                text_width = math.ceil(QFontMetricsF(font).horizontalAdvance(count_text)) + 1
                start = rect.center().x() - (14 + 3 + text_width)/2
                self.provider_images[brand].render(p, R(start, 14, 14, 14))
                art.label(p, R(start+17, 6, text_width, 30), count_text, 10, "#dedee3")
                p.restore()
            if self.more_providers:
                self.more_rect = R(-161+len(visible)*53, 6, 34, 30)
                p.save()
                center = self.more_rect.center()
                p.setPen(QPen(C("#dedee3"), 1.5, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(center.x()-4, center.y()), QPointF(center.x()+4, center.y()))
                p.drawLine(QPointF(center.x(), center.y()-4), QPointF(center.x(), center.y()+4))
                p.restore()
        if self.track and self.content != "music":
            self.music_link = R(114, 2, 27, 38)
            if self.bar_strength > 0:
                p.save()
                level = self.audio_level if self.music.peak is not None else .45+.15*math.sin(time.monotonic()*2)
                strength = self.bar_strength * (.70 + .30*level)
                def visible_tint(color):
                    h, s, v, _ = color.getHsvF()
                    tint = C()
                    tint.setHsvF(max(0., h), s, max(.48, v))
                    return tint
                art.glow(p, 130, 21, 27, visible_tint(self.cover_palette[0]), 65*strength)
                art.glow(p, 130, 21, 19+3*level, visible_tint(self.cover_palette[1]), 32*strength)
                p.restore()
            art.cover(p, R(119, 10, 22, 22), self.image)
        else:
            hint = f"{self.offset+1}–{self.offset+6} / {len(rows)}" if len(rows)>6 else time.strftime("%H:%M")
            art.label(p, R(63, 2, 73, 40), hint, 11, "#a3a3ac", Qt.AlignRight)
        self.draw_session_menu(p)
        if not rows:
            notices = self.teams.notices if self.content == "teams" else self.google.notices if self.content == "google" else []
            if notices:
                for i, notice in enumerate(notices[:6]):
                    art.label(p, R(-150, 43+i*46, 300, 42), " · ".join(map(str, notice)), 12, "#d4d4da", Qt.AlignLeft)
            else:
                art.label(p, R(-170, 42, 340, 34), "Sin sesiones recientes", 13, "#aaaab2")
        for i, row in enumerate(rows[self.offset:self.offset+6]):
            y = 43 + i*46
            state = row["state"]
            hot = state in ("waiting", "urgent")
            art.rounded(p, R(-171, y, 342, 42), 12, "#251c13" if hot else "#171719")
            self.images[row["brand"]].render(p, R(-158, y+11, 20, 20))
            prompt = row.get("prompt") or self.usage.prompts.get(row["id"])
            title = (" ".join(clean_prompt(prompt).split()) if prompt else
                     re.sub(r"(?<=\w)-(?=\w)", " ", clean_prompt(row["label"])))
            art.label(p, R(-126, y+3, 166, 19), title, 12, "white", Qt.AlignLeft)
            host = {"claude": "Claude Code", "claude_desktop_code": "Claude Desktop",
                    "claude_web": "Claude", "chatgpt": "ChatGPT"}.get(
                row["source"], "Claude Desktop" if row["source"] == "claude_desktop" else row["source"].title())
            age = max(0, int(time.time()-row["since"]))
            timing = duration(age) if state == "working" else elapsed(age)
            art.label(p, R(-126, y+21, 178, 15), f"{host}  ·  {timing}", 10, "#aeacb1", Qt.AlignLeft, False)
            status_icon(p, state, 143, y+13, now+i*.3)
            if row["id"] == self.hover_row_id:
                p.save()
                t = min(1., max(0., (now-self.trash_entered)/.18))
                p.setOpacity(p.opacity() * (1-(1-t)**3))
                self.draw_trash(p, self.trash_rect(y))
                p.restore()

    def session_at(self, x, y):
        if not self.panel or self.content == "music" or not R(-171, 43, 342, 276).contains(x, y):
            return None
        index = int((y-43)//46)
        if (y-43)%46 >= 42:
            return None
        rows = self.filtered()
        index += self.offset
        return rows[index] if index < len(rows) else None

    @staticmethod
    def thread_url(row):
        if not row or row.get("source") not in ("codex", "chatgpt", "claude_web"):
            return None
        try:
            thread = str(uuid.UUID(str(row.get("thread_id"))))
        except (ValueError, TypeError, AttributeError):
            return None
        base = {"chatgpt": "https://chatgpt.com/c/", "claude_web": "https://claude.ai/chat/",
                "codex": "codex://threads/"}[row["source"]]
        return QUrl(base + thread)

    def chat_target(self, row):
        if row and row.get("desktop_id"):
            try:
                desktop_id = str(uuid.UUID(str(row["desktop_id"])))
            except (ValueError, TypeError):
                return None
            return lambda: QDesktopServices.openUrl(QUrl("claude://resume?session=" + desktop_id))
        url = self.thread_url(row)
        if url or not row or row.get("source") != "claude":
            return url
        try:
            sid = str(uuid.UUID(str(row.get("thread_id"))))
        except (ValueError, TypeError, AttributeError):
            return None
        executable = shutil.which("claude")
        if not executable:
            return None
        def resume():
            try:
                subprocess.Popen([executable, "--resume", sid], creationflags=subprocess.CREATE_NEW_CONSOLE)
            except OSError:
                self.tray.showMessage("Claude Code", "No se pudo abrir la conversación.")
        return resume

    def stop_target(self, row):
        if not row or row.get("state") != "working" or row.get("source") != "codex":
            return None
        try:
            sid = str(uuid.UUID(str(row.get("thread_id"))))
        except (ValueError, TypeError, AttributeError):
            return None
        return lambda: self.control.stop(sid)

    def stop_result(self, ok, message):
        self.prompt_popup.stop.setEnabled(True)
        self.tray.showMessage("Isla", message)

    @staticmethod
    def sliders(p, x, y):
        p.save()
        p.setPen(C("#929298"))
        for dy, knob in ((0, 4), (5, 9)):
            p.drawLine(x, y+dy, x+12, y+dy)
            p.setBrush(C("#929298"))
            p.drawEllipse(R(x+knob-1.5, y+dy-1.5, 3, 3))
        p.restore()

    def draw_session_menu(self, p):
        p.save()
        rect = self.session_menu_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(C("#b7b7bf"))
        for dx in (-5, 0, 5):
            p.drawEllipse(QPointF(rect.center().x()+dx, rect.center().y()), 1.5, 1.5)
        p.restore()

    def show_session_menu(self):
        if self.menu_open:
            return
        menu = QMenu(self)
        menu.setStyleSheet("QMenu{background:#202024;color:#eeeeef;border:1px solid #414146;"
                           "border-radius:10px;padding:5px;font:12px 'Segoe UI';}"
                           "QMenu::item{padding:7px 18px;border-radius:6px;}"
                           "QMenu::item:selected{background:#38383e;}")
        settings_action = menu.addAction("Configuración")
        reload_action = menu.addAction("Recargar sesiones")
        self.menu_open = True
        try:
            chosen = menu.exec(self.global_region(self.session_menu_rect()).bottomLeft() + QPoint(0, 3))
        finally:
            self.menu_open = False
            self.last_inside = time.monotonic()
            menu.deleteLater()
        if chosen == settings_action:
            self.connections()
        elif chosen == reload_action:
            self.refresh_sessions()
        self.update()

    def wheelEvent(self, event):
        self.offset = max(0, self.offset + (-1 if event.angleDelta().y()>0 else 1))
        self.update()

    def show_provider_menu(self):
        if self.provider_menu or not self.more_providers:
            return
        menu = QMenu(self)
        menu.setStyleSheet("QMenu {background:#202024;color:#eeeeef;border:1px solid #404046;"
                           "border-radius:10px;padding:6px;} QMenu::item {padding:7px 16px;"
                           "border-radius:6px;} QMenu::item:selected {background:#38383e;}")
        names = {"teams": "Teams", "google": "Google Meet", "chatgpt": "ChatGPT",
                 "claude_web": "Claude", "claude": "Claude Code", "codex": "Codex", "cursor": "Cursor"}
        menu.addAction("Todas las sesiones", lambda: self.pin("all"))
        menu.addSeparator()
        for brand in self.more_providers:
            pix = QPixmap(18, 18)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            self.provider_images[brand].render(painter, R(0, 0, 18, 18))
            painter.end()
            action = menu.addAction(QIcon(pix), names.get(brand, brand))
            action.setCheckable(True)
            action.setChecked(self.content == brand)
            action.triggered.connect(lambda checked=False, b=brand: self.pin(b))
        self.provider_menu = menu
        self.menu_open = True
        def closed():
            self.provider_menu = None
            self.menu_open = False
            self.last_inside = time.monotonic()
            menu.deleteLater()
        menu.aboutToHide.connect(closed)
        menu.popup(self.global_region(self.more_rect).bottomLeft() + QPoint(0, 3))

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.menu()
            return
        pos = event.position()
        x, y = (pos.x()-self.width()/2)/self.sx, pos.y()/self.sy
        if self.panel and self.content != "music" and self.session_menu_rect().contains(x, y):
            self.show_session_menu()
            return
        row = self.session_at(x, y)
        if row:
            row_y = 43 + int((y-43)//46)*46
            if self.trash_rect(row_y).contains(x, y):
                self.hide_chat(row)
                return
        if self.browser_folded:
            self.browser_expanded = True
            self.pin("all")
            self.update()
            return
        if self.browser_window is not None and self.cfg["browser_fold"] and self.browser_expanded and self.panel == "all" and R(-183, 2, 20, 36).contains(x, y):
            self.browser_expanded = False
            self.open_panel("")
            self.update()
            return
        if self.panel and self.content != "music":
            if self.more_rect.contains(x, y):
                self.show_provider_menu()
                return
            for brand, rect in self.provider_hits.items():
                if rect.contains(x, y):
                    self.pin("all" if self.content == brand else brand)
                    return
        if self.panel == "music" and self.track and R(-158, 12, 96, 96).contains(x, y):
            QDesktopServices.openUrl(QUrl("https://music.youtube.com/" if self.music.provider == "YouTube Music" else "spotify:"))
            return
        if not self.panel and self.track and R(70, 6, 24, 24).contains(x, y):
            QDesktopServices.openUrl(QUrl("https://music.youtube.com/" if self.music.provider == "YouTube Music" else "spotify:"))
            return
        if not self.panel and not self.track and not self.cfg["hide_spotify"] and self.cfg["spotify"] and self.music.running and R(66, 2, 34, 34).contains(x, y):
            QDesktopServices.openUrl(QUrl("spotify:"))
            return
        w, _, _ = self.geometry_now
        if self.panel and self.content != "music" and self.track and getattr(self, "music_link", R(26, 2, 116, 38)).contains(x, y):
            self.pin("music")
            self.update()
            return
        if self.panel == "music":
            if R(140, 3, 26, 25).contains(x, y):
                self.pin("all")
                return
            for key, rect in self.clicks.items():
                if rect.contains(x, y):
                    if key in ("prev", "next"):
                        self.track_direction = 1 if key == "next" else -1
                    cmd = float(max(0, min(1, (x+22)/156))) if key == "volume" else key
                    if key == "volume":
                        self.volume_drag = True
                        self.set_volume(cmd, force=True)
                        return
                    if self.demo:
                        t, a, playing, data, vol = self.track
                        if key in ("prev", "next"):
                            t = "Luna" if t == "Midnight Drive" else "Midnight Drive"
                        self.track = (t, a, not playing if key == "play" else playing, data,
                                      cmd if key == "volume" else vol)
                    else:
                        self.music.commands.put(cmd)
                        if key == "play" and self.track:
                            title, artist, playing, image, volume = self.track
                            self.track = (title, artist, not playing, image, volume)
                            self._play_preview = (time.monotonic() + 1.2, not playing)
                        self.update()
                    return
        row = self.session_at(x, y)
        if row and row.get("desktop_id"):
            self.unread.read([row["id"]])
            target = self.chat_target(row)
            if target:
                target()
            return
        url = self.thread_url(row)
        if url:
            self.unread.read([row["id"]])
            QDesktopServices.openUrl(url)
            return
        self.usage_popup.hide()
        self.usage_hover = None
        name = self.hit(pos, click=True)
        if not name:
            return
        if self.pinned and name == self.panel:
            self.open_panel("")
            self.hover_time = time.monotonic()+.6
        else:
            self.open_panel(name)
            self.pinned = True

    def set_volume(self, value, force=False):
        value = max(0., min(1., value))
        self.volume_target = value
        self.volume_preview_until = time.monotonic() + 1.5
        if self.demo and self.track:
            title, artist, playing, image, _ = self.track
            self.track = (title, artist, playing, image, value)
        elif force or time.monotonic() - self.volume_sent > .08:
            self.music.commands.put(value)
            self.volume_sent = time.monotonic()
        self.update()

    def usage_tip(self, brand):
        data = self.usage.data.get(brand, {})
        name = {"codex": "Codex", "claude": "Claude", "cursor": "Cursor"}.get(brand, brand)
        tint = {"codex": "#91a5ff", "claude": "#e79a77"}.get(brand, "#cccccc")
        lines = [f"<b style='color:{tint}'>{name}</b>"]
        if "week" in data:
            lines.append(f"Tokens locales · hoy: {data['today']:,} · 7 días: {data['week']:,}")
            lines.append("Anillo · cuota de 5 h" if (data.get("rate") or {}).get("primary")
                         else "Anillo · proporción de hoy en 7 días")
        else:
            lines.append("Sin datos locales de consumo")
        rate = data.get("rate") or {}
        for key in ("primary", "secondary"):
            window = rate.get(key) or {}
            if isinstance(window.get("used_percent"), (int, float)):
                minutes = window.get("window_minutes")
                label = f"{minutes//60} h" if minutes and minutes < 1440 else "semanal" if minutes == 10080 else f"{minutes} min"
                lines.append(f"Cuota {label}: {window['used_percent']:g} %")
        if brand in self.usage.api:
            cost = self.usage.api[brand]
            lines.append(f"API organización · hoy: USD {cost['today']:.2f} · 7 días: USD {cost['week']:.2f}"
                         if cost else "API · no se pudo consultar")
        return "<div>" + "<br>".join(lines) + "</div>"

    def hover_details(self, pos, x, y):
        brand = next((b for b, rect in self.chips.items()
                      if not self.panel and rect.contains(x, y)), None)
        row = self.session_at(x, y) if self.panel else None
        if row:
            row_y = 43 + int((y-43)//46)*46
            prompt = row.get("prompt") or self.usage.prompts.get(row["id"])
            title = (" ".join(clean_prompt(prompt).split()) if prompt else
                     re.sub(r"(?<=\w)-(?=\w)", " ", clean_prompt(row["label"])))
            font = QFont("Segoe UI Variable Text")
            font.setPixelSize(12)
            font.setWeight(QFont.DemiBold)
            width = min(166, math.ceil(QFontMetricsF(font).horizontalAdvance(title)))
            if not R(-126, row_y+3, width, 19).contains(x, y):
                row = None
        prompt = (row.get("prompt") or self.usage.prompts.get(row["id"])) if row else None
        if not prompt and row and row["state"] == "working":
            prompt = row["label"]
        key = ("usage", brand) if brand else ("prompt", row["id"], prompt) if prompt else None
        if key == self.usage_hover:
            return
        self.usage_hover = key
        QToolTip.hideText()
        self.prompt_popup.schedule_hide()
        self.usage_popup.schedule_hide()
        if brand:
            self.prompt_popup.hide()
            rect = self.chips[brand]
            self.usage_popup.show_usage(brand, self.usage.data.get(brand, {}), self.usage.api.get(brand),
                                       self.mapToGlobal(pos.toPoint()), self.global_region(rect))
        elif prompt:
            self.usage_popup.hide()
            row_rect = R(-171, 43 + int((y-43)//46)*46, 342, 42)
            self.prompt_popup.show_prompt(prompt, self.mapToGlobal(pos.toPoint()),
                                          self.global_region(row_rect), self.chat_target(row),
                                          self.stop_target(row), row["state"] == "working")
            self.prompt_popup.anchor = self.global_region(R(-126, row_y+3, width, 19))

    def global_region(self, rect):
        top = self.mapToGlobal(QPoint(round(self.width()/2 + rect.x()*self.sx), round(rect.y()*self.sy)))
        return QRect(top.x(), top.y(), round(rect.width()*self.sx), round(rect.height()*self.sy))

    def mouseMoveEvent(self, event):
        if self.volume_drag:
            x = (event.position().x()-self.width()/2)/self.sx
            self.set_volume((x+22)/156)
            return
        pos = event.position()
        x, y = (pos.x()-self.width()/2)/self.sx, pos.y()/self.sy
        row = self.session_at(x, y)
        row_id = row["id"] if row and 108 <= x <= 164 else None
        over_trash = bool(row and self.trash_rect(43 + int((y-43)//46)*46).contains(x, y))
        if row_id != self.hover_row_id or over_trash != self.hover_trash:
            if row_id != self.hover_row_id:
                self.trash_entered = time.monotonic()
            self.hover_row_id, self.hover_trash = row_id, over_trash
            self.update()
        if over_trash:
            self.prompt_popup.hide()
            self.usage_popup.hide()
            self.usage_hover = None
        else:
            self.hover_details(pos, x, y)
        clickable = (
            over_trash or
            (self.panel and self.content != "music" and self.session_menu_rect().contains(x, y)) or
            (self.panel == "music" and R(-158, 12, 96, 96).contains(x, y))
            or (not self.panel and self.track and R(70, 6, 24, 24).contains(x, y))
            or bool(self.thread_url(self.session_at(x, y)))
            or (self.panel and self.content != "music" and self.track
                and getattr(self, "music_link", R(26, 2, 116, 38)).contains(x, y))
        )
        self.setCursor(Qt.PointingHandCursor if clickable else Qt.ArrowCursor)

    def leaveEvent(self, event):
        self.hover_row_id = None
        self.hover_trash = False
        self.update()
        self.usage_hover = None
        QToolTip.hideText()
        self.prompt_popup.schedule_hide()
        self.usage_popup.schedule_hide()
        self.unsetCursor()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.volume_drag:
            self.volume_drag = False
            x = (event.position().x()-self.width()/2)/self.sx
            self.set_volume((x+22)/156, force=True)

    def menu(self):
        if self.menu_open:
            return
        self.menu_open = True
        menu = QMenu()
        menu.setStyleSheet("QMenu{background:#151516;color:white;border:1px solid #303033;padding:5px} QMenu::item{padding:6px 24px} QMenu::item:selected{background:#38383a;border-radius:5px}")
        menu.addAction("Isla   ·   Demo" if self.demo else self.music.status).setEnabled(False)
        menu.addAction("Ver todas las sesiones", self.show_all)
        menu.addAction("Conexiones", self.connections)
        if self.track:
            menu.addAction("Abrir reproductor", lambda: self.pin("music"))
        if self.demo:
            menu.addAction("Demo · Cambiar escenario", self.cycle)
        menu.addSeparator()
        def option(parent, title, key, value, checked):
            act = parent.addAction(title)
            act.setCheckable(True)
            act.setChecked(checked)
            act.triggered.connect(lambda: self.change(key, value))
        for title, key, values in [
                ("Tamaño", "scale", [(f"{int(n*100)} %", n) for n in (.85, 1., 1.15, 1.3)]),
                ("Animación de avisos", "alerts", [(v, v) for v in ("Baja", "Media", "Alta")]),
                ("Grupos visibles", "icons", [(str(i), i) for i in range(4)]),
                ("Pantalla", "monitor", [(s.name(), i) for i,s in enumerate(QApplication.screens())])]:
            sub = menu.addMenu(title)
            for text, value in values:
                option(sub, text, key, value, self.cfg[key] == value)
        for title, key in [("Reloj", "clock"), ("Spotify", "spotify"), ("Sonido doble", "sound"),
                           ("Expandir al recibir avisos", "expand"), ("Modo avanzado", "advanced")]:
            option(menu, title, key, not self.cfg[key], self.cfg[key])
        menu.addAction("Restablecer diseño", lambda: self.change("", None))
        menu.addSeparator()
        menu.addAction("Salir de Isla", QApplication.quit)
        menu.exec(QCursor.pos())
        self.menu_open = False

    def connections(self):
        from hooks import config_path
        dialog = QDialog()
        dialog.setWindowTitle("Isla · Conexiones")
        dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        dialog.setAttribute(Qt.WA_TranslucentBackground, False)
        dialog.setFixedWidth(min(1040, max(460, self.display.availableGeometry().width()-40)))
        dialog.setStyleSheet("""
            QDialog {background-color:#19191c; border:1px solid #39393e; border-radius:22px;}
            QLabel {color:#d4d4da; background:transparent; border:none; font-family:'Segoe UI'; font-size:14px;}
            QPushButton {padding:11px 16px; background:#29292e; color:#f1f1f4;
                border:1px solid #39393f; border-radius:12px; text-align:left; font-family:'Segoe UI'; font-size:14px;}
            QPushButton:hover {background:#35353b; border-color:#505058;}
            QPushButton:pressed {background:#404047;}
        """)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(9)
        heading = QLabel("Configuración")
        heading.setStyleSheet("color:#ffffff; font-size:21px; font-weight:600;")
        header = QHBoxLayout()
        header.addWidget(heading)
        header.addStretch()
        info = QPushButton("ⓘ")
        info.setFixedSize(32, 32)
        info.setStyleSheet("QPushButton{background:transparent;color:#a0a0a8;border:none;padding:0;text-align:center;font-size:19px;}")
        info.setToolTip("Información sobre conexiones")
        info.clicked.connect(lambda: QMessageBox.information(dialog, "Conexiones de Isla",
            "Claude Code, Codex y Cursor usan hooks que requieren confianza en cada cliente. "
            "Se guardan respaldos locales al modificar ajustes.\n\n"
            "Teams usa Microsoft Graph para calendario y chats. Google Meet usa Google Calendar con permiso de lectura. "
            "ChatGPT web usa una extensión local opcional para compartir estado y último mensaje. "
            "La búsqueda de portadas en internet envía título y artista a Apple iTunes cuando Windows no entrega una imagen. "
            "Podés desactivarla en Visibilidad."))
        header.addWidget(info)
        close = QPushButton("×")
        close.setFixedSize(32, 32)
        close.setCursor(Qt.PointingHandCursor)
        close.setAccessibleName("Cerrar configuración")
        close.setStyleSheet("QPushButton{background:transparent;color:#a0a0a8;border:none;padding:0;text-align:center;font-size:23px;} QPushButton:hover{background:#34343a;color:white;border-radius:9px;}")
        close.clicked.connect(dialog.accept)
        header.addWidget(close)
        layout.addLayout(header)
        layout.addSpacing(9)
        outer = layout
        workspace = QHBoxLayout()
        workspace.setSpacing(16)
        sidebar = QVBoxLayout()
        sidebar.setSpacing(5)
        sidebar.setAlignment(Qt.AlignTop)
        workspace.addLayout(sidebar)
        pages = QStackedWidget()
        pages.setFixedHeight(min(520, max(240, self.display.availableGeometry().height()-180)))
        workspace.addWidget(pages, 1)
        outer.addLayout(workspace)

        def two_column_page():
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setStyleSheet("QScrollArea{background:#19191c;border:none;} QScrollArea > QWidget > QWidget{background:#19191c;} QScrollBar:vertical{width:7px;background:#19191c;} QScrollBar::handle:vertical{background:#48484f;border-radius:3px;}")
            body = QWidget()
            page_layout = QVBoxLayout(body)
            page_layout.setContentsMargins(0, 0, 5, 4)
            page_layout.setAlignment(Qt.AlignTop)
            column_host = QWidget()
            columns = QHBoxLayout(column_host)
            columns.setContentsMargins(0, 0, 0, 0)
            columns.setSpacing(12)
            page_layout.addWidget(column_host)
            layouts = []
            for _ in range(2):
                column = QWidget()
                part = QVBoxLayout(column)
                part.setContentsMargins(0, 0, 0, 0)
                part.setSpacing(8)
                part.setAlignment(Qt.AlignTop)
                columns.addWidget(column, 1)
                layouts.append(part)
            scroll.setWidget(body)
            pages.addWidget(scroll)
            return layouts

        connection_columns = two_column_page()
        option_columns = two_column_page()
        instructions = QTextBrowser()
        instructions.setOpenExternalLinks(False)
        instructions.setOpenLinks(False)
        instructions.setStyleSheet("QTextBrowser{background:#19191c;color:#d4d4da;border:none;font:14px 'Segoe UI';}")
        instructions.setHtml("""<h2>Guía de Isla</h2>
        <p>Pasá el mouse sobre la isla para ver sesiones. Hacé clic para fijar el panel.</p>
        <h3>Conectores</h3><p>Usá + para configurar un servicio y ✓ para desconectarlo. Claude Code, Codex y Cursor requieren hooks locales. Revisá y confiá en ellos desde cada cliente.</p>
        <p>ChatGPT y Claude web requieren la extensión local. Teams usa permisos de Microsoft Graph. Google Meet requiere autorización de Google Calendar.</p>
        <h3>Opciones</h3><p>Los interruptores se guardan al cambiar. Podés ocultar agentes, música o reuniones y plegar Isla al usar navegadores.</p>
        <h3>Documentación</h3><p>Manual de uso · Guía de diseño y validación</p>""")
        pages.addWidget(instructions)
        nav_buttons = []
        def select_page(index):
            if pages.currentIndex() != index:
                pages.setUpdatesEnabled(False)
                try:
                    pages.setCurrentIndex(index)
                finally:
                    pages.setUpdatesEnabled(True)
                    pages.update()
            for i, button in enumerate(nav_buttons):
                button.setChecked(i == index)
        for index, title in enumerate(("Conectores", "Opciones", "Instrucciones")):
            nav = QPushButton(title)
            nav.setFixedWidth(142)
            nav.setCheckable(True)
            nav.setCursor(Qt.PointingHandCursor)
            nav.setStyleSheet("QPushButton{background:transparent;color:#aaaab2;border:none;border-radius:9px;padding:9px;text-align:left;font:14px 'Segoe UI';} QPushButton:hover{background:#29292e;} QPushButton:checked{background:#34343b;color:white;}")
            nav.clicked.connect(lambda checked=False, i=index: select_page(i))
            sidebar.addWidget(nav)
            nav_buttons.append(nav)
        select_page(0)
        connection_count = 0
        check = QPixmap(18, 18)
        check.fill(Qt.transparent)
        painter = QPainter(check)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(C("#a8d8bd"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(4, 9, 8, 13)
        painter.drawLine(8, 13, 15, 5)
        painter.end()
        check_icon = QIcon(check)
        def connection_state(action, connected, available=True):
            action.setProperty("connected", connected)
            action.setIcon(check_icon if connected else QIcon())
            action.setText("" if connected else "+" if available else "—")
            action.setToolTip("Desconectar" if connected else "Conectar" if available else "Sin integración directa")
            action.setEnabled(available)
            action.setStyleSheet("""
                QPushButton {background:#393940;color:#eeeef2;border:none;border-radius:9px;
                    padding:0;text-align:center;font-size:19px;}
                QPushButton:hover {background:#484850;}
                QPushButton:disabled {color:#777780;background:#303035;}
            """ + ("QPushButton{color:#a1dfbb;background:#263c32;} QPushButton:hover{background:#31503e;}"
                   if connected else ""))
        def connection_row(button, title, connected=False, available=True, status="✓ Conectado"):
            nonlocal connection_count
            row = QWidget()
            row.setFixedHeight(48)
            row.setStyleSheet("QWidget {background:#252529; border-radius:12px;} QLabel {background:transparent;border:none;}")
            line = QHBoxLayout(row)
            line.setContentsMargins(13, 7, 10, 7)
            line.setSpacing(10)
            icon = QLabel()
            icon.setFixedSize(22, 22)
            icon.setPixmap(button.icon().pixmap(20, 20))
            line.addWidget(icon)
            label = QLabel(title)
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            line.addWidget(label)
            line.addStretch()
            action = QPushButton()
            action.setFixedSize(34, 32)
            action.setCursor(Qt.PointingHandCursor)
            action.setAccessibleName(f"Conexión de {title}")
            connection_state(action, connected, available)
            action.clicked.connect(button.click)
            button.action_control = action
            if not available:
                action.setEnabled(False)
                row.setStyleSheet("QWidget {background:#202023; border-radius:12px;} QLabel {background:transparent;border:none;color:#85858e;}")
                fade = QGraphicsOpacityEffect(icon)
                fade.setOpacity(.42)
                icon.setGraphicsEffect(fade)
                action.setFixedWidth(112)
                action.setText("Próximamente")
                action.setStyleSheet("QPushButton {background:#2a2a2e;color:#898992;border:none;border-radius:9px;font:14px 'Segoe UI';padding:0;text-align:center;}")
                action.setCursor(Qt.ArrowCursor)
                action.setToolTip("Integración todavía no disponible")
            line.addWidget(action)
            connection_columns[0 if connection_count < 5 else 1].addWidget(row)
            connection_count += 1
        for app, title in (("claude", "Claude Code"), ("codex", "Codex"), ("cursor", "Cursor")):
            try:
                data = json.loads(config_path(app).read_text(encoding="utf-8-sig"))
                installed = "--isla-hook-v1" in json.dumps(data.get("hooks", {}))
            except (OSError, ValueError):
                installed = False
            button = QPushButton(f"{title} · {'Hook configurado' if installed else 'Conectar'}")
            button.connected = installed
            button.setIcon(QIcon(str(Path(__file__).parent / "assets" /
                {"claude":"claude-color.svg", "codex":"codex-color.svg", "cursor":"cursor.svg"}[app])))
            def toggle(_, app=app, button=button):
                if button.connected and QMessageBox.question(dialog, "Desconectar",
                    f"¿Querés quitar la conexión de Isla con {app.title()}?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                result = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"),
                    str(Path(__file__).with_name("hooks.py")), "remove" if button.connected else "install", app],
                    capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
                if result.returncode:
                    QMessageBox.warning(dialog, "Configuración", "No se pudo modificar el hook.")
                else:
                    button.connected = not button.connected
                    connection_state(button.action_control, button.connected)
            button.clicked.connect(toggle)
            live = any(r["source"] == app for r in self.rows)
            connection_row(button, title, installed, status="✓ Conectado" if live else "✓ Configurado")
        def web_action(provider, title, key, button):
            if provider in self.web.tokens and self.web.server:
                if QMessageBox.question(dialog, title, f"¿Desconectar {title} de Isla?",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                    self.web.disable(provider)
                    self.change(key, False)
                    connection_state(button.action_control, False)
                return
            try:
                self.web.start((provider,))
            except OSError as exc:
                QMessageBox.warning(dialog, title, f"No se pudo iniciar el puente local: {exc}")
                return
            self.change(key, True)
            connection_state(button.action_control, True)
            setup = QMessageBox(dialog)
            setup.setWindowTitle(f"Conectar {title}")
            setup.setText("Instalá la extensión local en Chrome o Edge.")
            setup.setInformativeText("En extensiones, activá el modo desarrollador y elegí Cargar descomprimida. "
                f"Seleccioná browser-extension y pegá el código en el campo de {title} de las opciones de la extensión. "
                f"Después recargá {title}. La extensión comparte el último mensaje y el estado con Isla en tu PC.")
            copy = setup.addButton("Copiar código y abrir carpeta", QMessageBox.AcceptRole)
            setup.addButton("Cerrar", QMessageBox.RejectRole)
            setup.exec()
            if setup.clickedButton() == copy:
                QApplication.clipboard().setText(pairing_token(provider))
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(__file__).parent / "browser-extension")))
        for provider, title, key, asset in (("chatgpt", "ChatGPT", "web_enabled", "openai.svg"),):
            button = QPushButton(title)
            button.setIcon(QIcon(str(Path(__file__).parent / "assets" / asset)))
            button.clicked.connect(lambda _, p=provider, t=title, k=key, b=button: web_action(p, t, k, b))
            connection_row(button, title, bool(self.web.server and provider in self.web.tokens))
        for name, asset in (("Grok", "grok.svg"), ("DeepSeek", "deepseek.svg")):
            unavailable = QPushButton(name)
            unavailable.setIcon(QIcon(str(Path(__file__).parent / "assets" / asset)))
            connection_row(unavailable, name, available=False)
        teams = QPushButton("Teams · " + self.teams.status)
        teams.setIcon(QIcon(str(Path(__file__).parent/"assets"/"teams.svg")))
        def teams_action():
            if self.teams.token or self.teams.status == "Esperando autorización":
                self.teams.disconnect()
            else:
                client, ok = QInputDialog.getText(dialog, "Microsoft Teams", "Id. de aplicación pública de Microsoft Entra")
                if not ok or not client.strip():
                    return
                try:
                    self.teams.login(client.strip(), lambda message: QMessageBox.information(dialog, "Autorizar Microsoft", message))
                except Exception as exc:
                    QMessageBox.warning(dialog, "Teams", str(exc))
            teams.setText("Teams · " + self.teams.status)
        teams.clicked.connect(teams_action)
        connection_row(teams, "Teams", bool(self.teams.token))
        google = QPushButton("Google Meet · " + (self.google.status if not self.demo else "Demo"))
        google.setIcon(QIcon(str(Path(__file__).parent/"assets"/"google-meet.svg")))
        def google_action():
            if self.demo:
                return
            if self.google.credentials:
                self.google.disconnect()
            else:
                file, _ = QFileDialog.getOpenFileName(dialog, "OAuth de Google para escritorio", "", "JSON (*.json)")
                if not file:
                    return
                self.google.connect(file)
            google.setText("Google Meet · " + self.google.status)
        google.clicked.connect(google_action)
        connection_row(google, "Google Meet", bool(self.google.credentials))
        def refresh_connections():
            for button, connected in ((teams, bool(self.teams.token)),
                                      (google, bool(self.google.credentials))):
                action = button.action_control
                if action.property("connected") != connected:
                    connection_state(action, connected)
        refresh_timer = QTimer(dialog)
        refresh_timer.timeout.connect(refresh_connections)
        refresh_timer.start(1000)
        for index, (title, key) in enumerate((("Ocultar agentes", "hide_agents"), ("Ocultar música", "hide_spotify"),
                           ("Ocultar reuniones", "hide_meetings"), ("Ocultar alertas", "hide_alerts"),
                           ("Ocultar en pantalla completa", "fullscreen"),
                           ("Plegar al usar navegadores", "browser_fold"),
                           ("Buscar portadas en internet", "online_covers"),
                           ("Detectar sesiones locales de Codex", "local_codex"),
                           ("Mover a otro monitor", "move_monitor"),
                           ("Iniciar Isla con Windows", "startup"))):
            row = QWidget()
            row.setFixedHeight(48)
            row.setStyleSheet("background:#252529;border-radius:12px;")
            line = QHBoxLayout(row)
            line.setContentsMargins(13, 8, 10, 8)
            caption = QLabel(title)
            caption.setWordWrap(False)
            line.addWidget(caption, 1)
            switch = Switch()
            if key == "move_monitor":
                switch.setToolTip("Mover al otro monitor cuando la pantalla esté en modo completo")
            switch.setChecked(startup_enabled() if key == "startup" else self.cfg[key])
            switch.setStyleSheet("""
                QCheckBox {background:transparent; border:none;}
                QCheckBox::indicator {width:34px;height:20px;border-radius:10px;background:#44444b;}
                QCheckBox::indicator:checked {background:#35a766;}
            """)
            def toggle_option(value, key=key, switch=switch):
                if key != "startup":
                    self.change(key, value)
                    return
                try:
                    set_startup(value)
                except OSError as exc:
                    switch.blockSignals(True)
                    switch.setChecked(startup_enabled())
                    switch.blockSignals(False)
                    QMessageBox.warning(dialog, "Inicio de Windows", str(exc))
            switch.toggled.connect(toggle_option)
            line.addWidget(switch)
            option_columns[0 if index < 5 else 1].addWidget(row)
        screen_section = QWidget()
        screen_section.setStyleSheet("QWidget#screenSection{background:#252529;border-radius:12px;} "
                                     "QLabel{background:transparent;border:none;}")
        screen_section.setObjectName("screenSection")
        screen_layout = QHBoxLayout(screen_section)
        screen_layout.setContentsMargins(13, 10, 10, 10)
        screen_layout.addWidget(QLabel("Pantalla de Isla"), 1)
        screen_choice = QComboBox()
        screen_choice.setMinimumWidth(210)
        screen_choice.setCursor(Qt.PointingHandCursor)
        screen_choice.setStyleSheet("QComboBox{background:#35353c;color:#eeeeef;border:1px solid #45454d;"
                                    "border-radius:10px;padding:9px 32px 9px 14px;font:14px 'Segoe UI';} "
                                    "QComboBox:hover{background:#404047;border-color:#585862;} "
                                    "QComboBox::drop-down{border:none;width:28px;} "
                                    "QComboBox QAbstractItemView{background:#29292e;color:#eeeeef;"
                                    "selection-background-color:#41414a;border:1px solid #45454d;outline:none;}")
        screen_layout.addWidget(screen_choice)
        pages.widget(1).widget().layout().addSpacing(12)
        pages.widget(1).widget().layout().addWidget(screen_section)
        screen_signature = None
        def refresh_screen_choices():
            nonlocal screen_signature
            screens = QApplication.screens()
            signature = tuple((s.name(), s.size().width(), s.size().height(),
                               s == QApplication.primaryScreen()) for s in screens)
            if signature == screen_signature:
                return
            screen_signature = signature
            screen_choice.blockSignals(True)
            screen_choice.clear()
            for i, screen in enumerate(screens, 1):
                size = screen.size()
                suffix = " · principal" if screen == QApplication.primaryScreen() else ""
                screen_choice.addItem(f"Pantalla {i} · {size.width()} × {size.height()}{suffix}", screen.name())
            screen_choice.addItem("Todas las pantallas", "__all__")
            selected = "__all__" if self.cfg["monitor_all"] else self.cfg["monitor_name"]
            index = screen_choice.findData(selected)
            if index < 0:
                index = min(self.cfg["monitor"], max(0, len(screens)-1))
            screen_choice.setCurrentIndex(index)
            screen_choice.blockSignals(False)
        def select_screen(index):
            name = screen_choice.itemData(index)
            if not name:
                return
            self.cfg["monitor_all"] = name == "__all__"
            if name != "__all__":
                self.cfg["monitor_name"] = name
                self.active_display_name = name
            self.full_check = 0
            self.change("monitor_all", self.cfg["monitor_all"])
        refresh_screen_choices()
        screen_choice.currentIndexChanged.connect(select_screen)
        refresh_timer.timeout.connect(refresh_screen_choices)
        from PySide6.QtGui import QPainterPath, QRegion
        dialog.adjustSize()
        outline = QPainterPath()
        outline.addRoundedRect(R(dialog.rect()), 22, 22)
        dialog.setMask(QRegion(outline.toFillPolygon().toPolygon()))
        self.settings_open = True
        try:
            dialog.exec()
        finally:
            self.settings_open = False

    def show_all(self):
        self.pin("all")

    def pin(self, name):
        self.open_panel(name)
        self.pinned = True

    def cycle(self):
        self.open_panel("")
        if self.alert:
            self.rows[0]["state"] = "working"
        elif self.rows:
            self.rows = []
        elif self.track:
            self.change("spotify", False)
        else:
            self.rows = demo_rows()
            self.change("spotify", True)
        self.poll()

    def change(self, key, value):
        if key:
            self.cfg[key] = value
        else:
            self.cfg = DEFAULT.copy()
        if not self.demo:
            CONFIG.write_text(json.dumps(self.cfg, indent=2), encoding="utf8")
        elif not self.cfg["spotify"]:
            self.track = None
        elif not self.track:
            self.track = ("Midnight Drive", "Neon Coast", True, b"", .8)
        self.music.enabled = self.cfg["spotify"]
        self.music.lookup_enabled = self.cfg["online_covers"]
        self.codex_local.enabled = self.cfg["local_codex"]
        if key in (None, "", "scale", "width", "height", "monitor", "monitor_all", "monitor_name", "advanced"):
            if key == "monitor":
                screens = QApplication.screens()
                self.cfg["monitor_name"] = screens[value].name() if 0 <= value < len(screens) else ""
                self.cfg["monitor_all"] = False
                if not self.demo:
                    CONFIG.write_text(json.dumps(self.cfg, indent=2), encoding="utf8")
            self.full_monitor = None
            self.arrange()
        self.update()


if __name__ == "__main__":
    if "--demo" not in sys.argv and "--managed" not in sys.argv:
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("supervisor.py"))],
                         creationflags=subprocess.CREATE_NO_WINDOW)
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ROOT.mkdir(parents=True, exist_ok=True)
    demo = "--demo" in sys.argv
    lock = QLockFile(str(ROOT / "isla.lock"))
    if lock.tryLock(100):
        island = Island(demo)
        island.show()
        if "--managed" in sys.argv:
            token = sys.argv[sys.argv.index("--managed") + 1]
            heartbeat_path = ROOT / ("heartbeat-" + token + ".txt")
            heartbeat_timer = QTimer(island)
            heartbeat_count = 0
            def heartbeat():
                global heartbeat_count
                heartbeat_count += 1
                try:
                    temporary = heartbeat_path.with_suffix(".tmp")
                    temporary.write_text(str(heartbeat_count), encoding="ascii")
                    os.replace(temporary, heartbeat_path)
                except OSError:
                    pass
            heartbeat()
            heartbeat_timer.timeout.connect(heartbeat)
            heartbeat_timer.start(2000)
        sys.exit(app.exec())
