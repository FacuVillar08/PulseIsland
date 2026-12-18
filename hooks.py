"""Install optional user hooks, preserving unrelated handlers."""
from pathlib import Path
import argparse
import json
import os
import shutil
import time
from bridge import EVENTS


def config_path(app):
    home = Path.home()
    if app == "codex":
        return Path(os.getenv("CODEX_HOME", home / ".codex")) / "hooks.json"
    if app == "claude":
        return Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude")) / "settings.json"
    return home / ".cursor/hooks.json"


def update(app, path, remove=False, preview=False):
    original = path.read_bytes() if path.exists() else b""
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    hooks = data.setdefault("hooks", {})
    cursor = app == "cursor"
    if cursor:
        data.setdefault("version", 1)
    script = Path(__file__).with_name("bridge.py").resolve().as_posix()
    if any(ch in script for ch in '$%!"\x60'):
        raise ValueError("Usá una carpeta sin caracteres especiales de shell")
    launcher = "py -3" if shutil.which("py") else "python"
    cmd = f'{launcher} -I -S "{script}" {app} --isla-hook-v1'
    for event in EVENTS[app].split():
        items = hooks.get(event, [])
        kept = []
        for entry in items:
            handlers = [entry] if cursor else entry.get("hooks", [])
            marker = f" {app} --isla-hook-v1"
            others = [h for h in handlers if not (
                h.get("command", "").endswith(marker) or
                marker + " --event=" in h.get("command", ""))]
            if len(handlers) == len(others):
                kept.append(entry)
            elif others:
                kept.append({**entry, "hooks": others})
        if not remove:
            handler = {"command": cmd + (f" --event={event}" if cursor else ""), "timeout": 3}
            kept.append(handler if cursor else {"hooks": [{"type": "command", **handler}]})
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    print(path, "->", "quitar Isla" if remove else cmd)
    if preview or (remove and not original):
        return
    if original and data == json.loads(original.decode("utf-8-sig")):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if original:
        shutil.copy2(path, path.with_suffix(f".isla-{time.time_ns()}.bak"))
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    tmp.replace(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["preview", "install", "remove"])
    cli.add_argument("apps", choices=list(EVENTS), nargs="+")
    args = cli.parse_args()
    for app in args.apps:
        update(app, config_path(app), args.action == "remove", args.action == "preview")

