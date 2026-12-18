"""Data update coordinator for FullPageOS Controller."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KioskApi, KioskAuthError, KioskError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type KioskConfigEntry = ConfigEntry["KioskCoordinator"]


class KioskCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the kiosk agent for status."""

    config_entry: KioskConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: KioskConfigEntry, api: KioskApi
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.get_status()
        except KioskAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KioskError as err:
            raise UpdateFailed(str(err)) from err
