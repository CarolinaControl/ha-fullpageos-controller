"""Config flow for FullPageOS Controller."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import KioskApi, KioskAuthError, KioskConnectionError, KioskError
from .const import DEFAULT_PORT, DOMAIN

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
        vol.Required(CONF_TOKEN): str,
    }
)


class KioskConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    async def _validate(
        self, host: str, port: int, token: str
    ) -> tuple[dict[str, Any] | None, dict[str, str]]:
        api = KioskApi(async_get_clientsession(self.hass), host, port, token)
        try:
            return await api.get_status(), {}
        except KioskAuthError:
            return None, {"base": "invalid_auth"}
        except KioskConnectionError:
            return None, {"base": "cannot_connect"}
        except KioskError:
            return None, {"base": "unknown"}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            status, errors = await self._validate(host, user_input[CONF_PORT], token)
            if status is not None:
                unique = status.get("serial") or status.get("hostname") or host
                await self.async_set_unique_id(unique)
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]}
                )
                return self.async_create_entry(
                    title=status.get("hostname") or host,
                    data={
                        CONF_HOST: host,
                        CONF_PORT: user_input[CONF_PORT],
                        CONF_TOKEN: token,
                    },
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            status, errors = await self._validate(
                entry.data[CONF_HOST], entry.data[CONF_PORT], token
            )
            if status is not None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: token}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            description_placeholders={"host": entry.data[CONF_HOST]},
            errors=errors,
        )
