"""Supervise the Qt process independently of its GUI event loop on Windows."""
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from bridge import ROOT


def run():
    ROOT.mkdir(parents=True, exist_ok=True)
    guard = (ROOT / "supervisor.lock").open("a+b")
    try:
        guard.seek(0)
        msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        guard.close()
        return
    exe = Path(sys.executable).with_name("pythonw.exe")
    script = Path(__file__).with_name("isla.py")
    try:
        while True:
            token = uuid.uuid4().hex
            heartbeat = ROOT / ("heartbeat-" + token + ".txt")
            child = subprocess.Popen([str(exe), str(script), "--managed", token])
            last_change = last_check = time.monotonic()
            last_value = None
            timed_out = False
            while child.poll() is None:
                time.sleep(2)
                now = time.monotonic()
                if now-last_check > 10:  # Windows sleep or a stalled supervisor
                    last_change = now
                last_check = now
                try:
                    value = heartbeat.read_text(encoding="ascii")
                except OSError:
                    value = None
                if value and value != last_value:
                    last_value, last_change = value, now
                if now-last_change > (35 if last_value else 75):
                    timed_out = True
                    # Windows venv executables may launch a second Python process.
                    # Terminate the owned tree so the GUI cannot retain its lock.
                    subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
                    if child.poll() is None:
                        child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
                    break
            try:
                heartbeat.unlink(missing_ok=True)
            except OSError:
                pass
            # Normal exit, including an already-running instance, must stay closed.
            if child.returncode == 0 and not timed_out:
                return
            time.sleep(3)
    finally:
        guard.close()


if __name__ == "__main__":
    run()
