"""Buttons: reload page and reboot."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import KioskApi, KioskError
from .coordinator import KioskConfigEntry
from .entity import KioskEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class KioskButtonDescription(ButtonEntityDescription):
    """Describes a kiosk button."""

    press_fn: Callable[[KioskApi], Awaitable[None]]


BUTTONS: tuple[KioskButtonDescription, ...] = (
    KioskButtonDescription(
        key="refresh",
        translation_key="refresh",
        press_fn=lambda api: api.refresh(),
    ),
    KioskButtonDescription(
        key="reboot",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda api: api.reboot(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KioskConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up buttons."""
    coordinator = entry.runtime_data
    async_add_entities(KioskButton(coordinator, desc) for desc in BUTTONS)


class KioskButton(KioskEntity, ButtonEntity):
    """A kiosk action button."""

    entity_description: KioskButtonDescription

    def __init__(self, coordinator, description: KioskButtonDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        try:
            await self.entity_description.press_fn(self.coordinator.api)
        except KioskError as err:
            raise HomeAssistantError(f"Kiosk command failed: {err}") from err
