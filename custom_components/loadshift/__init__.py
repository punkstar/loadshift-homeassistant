"""LoadShift: fills Home Assistant's Energy dashboard from a LoadShift home."""

from __future__ import annotations

from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .api import LoadShiftClient
from .const import STATISTICS_INTERVAL
from .coordinator import LoadShiftConfigEntry, LoadShiftCoordinator
from .statistics import StatisticsSync

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: LoadShiftConfigEntry) -> bool:
    """Start polling, and keep the Energy dashboard's statistics up to date."""
    client = LoadShiftClient(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = LoadShiftCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    sync = StatisticsSync(hass, client, coordinator.plant_id, entry.title)

    async def _sync(_now=None) -> None:
        try:
            await sync.async_sync()
        except Exception:  # noqa: BLE001 - a failed sync is retried next hour
            coordinator.logger.exception("Couldn't sync LoadShift statistics; trying again in an hour")

    entry.async_create_background_task(hass, _sync(), "loadshift statistics backfill")
    entry.async_on_unload(async_track_time_interval(hass, _sync, STATISTICS_INTERVAL))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LoadShiftConfigEntry) -> bool:
    """Stop polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
