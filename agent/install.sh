#!/usr/bin/env bash
# FullPageOS kiosk agent installer
#
# Run on the Pi as the user that owns the kiosk (the FullPageOS login user):
#   curl -fsSL https://raw.githubusercontent.com/carolinacontrol/ha-fullpageos-controller/main/agent/install.sh | bash
#
# Re-running is safe: it upgrades the agent and keeps the existing token.
# Uninstall:  bash install.sh uninstall
set -euo pipefail

REPO_RAW="${REPO_RAW:-https://raw.githubusercontent.com/carolinacontrol/ha-fullpageos-controller/main}"
PORT="${KIOSK_AGENT_PORT:-8765}"
if [[ "$(id -u)" -eq 0 && -z "${KIOSK_USER:-}" ]]; then
  echo "Run this as the kiosk user (not root/sudo), or set KIOSK_USER=<user>." >&2
  exit 1
fi
KIOSK_USER="${KIOSK_USER:-$(id -un)}"
KIOSK_HOME="$(getent passwd "$KIOSK_USER" | cut -d: -f6)"

INSTALL_DIR=/opt/fullpageos-kiosk-agent
ENV_FILE=/etc/fullpageos-kiosk-agent.env
SERVICE_FILE=/etc/systemd/system/fullpageos-kiosk-agent.service
SUDOERS_FILE=/etc/sudoers.d/fullpageos-kiosk-agent

bold() { printf '\033[1m%s\033[0m\n' "$*"; }

if [[ "${1:-}" == "uninstall" ]]; then
  sudo systemctl disable --now fullpageos-kiosk-agent 2>/dev/null || true
  sudo rm -f "$SERVICE_FILE" "$SUDOERS_FILE" "$ENV_FILE"
  sudo rm -rf "$INSTALL_DIR"
  sudo systemctl daemon-reload
  bold "FullPageOS kiosk agent removed."
  exit 0
fi

bold "Installing dependencies (xdotool, xset)…"
sudo apt-get update -qq
sudo apt-get install -y -qq xdotool x11-xserver-utils python3 curl >/dev/null

bold "Installing agent to $INSTALL_DIR…"
sudo mkdir -p "$INSTALL_DIR"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/kiosk_agent.py" ]]; then
  sudo install -m 0755 "$SCRIPT_DIR/kiosk_agent.py" "$INSTALL_DIR/kiosk_agent.py"
else
  curl -fsSL "$REPO_RAW/agent/kiosk_agent.py" | sudo tee "$INSTALL_DIR/kiosk_agent.py" >/dev/null
  sudo chmod 0755 "$INSTALL_DIR/kiosk_agent.py"
fi

# Keep an existing token so Home Assistant doesn't need reconfiguring.
TOKEN=""
if sudo test -f "$ENV_FILE"; then
  TOKEN="$(sudo grep -E '^KIOSK_AGENT_TOKEN=' "$ENV_FILE" | cut -d= -f2- || true)"
fi
if [[ -z "$TOKEN" ]]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
fi

bold "Writing $ENV_FILE…"
sudo tee "$ENV_FILE" >/dev/null <<EOF
KIOSK_AGENT_TOKEN=$TOKEN
KIOSK_AGENT_PORT=$PORT
DISPLAY=:0
XAUTHORITY=$KIOSK_HOME/.Xauthority
EOF
sudo chown root:"$KIOSK_USER" "$ENV_FILE"
sudo chmod 0640 "$ENV_FILE"

bold "Allowing $KIOSK_USER to reboot without a password (reboot only)…"
echo "$KIOSK_USER ALL=(root) NOPASSWD: /sbin/reboot" | sudo tee "$SUDOERS_FILE.tmp" >/dev/null
sudo chmod 0440 "$SUDOERS_FILE.tmp"
if sudo visudo -cf "$SUDOERS_FILE.tmp" >/dev/null; then
  sudo mv "$SUDOERS_FILE.tmp" "$SUDOERS_FILE"
else
  sudo rm -f "$SUDOERS_FILE.tmp"
  echo "sudoers validation failed; reboot button will not work" >&2
fi

bold "Creating systemd service…"
sudo tee "$SERVICE_FILE" >/dev/null <<EOF
[Unit]
Description=FullPageOS kiosk agent (Home Assistant control)
After=network-online.target graphical.target
Wants=network-online.target

[Service]
Type=simple
User=$KIOSK_USER
EnvironmentFile=$ENV_FILE
ExecStart=/usr/bin/python3 $INSTALL_DIR/kiosk_agent.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now fullpageos-kiosk-agent
sudo systemctl restart fullpageos-kiosk-agent
sleep 2

IP="$(hostname -I | awk '{print $1}')"
if curl -fsS -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:$PORT/api/status" >/dev/null; then
  bold "✔ Agent is running."
else
  echo "⚠ Agent did not answer yet. Check: journalctl -u fullpageos-kiosk-agent -n 50" >&2
fi

cat <<EOF

────────────────────────────────────────────────────────
 Add this kiosk in Home Assistant:
   Settings → Devices & services → Add integration → FullPageOS Controller

   Host:  $IP
   Port:  $PORT
   Token: $TOKEN
────────────────────────────────────────────────────────
 Show the token again later:
   sudo grep TOKEN $ENV_FILE
EOF
