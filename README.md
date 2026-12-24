# FullPageOS Controller for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/carolinacontrol/ha-fullpageos-controller/actions/workflows/validate.yml/badge.svg)](https://github.com/carolinacontrol/ha-fullpageos-controller/actions/workflows/validate.yml)

Control a [FullPageOS](https://github.com/guysoft/FullPageOS) Raspberry Pi kiosk from Home Assistant:
reload the page, turn the screen on and off, and reboot it. You can also watch its temperature and uptime.

<p align="center"><img src="custom_components/fullpageos_controller/brand/icon@2x.png" width="160" alt="FullPageOS Controller icon"></p>

## What you get

| Entity | Type | What it does |
|---|---|---|
| **Reload page** | Button | Reloads the page in the kiosk browser (like pressing F5) |
| **Display** | Switch | Turns the screen on/off (X11 DPMS) |
| **Restart** | Button | Reboots the Pi |
| **CPU temperature** | Sensor | Pi CPU temperature |
| **Last boot** | Sensor | When the Pi last started |
| **Page URL** | Sensor | The URL set in `fullpageos.txt` |

## How it works

```
Home Assistant  ──HTTP + token──►  kiosk agent on the Pi  ──►  xdotool / xset / reboot
```

A tiny agent runs on the Pi. It is a single Python file using only the standard library, run as a systemd service.
Home Assistant polls it every 30 seconds and sends commands to it. Every request needs a secret token,
which the installer generates.

## 1. Install the agent on the Pi

SSH into the kiosk as its normal login user (not root) and run:

```bash
curl -fsSL https://raw.githubusercontent.com/carolinacontrol/ha-fullpageos-controller/main/agent/install.sh | bash
```

The installer:

- installs `xdotool` and `xset` if they're missing
- puts the agent in `/opt/fullpageos-kiosk-agent/` and starts the `fullpageos-kiosk-agent` service on port **8765**
- generates a token and saves it in `/etc/fullpageos-kiosk-agent.env` (readable only by root and the kiosk user)
- allows the kiosk user to run `/sbin/reboot` without a password, and nothing else

When it finishes it prints the **host, port and token** you need for Home Assistant.
To see the token again later, run `sudo grep TOKEN /etc/fullpageos-kiosk-agent.env`.

To use a different port, run the installer with `KIOSK_AGENT_PORT=9000` in front.
To remove the agent: `bash install.sh uninstall`.

## 2. Install the integration

### HACS (recommended)

1. In HACS, open **⋮ → Custom repositories**.
2. Add `https://github.com/carolinacontrol/ha-fullpageos-controller` with category **Integration**.
3. Search for **FullPageOS Controller**, download it, then restart Home Assistant.

### Manual

Copy `custom_components/fullpageos_controller` into your Home Assistant `config/custom_components/` folder, then restart.

## 3. Add your kiosk

**Settings → Devices & services → Add integration → FullPageOS Controller**. Enter the host, port and token from step 1.
To add more kiosks, repeat steps 1 and 3 for each Pi.

## Updating

The integration and the Pi agent are updated separately.

- **Integration:** update it in HACS, then restart Home Assistant.
- **Pi agent:** re-run the installer on the Pi. It upgrades the agent and keeps your
  existing token, so nothing changes in Home Assistant:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/carolinacontrol/ha-fullpageos-controller/main/agent/install.sh | bash
  ```

Check the installed agent version with
`curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8765/api/status` on the Pi.
See the [changelog](CHANGELOG.md) for what changed in each version.

## Automation examples

Screen off at night, on in the morning, and reload the page each morning:

```yaml
automation:
  - alias: Kiosk – screen off at night
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.homepage_display

  - alias: Kiosk – morning wake and reload
    triggers:
      - trigger: time
        at: "06:30:00"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.homepage_display
      - action: button.press
        target:
          entity_id: button.homepage_reload_page
```

Entity IDs follow the Pi's hostname. They are shown here for a Pi named `homepage`.

## Requirements

- FullPageOS, or any Raspberry Pi OS that runs Chromium in kiosk mode under **X11**
- Home Assistant **2025.2** or newer

**Wayland:** Recent Raspberry Pi OS desktop images run Wayland, where `xset` and `xdotool` don't work.
FullPageOS uses X11, so this isn't an issue there.

## API

You can call the agent directly, for example from scripts:

| Method | Path | Body | Purpose |
|---|---|---|---|
| GET | `/api/status` | – | JSON status |
| POST | `/api/refresh` | – | Reload the page |
| POST | `/api/display` | `{"on": true}` / `{"on": false}` | Screen power |
| POST | `/api/reboot` | – | Reboot |

```bash
curl -H "Authorization: Bearer $TOKEN" http://<pi-ip>:8765/api/status
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Failed to connect" | Check the service with `systemctl status fullpageos-kiosk-agent`. Also make sure port 8765 is reachable from Home Assistant. |
| "Invalid authentication" | Copy the token again with `sudo grep TOKEN /etc/fullpageos-kiosk-agent.env`. |
| Reload does nothing | Read the agent logs with `journalctl -u fullpageos-kiosk-agent -n 50`. Check that `DISPLAY=:0` and `XAUTHORITY` in the env file match your kiosk session. |
| Display switch does nothing | Some HDMI screens ignore DPMS standby. Try another input or check the monitor's power-saving setting. |
| Kiosk goes offline after the Pi reboots ("Cannot connect to host … :8765") | Fixed in 1.0.1. Re-run the installer, or see the [changelog](CHANGELOG.md) for a two-line fix. Then check the agent with `systemctl is-active fullpageos-kiosk-agent`. |
| Restart does nothing | Check the reboot permission with `sudo -l -U <kiosk-user>`. It should list `/sbin/reboot`. |

## Security

- The agent speaks plain HTTP on your LAN, protected by the token. Don't expose port 8765 to the internet.
- The token is compared in constant time, request bodies are capped at 4 KB, and the only root permission is `/sbin/reboot`.

## Development

```bash
pip install pytest-homeassistant-custom-component
pytest -q
```

## License

[MIT](LICENSE)
