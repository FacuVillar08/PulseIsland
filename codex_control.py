"""Interrupt only an identified live turn on the existing Codex control socket."""
import json
import queue
import shutil
import subprocess
import uuid
from threading import Thread
from PySide6.QtCore import QObject, Signal


def interrupt(thread_id):
    thread_id = str(uuid.UUID(str(thread_id)))
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex CLI no disponible")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([executable, "app-server", "proxy"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf8", creationflags=flags)
    messages = queue.Queue()
    def read():
        try:
            for line in proc.stdout:
                messages.put(line)
        finally:
            messages.put(None)
    Thread(target=read, daemon=True).start()
    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
    def request(number, method, params):
        send({"id": number, "method": method, "params": params})
        import time
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                line = messages.get(timeout=max(.01, deadline-time.monotonic()))
            except queue.Empty:
                break
            if line is None:
                break
            try:
                response = json.loads(line)
            except ValueError:
                continue
            if response.get("id") == number and ("result" in response or "error" in response):
                if "error" in response:
                    raise RuntimeError("Codex rechazó la solicitud")
                return response.get("result") or {}
        raise RuntimeError("El control de Codex no está disponible")
    try:
        request(1, "initialize", {"clientInfo": {"name": "isla", "version": "1.0"}})
        send({"method": "initialized"})
        cursor = None
        while True:
            result = request(2, "thread/loaded/list", {"limit": 100, "cursor": cursor})
            if thread_id in result.get("data", []):
                break
            cursor = result.get("nextCursor")
            if not cursor:
                raise RuntimeError("La sesión no está en el servidor de control")
        turns = request(3, "thread/turns/list", {"threadId": thread_id, "limit": 1})
        turn = next((t for t in turns.get("data", []) if t.get("status") == "inProgress"), None)
        if not turn:
            raise RuntimeError("La sesión ya no está trabajando")
        request(4, "turn/interrupt", {"threadId": thread_id, "turnId": turn["id"]})
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()


class Control(QObject):
    result = Signal(bool, str)

    def stop(self, thread_id):
        def run():
            try:
                interrupt(thread_id)
                self.result.emit(True, "Interrupción solicitada")
            except (OSError, ValueError, RuntimeError, KeyError) as error:
                self.result.emit(False, str(error))
        Thread(target=run, daemon=True).start()
