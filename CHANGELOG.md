# Changelog

## 1.0.1 – 2026-12-24

### Fixed
- **The agent could fail to start after the Pi rebooted.** The systemd service was
  ordered `After=graphical.target` but installed under `multi-user.target`, which comes
  first. systemd treats that as an ordering cycle and can drop the service at boot.
  Home Assistant then shows "Cannot connect to host … :8765" until the agent is started by hand.

### If you installed 1.0.0
Re-run the installer on the Pi. It keeps your token, so Home Assistant needs no changes:

```bash
curl -fsSL https://raw.githubusercontent.com/carolinacontrol/ha-fullpageos-controller/main/agent/install.sh | bash
```

Or fix the service in place:

```bash
sudo sed -i 's/^After=network-online.target graphical.target/After=network-online.target/' /etc/systemd/system/fullpageos-kiosk-agent.service
sudo systemctl daemon-reload
sudo systemctl enable --now fullpageos-kiosk-agent
```

## 1.0.0 – 2026-12-17

- First release: reload page, display on/off, restart, CPU temperature, last boot and page URL.
