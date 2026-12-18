"""Base entity for FullPageOS Controller."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import KioskCoordinator


class KioskEntity(CoordinatorEntity[KioskCoordinator]):
    """Common device info and unique ids."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KioskCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        data = coordinator.data or {}
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            name=data.get("hostname") or entry.title,
            manufacturer=MANUFACTURER,
            model=data.get("model") or "Kiosk",
            sw_version=data.get("agent_version"),
            serial_number=data.get("serial"),
        )
