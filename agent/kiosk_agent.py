#!/usr/bin/env python3
"""FullPageOS kiosk agent.

A tiny, dependency-free HTTP agent that runs on a FullPageOS (or any X11
Chromium kiosk) Raspberry Pi and lets Home Assistant:

  * reload the kiosk page
  * turn the display on / off
  * reboot the Pi
  * read basic status (display state, URL, CPU temperature, uptime, model)

Every request must carry ``Authorization: Bearer <token>``.

Configuration comes from environment variables (normally set in
``/etc/fullpageos-kiosk-agent.env`` by the installer):

  KIOSK_AGENT_TOKEN   required  shared secret
  KIOSK_AGENT_PORT    optional  default 8765
  KIOSK_AGENT_BIND    optional  default 0.0.0.0
  DISPLAY             optional  default :0
  XAUTHORITY          optional  default ~/.Xauthority
  FULLPAGEOS_TXT      optional  default /boot/firmware/fullpageos.txt
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import shutil
import socket
import subprocess
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.0.0"

LOG = logging.getLogger("kiosk_agent")

TOKEN = os.environ.get("KIOSK_AGENT_TOKEN", "")
PORT = int(os.environ.get("KIOSK_AGENT_PORT", "8765"))
BIND = os.environ.get("KIOSK_AGENT_BIND", "0.0.0.0")
FULLPAGEOS_TXT = Path(
    os.environ.get("FULLPAGEOS_TXT", "/boot/firmware/fullpageos.txt")
)
# Fall back to the pre-Bookworm location.
if not FULLPAGEOS_TXT.exists() and Path("/boot/fullpageos.txt").exists():
    FULLPAGEOS_TXT = Path("/boot/fullpageos.txt")

REFRESH_SCRIPT = Path.home() / "scripts" / "refresh"
REBOOT_CMD = ["sudo", "-n", "/sbin/reboot"]


def _x_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":0")
    env.setdefault("XAUTHORITY", str(Path.home() / ".Xauthority"))
    return env


def _run(cmd: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    LOG.debug("run: %s", " ".join(cmd))
    return subprocess.run(
        cmd,
        env=_x_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


# --------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------
def refresh_page() -> None:
    """Reload the Chromium kiosk page."""
    if REFRESH_SCRIPT.is_file() and os.access(REFRESH_SCRIPT, os.X_OK):
        result = _run([str(REFRESH_SCRIPT)])
    elif shutil.which("xdotool"):
        result = _run(
            [
                "xdotool",
                "search",
                "--onlyvisible",
                "--class",
                "chromium",
                "windowactivate",
                "--sync",
                "key",
                "--clearmodifiers",
                "F5",
            ]
        )
    else:
        raise RuntimeError("No refresh method found (install xdotool)")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "refresh failed")


def set_display(on: bool) -> None:
    """Turn the display on or off with X11 DPMS."""
    if on:
        cmds = [
            ["xset", "dpms", "force", "on"],
            ["xset", "s", "reset"],
            # Back to "never blank", which is how FullPageOS ships.
            ["xset", "-dpms"],
            ["xset", "s", "off"],
        ]
    else:
        cmds = [["xset", "+dpms"], ["xset", "dpms", "force", "off"]]
    for cmd in cmds:
        result = _run(cmd)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"{cmd[0]} failed")


def reboot() -> None:
    """Reboot after a short delay so the HTTP reply gets out first."""

    def _later() -> None:
        time.sleep(1.5)
        result = _run(REBOOT_CMD)
        if result.returncode != 0:
            LOG.error("reboot failed: %s", result.stderr.strip())

    threading.Thread(target=_later, daemon=True).start()


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------
def _display_on() -> bool | None:
    try:
        result = _run(["xset", "q"], timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith("Monitor is"):
            return line.endswith("On")
    # DPMS disabled entirely -> the screen is never blanked.
    if "DPMS is Disabled" in result.stdout:
        return True
    return None


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
    except OSError:
        return None


def _cpu_temp() -> float | None:
    raw = _read("/sys/class/thermal/thermal_zone0/temp")
    try:
        return round(int(raw) / 1000, 1) if raw else None
    except ValueError:
        return None


def _uptime() -> float | None:
    raw = _read("/proc/uptime")
    try:
        return float(raw.split()[0]) if raw else None
    except (ValueError, IndexError):
        return None


def _url() -> str | None:
    raw = _read(str(FULLPAGEOS_TXT))
    if not raw:
        return None
    for line in raw.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return None


def status() -> dict:
    return {
        "agent_version": VERSION,
        "hostname": socket.gethostname(),
        "model": _read("/proc/device-tree/model"),
        "serial": (_read("/proc/device-tree/serial-number") or None),
        "display_on": _display_on(),
        "url": _url(),
        "cpu_temperature": _cpu_temp(),
        "uptime": _uptime(),
    }


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = f"FullPageOSKioskAgent/{VERSION}"

    def log_message(self, fmt: str, *args) -> None:  # noqa: D401
        LOG.info("%s - %s", self.address_string(), fmt % args)

    # -- helpers -----------------------------------------------------------
    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[7:].strip(), TOKEN)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 4096:
            raise ValueError("body too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("body must be a JSON object")
        return data

    # -- routes ------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        if not self._authorized():
            self._send(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            return
        if self.path.rstrip("/") == "/api/status":
            self._send(HTTPStatus.OK, status())
        else:
            self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            self._send(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            return
        path = self.path.rstrip("/")
        try:
            body = self._body()
            if path == "/api/refresh":
                refresh_page()
            elif path == "/api/display":
                if "on" not in body or not isinstance(body["on"], bool):
                    self._send(
                        HTTPStatus.BAD_REQUEST, {"error": 'expected {"on": true|false}'}
                    )
                    return
                set_display(body["on"])
            elif path == "/api/reboot":
                reboot()
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
        except (ValueError, json.JSONDecodeError) as err:
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(err)})
            return
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as err:
            LOG.error("%s failed: %s", path, err)
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(err)})
            return
        self._send(HTTPStatus.OK, {"ok": True})


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("KIOSK_AGENT_LOG", "INFO"),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if len(TOKEN) < 16:
        raise SystemExit("KIOSK_AGENT_TOKEN must be set (16+ characters)")
    server = ThreadingHTTPServer((BIND, PORT), Handler)
    LOG.info("FullPageOS kiosk agent %s listening on %s:%s", VERSION, BIND, PORT)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
