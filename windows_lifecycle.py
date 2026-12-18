"""Per-user Windows startup and session notifications for Isla."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "Isla"
WM_WTSSESSION_CHANGE = 0x02B1
WM_POWERBROADCAST = 0x0218


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE)
        return True
    except FileNotFoundError:
        return False


def set_startup(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            exe = Path(sys.executable).with_name("pythonw.exe")
            if not exe.exists():
                raise FileNotFoundError("No se encontró pythonw.exe")
            command = subprocess.list2cmdline([str(exe), str(Path(__file__).with_name("isla.py").resolve())])
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, VALUE)
            except FileNotFoundError:
                pass


def register_session(hwnd, enable=True):
    try:
        api = ctypes.windll.wtsapi32
        if enable:
            return bool(api.WTSRegisterSessionNotification(wintypes.HWND(hwnd), 0))
        return bool(api.WTSUnRegisterSessionNotification(wintypes.HWND(hwnd)))
    except (AttributeError, OSError):
        return False


def session_event(address):
    msg = wintypes.MSG.from_address(int(address))
    if msg.message == WM_WTSSESSION_CHANGE:
        if msg.wParam in (7, 2, 4):  # lock or disconnect
            return "sleep"
        if msg.wParam in (8, 1, 3):  # unlock or reconnect
            return "resume"
    if msg.message == WM_POWERBROADCAST:
        if msg.wParam == 4:
            return "sleep"
        if msg.wParam in (7, 18):
            return "resume"
    return None
