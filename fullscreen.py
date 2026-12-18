"""Detect the foreground window's fullscreen monitor on Windows."""
import ctypes as c
from ctypes import wintypes as w


def foreground_browser():
    """Return the foreground browser window and its monitor, if any."""
    browsers = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
                "vivaldi.exe", "chromium.exe", "arc.exe", "librewolf.exe", "waterfox.exe",
                "zen.exe", "duckduckgo.exe", "floorp.exe", "whale.exe"}
    try:
        u, k = c.windll.user32, c.windll.kernel32
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.OpenProcess.restype = w.HANDLE
        k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
        k.CloseHandle.argtypes = [w.HANDLE]
        hwnd = u.GetForegroundWindow()
        pid = w.DWORD()
        if not hwnd or not u.GetWindowThreadProcessId(hwnd, c.byref(pid)):
            return None
        process = k.OpenProcess(0x1000, False, pid.value)
        if not process:
            return None
        try:
            buf = c.create_unicode_buffer(32768)
            size = w.DWORD(len(buf))
            if not k.QueryFullProcessImageNameW(process, 0, buf, c.byref(size)):
                return None
            if buf.value.rsplit("\\", 1)[-1].casefold() not in browsers:
                return None
        finally:
            k.CloseHandle(process)
        u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
        u.MonitorFromWindow.restype = w.HANDLE
        u.GetMonitorInfoW.argtypes = [w.HANDLE, c.POINTER(MonitorInfo)]
        info = MonitorInfo()
        info.size = c.sizeof(info)
        if u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), c.byref(info)):
            return (hwnd, info.device)
    except (OSError, AttributeError):
        pass
    return None


class MonitorInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD),
                ("device", w.WCHAR * 32)]


def fullscreen_rect():
    try:
        u = c.windll.user32
        u.GetForegroundWindow.restype = w.HWND
        u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
        u.MonitorFromWindow.restype = w.HANDLE
        u.GetMonitorInfoW.argtypes = [w.HANDLE, c.POINTER(MonitorInfo)]
        hwnd = u.GetForegroundWindow()
        if not hwnd or u.IsIconic(w.HWND(hwnd)):
            return None
        rect = w.RECT()
        if not u.GetWindowRect(w.HWND(hwnd), c.byref(rect)):
            return None
        info = MonitorInfo()
        info.size = c.sizeof(info)
        if not u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), c.byref(info)):
            return None
        m = info.monitor
        if all(abs(a-b) <= 1 for a,b in zip(
                (rect.left, rect.top, rect.right, rect.bottom),
                (m.left, m.top, m.right, m.bottom))):
            return info.device
    except (OSError, AttributeError):
        pass
    return None
