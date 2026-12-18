"""Display power switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import KioskError
from .coordinator import KioskConfigEntry, KioskCoordinator
from .entity import KioskEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KioskConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the display switch."""
    async_add_entities([KioskDisplaySwitch(entry.runtime_data)])


class KioskDisplaySwitch(KioskEntity, SwitchEntity):
    """Turn the kiosk screen on and off."""

    _attr_translation_key = "display"

    def __init__(self, coordinator: KioskCoordinator) -> None:
        super().__init__(coordinator, "display")

    @property
    def is_on(self) -> bool | None:
        return (self.coordinator.data or {}).get("display_on")

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.api.set_display(on)
        except KioskError as err:
            raise HomeAssistantError(f"Could not change display: {err}") from err
        # Reflect the change right away, then confirm with a poll.
        self.coordinator.data["display_on"] = on
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
