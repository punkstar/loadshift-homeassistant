"""Writes LoadShift's hourly readings into Home Assistant's long-term statistics.

The Energy dashboard reads statistics, not states. LoadShift's readings reach
it 10 to 20 minutes late and are sometimes corrected, so a sensor's state
would be booked to the wrong hour. Instead these are external statistics
(`loadshift:...`) that carry their own hours (intent HA-2): backfilled from
the first reading, then the last 48 hours rewritten every hour, each running
total carried on from the hour before (intent HA-8).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import LoadShiftClient
from .const import DOMAIN, MAX_REQUEST, REWRITE_WINDOW

_LOGGER = logging.getLogger(__name__)

HOUR = timedelta(hours=1)
# How far back to look for the running total before the rewrite window.
SUM_LOOKBACK = timedelta(days=30)


@dataclass(frozen=True)
class Series:
    """One statistic: its key in LoadShift's answer, and how to describe it."""

    key: str
    suffix: str
    name: str
    unit: str
    unit_class: str | None


# No home use: Home Assistant works it out (intent HA-6).
SERIES = (
    Series("grid_import_kwh", "grid_import", "grid import", UnitOfEnergy.KILO_WATT_HOUR, "energy"),
    Series("grid_export_kwh", "grid_export", "grid export", UnitOfEnergy.KILO_WATT_HOUR, "energy"),
    Series("solar_kwh", "solar_production", "solar production", UnitOfEnergy.KILO_WATT_HOUR, "energy"),
    Series("battery_charge_kwh", "battery_charge", "battery charge", UnitOfEnergy.KILO_WATT_HOUR, "energy"),
    Series("battery_discharge_kwh", "battery_discharge", "battery discharge", UnitOfEnergy.KILO_WATT_HOUR, "energy"),
    Series("import_cost", "import_cost", "import cost", "GBP", None),
    Series("export_earnings", "export_earnings", "export earnings", "GBP", None),
    Series("standing_charge", "standing_charge", "standing charge", "GBP", None),
)


def statistic_id(plant_id: int, series: Series) -> str:
    """The statistic's id, such as loadshift:plant_1_grid_import."""
    return f"{DOMAIN}:plant_{plant_id}_{series.suffix}"


def floor_hour(time: datetime) -> datetime:
    """The start of the UTC hour +time+ falls in."""
    return dt_util.as_utc(time).replace(minute=0, second=0, microsecond=0)


class StatisticsSync:
    """Keeps one plant's statistics in step with LoadShift."""

    def __init__(self, hass: HomeAssistant, client: LoadShiftClient, plant_id: int, plant_name: str) -> None:
        self.hass = hass
        self.client = client
        self.plant_id = plant_id
        self.plant_name = plant_name
        self._lock = asyncio.Lock()

    async def async_sync(self, now: datetime | None = None) -> None:
        """Backfill on the first run; otherwise rewrite the recent hours."""
        async with self._lock:
            await self._sync(now or dt_util.utcnow())

    async def _sync(self, now: datetime) -> None:
        end = floor_hour(now) + HOUR
        rewrite_from = end - HOUR - REWRITE_WINDOW
        first = await self._fetch(rewrite_from, end)
        hours = first["hours"]

        last = await self._last_hour()
        if last is None:
            # First run: page back to the first reading.
            history_starts_at = first.get("history_starts_at")
            start = floor_hour(dt_util.parse_datetime(history_starts_at)) if history_starts_at else rewrite_from
            if start < rewrite_from:
                hours = await self._fetch_hours(start, rewrite_from) + hours
            else:
                start = rewrite_from
        else:
            # Home Assistant was off for longer than the window: fill the gap too.
            start = min(rewrite_from, last + HOUR)
            if start < rewrite_from:
                hours = await self._fetch_hours(start, rewrite_from) + hours

        sums = await self._sums_before(start) if last is not None else {}
        self._write(hours, sums)
        _LOGGER.debug("Wrote %s hours of LoadShift statistics from %s", len(hours), start)

    async def _fetch_hours(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        hours: list[dict[str, Any]] = []
        while start < end:
            page_end = min(start + MAX_REQUEST, end)
            hours.extend((await self._fetch(start, page_end))["hours"])
            start = page_end
        return hours

    async def _fetch(self, start: datetime, end: datetime) -> dict[str, Any]:
        return await self.client.energy_statistics(self.plant_id, start, end)

    async def _last_hour(self) -> datetime | None:
        """The start of the latest hour already written, if any."""
        statistic = statistic_id(self.plant_id, SERIES[0])
        result = await get_instance(self.hass).async_add_executor_job(
            get_last_statistics, self.hass, 1, statistic, True, {"sum"}
        )
        rows = result.get(statistic)
        return dt_util.utc_from_timestamp(rows[0]["start"]) if rows else None

    async def _sums_before(self, start: datetime) -> dict[str, float]:
        """Each statistic's running total at the end of the hour before +start+."""
        ids = {statistic_id(self.plant_id, series) for series in SERIES}
        result = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start - SUM_LOOKBACK, start, ids, "hour", None, {"sum"}
        )
        return {statistic: rows[-1]["sum"] or 0.0 for statistic, rows in result.items() if rows}

    def _write(self, hours: list[dict[str, Any]], sums: dict[str, float]) -> None:
        for series in SERIES:
            statistic = statistic_id(self.plant_id, series)
            total = sums.get(statistic, 0.0)
            data: list[StatisticData] = []
            for hour in hours:
                total += hour.get(series.key) or 0.0
                data.append(StatisticData(start=dt_util.parse_datetime(hour["starts_at"]), state=total, sum=total))

            metadata = StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=f"{self.plant_name} {series.name}",
                source=DOMAIN,
                statistic_id=statistic,
                unit_class=series.unit_class,
                unit_of_measurement=series.unit,
            )
            async_add_external_statistics(self.hass, metadata, data)
