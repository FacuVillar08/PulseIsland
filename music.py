"""Spotify desktop via Windows media sessions, on a dedicated MTA thread."""
from queue import Queue, Empty
from threading import Thread
import time
import ctypes


def youtube_music_session(session):
    """Identify browser media sessions by a visible YouTube Music window title."""
    app = session.source_app_user_model_id.lower()
    if "youtube music" in app or "music.youtube.com" in app:
        return True
    if not any(b in app for b in ("chrome", "edge", "firefox", "brave", "vivaldi", "opera")):
        return False
    try:
        from ctypes import wintypes as w
        user = ctypes.windll.user32
        found = []
        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def visit(hwnd, _):
            if user.IsWindowVisible(hwnd):
                title = ctypes.create_unicode_buffer(1024)
                user.GetWindowTextW(w.HWND(hwnd), title, len(title))
                if "youtube music" in title.value.lower():
                    found.append(True)
            return True
        user.EnumWindows(visit, 0)
        return bool(found)
    except (OSError, AttributeError):
        return False


def thumbnail(props):
    try:
        if not props.thumbnail:
            return b""
        stream = props.thumbnail.open_read_async().get()
        if 0 < stream.size <= 4000000:
            from winrt.windows.storage.streams import DataReader
            reader = DataReader(stream.get_input_stream_at(0))
            data = bytearray(reader.load_async(stream.size).get())
            reader.read_bytes(data)
            return bytes(data)
    except Exception:
        pass
    return b""


def volume(value=None):
    try:
        from pycaw.pycaw import AudioUtilities
        result = None
        for audio in AudioUtilities.GetAllSessions():
            if audio.Process and audio.Process.name().lower() == "spotify.exe":
                control = audio.SimpleAudioVolume
                if value is not None:
                    control.SetMasterVolume(value, None)
                result = control.GetMasterVolume()
        return result
    except Exception:
        return None


class Music:
    def __init__(self):
        self.commands = Queue()
        self.track = None
        self.status = "Buscando Spotify…"
        self.enabled = True
        self.running = False
        self.provider = "Spotify"
        self.peak = None
        self.cover = b""
        self.cover_key = None
        self.lookup_enabled = True

    def start(self):
        Thread(target=self.run, daemon=True).start()
        Thread(target=self.meter, daemon=True).start()
        Thread(target=self.covers, daemon=True).start()

    def cover_for(self, key):
        return self.cover if key and self.cover_key == tuple(key) else b""

    def covers(self):
        import sys
        sys.coinit_flags = 0
        import comtypes
        comtypes.CoInitializeEx(0)
        try:
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
            manager = None
            attempts = {}
            while True:
                key = self.track[:2] if self.track else None
                if not self.enabled or not key or key == self.cover_key:
                    time.sleep(1.5)
                    continue
                try:
                    manager = manager or Manager.request_async().get()
                    session = next((s for s in manager.get_sessions()
                                    if ("spotify" in s.source_app_user_model_id.lower()
                                        if self.provider == "Spotify" else youtube_music_session(s))), None)
                    if session:
                        props = session.try_get_media_properties_async().get()
                        if (props.title, props.artist) == key:
                            data = thumbnail(props)
                            if data and self.track and self.track[:2] == key:
                                self.cover = data
                                self.cover_key = key
                except Exception:
                    manager = None
                if key != self.cover_key and self.lookup_enabled:
                    last, count = attempts.get(key, (0, 0))
                    if count < 2 or time.monotonic()-last > 60:
                        attempts[key] = (time.monotonic(), count+1)
                        from cover_lookup import lookup
                        data = lookup(key)
                        if data and self.track and self.track[:2] == key:
                            self.cover = data
                            self.cover_key = key
                        if len(attempts) > 100:
                            attempts = {key: attempts[key]}
                time.sleep(1)
        finally:
            comtypes.CoUninitialize()

    def meter(self):
        """Read only Spotify's Windows session peak, while playing."""
        import sys
        sys.coinit_flags = 0
        import comtypes
        comtypes.CoInitializeEx(0)
        meter = None
        checked = 0
        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            while True:
                if not self.enabled or self.provider != "Spotify" or not self.track or not self.track[2]:
                    self.peak = None
                    meter = None
                    time.sleep(.7)
                    continue
                try:
                    if not meter or time.monotonic()-checked > 5:
                        meter = None
                        for session in AudioUtilities.GetAllSessions():
                            if session.Process and session.Process.name().lower() == "spotify.exe":
                                meter = session._ctl.QueryInterface(IAudioMeterInformation)
                                break
                        checked = time.monotonic()
                    self.peak = meter.GetPeakValue() if meter else None
                except Exception:
                    meter = None
                    self.peak = None
                time.sleep(.07 if meter else .7)
        finally:
            comtypes.CoUninitialize()

    def run(self):
        try:
            import sys
            sys.coinit_flags = 0
            import comtypes
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
            comtypes.CoInitializeEx(0)
        except Exception as exc:
            self.status = f"Sin multimedia · {type(exc).__name__}"
            return
        manager = cached = None
        level = None
        volume_checked = 0
        process_checked = 0
        cmd = None
        while True:
            try:
                import psutil
                if time.monotonic() - process_checked > 2 or not self.running:
                    self.running = any((p.info["name"] or "").lower() == "spotify.exe"
                                       for p in psutil.process_iter(["name"]))
                    process_checked = time.monotonic()
                manager = manager or Manager.request_async().get()
                sessions = manager.get_sessions()
                spotify = next((s for s in sessions if "spotify" in s.source_app_user_model_id.lower()), None)
                youtube = next((s for s in sessions if youtube_music_session(s)), None)
                s = next((s for s in (spotify, youtube) if s and
                          s.get_playback_info().playback_status == 4), None) or spotify or youtube
                self.provider = "YouTube Music" if s is youtube and youtube is not None else "Spotify"
                self.running = bool(s)
                if not s:
                    self.track = cached = None
                    self.status = "Spotify cerrado"
                    manager = None
                    time.sleep(2)
                    continue
                if not self.enabled:
                    self.track = None
                    time.sleep(1)
                    cmd = None
                    continue
                if s is None:
                    self.track = cached = None
                    self.status = "Spotify sin sesión"
                else:
                    ok = True
                    if cmd in ("prev", "next", "play"):
                        ok = {"prev": s.try_skip_previous_async, "next": s.try_skip_next_async,
                              "play": s.try_toggle_play_pause_async}[cmd]().get()
                    if self.provider != "Spotify":
                        level = None
                    elif isinstance(cmd, float):
                        level = volume(cmd)
                    elif time.monotonic() - volume_checked > 8:
                        level = volume()
                        volume_checked = time.monotonic()
                    props = s.try_get_media_properties_async().get()
                    key = (props.title, props.artist)
                    artwork = self.cover_for(key)
                    self.track = (*key, s.get_playback_info().playback_status == 4, artwork,
                                  level)
                    self.status = self.provider + " conectado" if ok else "Control rechazado"
            except Exception as exc:
                self.status = f"Multimedia · {type(exc).__name__}"
                self.track = manager = None
            try:
                cmd = self.commands.get(timeout=.6 if self.track else 2)
            except Empty:
                cmd = None
