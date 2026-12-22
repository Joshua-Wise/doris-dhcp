"""Doris tray helper.

Sits in the notification area, polls the local agent, and offers quick
actions: Sync Now, Open Portal, and Start/Stop/Restart of the Windows
service. Installed to run elevated via a logon Scheduled Task so service
control works without per-click UAC prompts; when launched unelevated it
falls back to a UAC prompt per service action, and to health-only polling
if the ProgramData .env (which holds the API key) is unreadable.
"""

import ctypes
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import requests
from PIL import Image, ImageDraw

import pystray

SERVICE_NAME = "DorisAgent"
HEALTH_INTERVAL = 10  # seconds
SYNC_STATUS_INTERVAL = 30  # seconds

# Without this flag every console child (sc, powershell) flashes a visible
# window, since the tray itself is a windowed app with no console to inherit.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- config

def _config_dir() -> Path:
    override = os.environ.get("DORIS_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        program_data = os.environ.get("ProgramData", r"C:\ProgramData")
        candidate = Path(program_data) / "Doris"
        if candidate.is_dir():
            return candidate
    return Path.cwd()


def _load_env(path: Path) -> dict:
    """Minimal KEY=VALUE .env parser (DORIS_ prefix stripped)."""
    values = {}
    try:
        # utf-8-sig tolerates the BOM that Notepad adds when editing .env
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().upper()
            if key.startswith("DORIS_"):
                values[key[len("DORIS_"):]] = value.strip().strip("'\"")
    except OSError:
        pass
    return values


_env = _load_env(_config_dir() / ".env")
PORT = int(_env.get("PORT") or 8080)
API_KEY = _env.get("API_KEY", "")
PORTAL_URL = _env.get("PORTAL_URL") or f"http://localhost:{PORT}/docs"
BASE_URL = f"http://127.0.0.1:{PORT}"


# ------------------------------------------------------- windows helpers

def _is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _ensure_single_instance() -> None:
    if sys.platform != "win32":
        return
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\DorisTray")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        sys.exit(0)


def _service_state() -> str:
    """RUNNING / STOPPED / START_PENDING / ... / UNKNOWN."""
    if sys.platform != "win32":
        return "UNKNOWN"
    try:
        out = subprocess.run(
            ["sc", "query", SERVICE_NAME],
            capture_output=True, text=True, timeout=10,
            creationflags=_NO_WINDOW,
        ).stdout
        for line in out.splitlines():
            if "STATE" in line:
                return line.split()[-1]
    except Exception:
        pass
    return "UNKNOWN"


def _service_control(action: str) -> None:
    """action: start | stop | restart."""
    if sys.platform != "win32":
        return
    script = f"{action.capitalize()}-Service -Name {SERVICE_NAME}"
    if _is_admin():
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=60, creationflags=_NO_WINDOW,
        )
    else:
        # One UAC prompt per action when running unelevated
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "powershell.exe",
            f"-NoProfile -WindowStyle Hidden -Command {script}", None, 0,
        )


# -------------------------------------------------------------- polling

class AgentState:
    def __init__(self):
        self.lock = threading.Lock()
        self.reachable = False
        self.status = ""          # "ok" / "degraded" from /health
        self.last_sync = None     # ISO string from /sync/status
        self.syncing = False
        self.message = "Starting..."

    def summary(self) -> str:
        with self.lock:
            return self.message

    def color(self) -> str:
        with self.lock:
            if not self.reachable:
                return "gray"
            return "green" if self.status == "ok" else "red"


state = AgentState()


def _headers() -> dict:
    return {"X-API-Key": API_KEY} if API_KEY else {}


def _format_sync(iso: str) -> str:
    try:
        from datetime import datetime
        return datetime.fromisoformat(iso).strftime("%H:%M")
    except Exception:
        return iso or "never"


def _poll_once(check_sync: bool) -> None:
    try:
        health = requests.get(f"{BASE_URL}/health", timeout=5).json()
        with state.lock:
            state.reachable = True
            state.status = health.get("status", "")
    except requests.RequestException:
        svc = _service_state()
        with state.lock:
            state.reachable = False
            if svc == "STOPPED":
                state.message = "Doris — service stopped"
            elif svc in ("START_PENDING", "RUNNING"):
                state.message = "Doris — agent starting..."
            else:
                state.message = "Doris — agent unreachable"
        return

    if check_sync:
        try:
            sync = requests.get(
                f"{BASE_URL}/sync/status", headers=_headers(), timeout=5
            ).json()
            with state.lock:
                state.last_sync = sync.get("last_sync")
                state.syncing = bool(sync.get("syncing"))
        except (requests.RequestException, ValueError):
            pass

    with state.lock:
        label = "healthy" if state.status == "ok" else "degraded"
        if state.syncing:
            state.message = f"Doris — {label}, syncing..."
        elif state.last_sync:
            state.message = f"Doris — {label}, last sync {_format_sync(state.last_sync)}"
        else:
            state.message = f"Doris — {label}"


def _poll_loop(icon: pystray.Icon, stop: threading.Event) -> None:
    ticks = 0
    while not stop.is_set():
        _poll_once(check_sync=(ticks % SYNC_STATUS_INTERVAL == 0))
        icon.icon = _draw_icon(state.color())
        icon.title = state.summary()
        ticks += HEALTH_INTERVAL
        stop.wait(HEALTH_INTERVAL)


# ------------------------------------------------------------------ ui

_COLORS = {"green": "#22c55e", "red": "#ef4444", "gray": "#94a3b8"}


def _draw_icon(color: str) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=_COLORS.get(color, "#94a3b8"))
    return img


def _sync_now(icon, item):
    def run():
        try:
            requests.post(f"{BASE_URL}/sync", headers=_headers(), timeout=120)
        except requests.RequestException:
            pass
        _poll_once(check_sync=True)
        icon.icon = _draw_icon(state.color())
        icon.title = state.summary()
    threading.Thread(target=run, daemon=True).start()


def _open_portal(icon, item):
    webbrowser.open(PORTAL_URL)


def _edit_config(icon, item):
    """Open the .env in Notepad; use Restart Service after saving."""
    env_path = str(_config_dir() / ".env")
    if sys.platform != "win32":
        webbrowser.open(env_path)
        return
    if _is_admin():
        subprocess.Popen(["notepad.exe", env_path])
    else:
        # The config dir is ACL'd to admins; elevate so saving works
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "notepad.exe", env_path, None, 1
        )


def _svc_action(action):
    def handler(icon, item):
        threading.Thread(
            target=_service_control, args=(action,), daemon=True
        ).start()
    return handler


def main():
    _ensure_single_instance()

    menu = pystray.Menu(
        pystray.MenuItem(lambda item: state.summary(), None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sync Now", _sync_now),
        pystray.MenuItem("Open Portal", _open_portal),
        pystray.MenuItem("Edit Config", _edit_config),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Start Service", _svc_action("start")),
        pystray.MenuItem("Stop Service", _svc_action("stop")),
        pystray.MenuItem("Restart Service", _svc_action("restart")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit", lambda icon, item: icon.stop()),
    )
    icon = pystray.Icon("Doris", _draw_icon("gray"), "Doris", menu)

    stop = threading.Event()
    threading.Thread(target=_poll_loop, args=(icon, stop), daemon=True).start()
    try:
        icon.run()
    finally:
        stop.set()


if __name__ == "__main__":
    main()
