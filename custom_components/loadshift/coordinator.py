"""Polls LoadShift for the live sensors and the solar forecast."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LoadShiftAuthError, LoadShiftClient, LoadShiftError
from .const import CONF_PLANT_ID, DOMAIN, LIVE_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass
class LiveData:
    """One poll of LoadShift."""

    overview: dict[str, Any]
    power: dict[str, Any]
    schedule: dict[str, Any]


type LoadShiftConfigEntry = ConfigEntry[LoadShiftCoordinator]


class LoadShiftCoordinator(DataUpdateCoordinator[LiveData]):
    """Fetches the overview, live power and plan every 5 minutes (intent HA-10)."""

    config_entry: LoadShiftConfigEntry

    def __init__(self, hass: HomeAssistant, entry: LoadShiftConfigEntry, client: LoadShiftClient) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=LIVE_INTERVAL)
        self.client = client
        self.plant_id: int = entry.data[CONF_PLANT_ID]

    async def _async_update_data(self) -> LiveData:
        try:
            return LiveData(
                overview=await self.client.overview(self.plant_id),
                power=await self.client.live_power(self.plant_id),
                schedule=await self.client.schedule(self.plant_id),
            )
        except LoadShiftAuthError as error:
            raise ConfigEntryAuthFailed(str(error)) from error
        except LoadShiftError as error:
            raise UpdateFailed(str(error)) from error
