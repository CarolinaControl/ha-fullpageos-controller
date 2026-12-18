"""Status sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import KioskConfigEntry
from .entity import KioskEntity

PARALLEL_UPDATES = 0


def _boot_time(data: dict[str, Any]) -> datetime | None:
    uptime = data.get("uptime")
    if uptime is None:
        return None
    # Round to the minute so the state doesn't change on every poll.
    boot = dt_util.utcnow() - timedelta(seconds=float(uptime))
    return boot.replace(second=0, microsecond=0)


@dataclass(frozen=True, kw_only=True)
class KioskSensorDescription(SensorEntityDescription):
    """Describes a kiosk sensor."""

    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[KioskSensorDescription, ...] = (
    KioskSensorDescription(
        key="cpu_temperature",
        translation_key="cpu_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.get("cpu_temperature"),
    ),
    KioskSensorDescription(
        key="last_boot",
        translation_key="last_boot",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_boot_time,
    ),
    KioskSensorDescription(
        key="url",
        translation_key="url",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: (d.get("url") or None) and d["url"][:255],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KioskConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data
    async_add_entities(KioskSensor(coordinator, desc) for desc in SENSORS)


class KioskSensor(KioskEntity, SensorEntity):
    """A kiosk status sensor."""

    entity_description: KioskSensorDescription

    def __init__(self, coordinator, description: KioskSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data or {})
