"""Async client for the FullPageOS kiosk agent."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp


class KioskError(Exception):
    """Base error."""


class KioskConnectionError(KioskError):
    """The agent could not be reached."""


class KioskAuthError(KioskError):
    """The token was rejected."""


class KioskApi:
    """Talk to one kiosk agent."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        token: str,
        timeout: float = 10,
    ) -> None:
        self._session = session
        self._base = f"http://{host}:{port}/api"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def _request(
        self, method: str, path: str, json: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        try:
            async with self._session.request(
                method,
                f"{self._base}{path}",
                headers=self._headers,
                json=json,
                timeout=self._timeout,
            ) as resp:
                if resp.status == 401:
                    raise KioskAuthError("Invalid token")
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    raise KioskError(
                        (data or {}).get("error") or f"HTTP {resp.status}"
                    )
                return data or {}
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise KioskConnectionError(str(err) or "Cannot connect") from err
        except ValueError as err:  # invalid JSON
            raise KioskError("Unexpected response from agent") from err

    async def get_status(self) -> dict[str, Any]:
        """Return the agent status payload."""
        return await self._request("GET", "/status")

    async def refresh(self) -> None:
        """Reload the kiosk page."""
        await self._request("POST", "/refresh")

    async def set_display(self, on: bool) -> None:
        """Turn the display on or off."""
        await self._request("POST", "/display", {"on": on})

    async def reboot(self) -> None:
        """Reboot the Pi."""
        await self._request("POST", "/reboot")
