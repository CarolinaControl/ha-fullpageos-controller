"""End-to-end tests for the FullPageOS Controller integration."""

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fullpageos_controller.const import DOMAIN

BASE = "http://10.0.1.90:8765/api"
STATUS = {
    "agent_version": "1.0.0",
    "hostname": "homepage",
    "model": "Raspberry Pi 3 Model B Rev 1.2",
    "serial": "00000000abcd1234",
    "display_on": True,
    "url": "http://10.0.1.150:3000/?kiosk",
    "cpu_temperature": 48.3,
    "uptime": 3600.5,
}
INPUT = {CONF_HOST: "10.0.1.90", CONF_PORT: 8765, CONF_TOKEN: "x" * 32}


async def test_config_flow_success(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/status", json=STATUS)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "homepage"
    assert result["result"].unique_id == "00000000abcd1234"


async def test_config_flow_bad_token(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/status", status=401, json={"error": "unauthorized"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_config_flow_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/status", exc=TimeoutError())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_entities_and_actions(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/status", json=STATUS)
    aioclient_mock.post(f"{BASE}/refresh", json={"ok": True})
    aioclient_mock.post(f"{BASE}/reboot", json={"ok": True})
    aioclient_mock.post(f"{BASE}/display", json={"ok": True})

    entry = MockConfigEntry(domain=DOMAIN, data=INPUT, unique_id="00000000abcd1234")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ents = {e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert ents == {
        "button.homepage_reload_page",
        "button.homepage_restart",
        "switch.homepage_display",
        "sensor.homepage_cpu_temperature",
        "sensor.homepage_last_boot",
        "sensor.homepage_page_url",
    }, ents

    assert hass.states.get("switch.homepage_display").state == "on"
    assert hass.states.get("sensor.homepage_cpu_temperature").state == "48.3"
    assert hass.states.get("sensor.homepage_page_url").state == STATUS["url"]

    await hass.services.async_call("button", "press", {"entity_id": "button.homepage_reload_page"}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": "button.homepage_restart"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.homepage_display"}, blocking=True)

    calls = [(m, str(u), d) for m, u, d, *_ in aioclient_mock.mock_calls]
    assert ("POST", f"{BASE}/refresh", None) in calls
    assert ("POST", f"{BASE}/reboot", None) in calls
    assert ("POST", f"{BASE}/display", {"on": False}) in calls

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_auth_failure_starts_reauth(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/status", status=401, json={"error": "unauthorized"})
    entry = MockConfigEntry(domain=DOMAIN, data=INPUT, unique_id="x")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)
