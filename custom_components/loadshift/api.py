"""A small client for LoadShift's API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import aiohttp


class LoadShiftError(Exception):
    """LoadShift couldn't be reached or answered with an error."""


class LoadShiftAuthError(LoadShiftError):
    """LoadShift refused the token: it's wrong or has been revoked."""


class LoadShiftClient:
    """Reads one plant from LoadShift with a Home Assistant token."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._token = token

    async def plants(self) -> list[dict[str, Any]]:
        """The plants this token can read (one)."""
        return (await self._get("/api/v1/plants"))["plants"]

    async def overview(self, plant_id: int) -> dict[str, Any]:
        """What the battery is doing now, prices and today's totals."""
        return await self._get(f"/api/v1/plants/{plant_id}")

    async def schedule(self, plant_id: int) -> dict[str, Any]:
        """The plan, half hour by half hour, with expected solar."""
        return await self._get(f"/api/v1/plants/{plant_id}/schedule")

    async def live_power(self, plant_id: int) -> dict[str, Any]:
        """The latest power readings, in watts."""
        return await self._get(f"/api/v1/plants/{plant_id}/live_power")

    async def energy_statistics(self, plant_id: int, start: datetime, end: datetime) -> dict[str, Any]:
        """Hourly energy and cost between two times, at most 31 days apart."""
        return await self._get(
            f"/api/v1/plants/{plant_id}/energy_statistics",
            {"start": start.isoformat(), "end": end.isoformat()},
        )

    async def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        try:
            async with self._session.get(
                f"{self._url}{path}",
                params=params,
                headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
                timeout=aiohttp.ClientTimeout(total=60),
            ) as response:
                if response.status == 401:
                    raise LoadShiftAuthError("LoadShift refused the token")
                if response.status >= 400:
                    raise LoadShiftError(f"LoadShift answered {response.status} for {path}")
                return await response.json()
        except (aiohttp.ClientError, TimeoutError) as error:
            raise LoadShiftError(f"Couldn't reach LoadShift: {error}") from error
