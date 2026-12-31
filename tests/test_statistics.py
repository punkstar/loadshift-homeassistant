"""Statistics for the Energy dashboard: backfill, then rewrite the recent hours."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import list_statistic_ids, statistics_during_period
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.loadshift.statistics import SERIES, StatisticsSync

PLANT_ID = 7
HOUR = timedelta(hours=1)


class FakeLoadShift:
    """Answers energy_statistics from per-hour grid imports (kWh), like the API."""

    def __init__(self, imports: dict[datetime, float], history_starts_at: datetime) -> None:
        self.imports = imports
        self.history_starts_at = history_starts_at
        self.requests: list[tuple[datetime, datetime]] = []

    async def energy_statistics(self, plant_id: int, start: datetime, end: datetime) -> dict[str, Any]:
        assert end - start <= timedelta(days=31)
        self.requests.append((start, end))
        hours = []
        hour = start
        while hour < end:
            kwh = self.imports.get(hour, 0.0)
            hours.append(
                {
                    "starts_at": hour.isoformat(),
                    "grid_import_kwh": kwh,
                    "grid_export_kwh": 0.0,
                    "solar_kwh": 0.0,
                    "battery_charge_kwh": 0.0,
                    "battery_discharge_kwh": 0.0,
                    "import_cost": round(kwh * 0.2, 5),
                    "export_earnings": 0.0,
                    "standing_charge": 0.5 if hour.hour == 0 else 0.0,
                }
            )
            hour += HOUR
        return {"history_starts_at": self.history_starts_at.isoformat(), "hours": hours}


async def _sums(hass: HomeAssistant, statistic: str, start: datetime, end: datetime) -> dict[datetime, float]:
    result = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, start, end, {statistic}, "hour", None, {"sum"}
    )
    return {datetime.fromtimestamp(row["start"], UTC): row["sum"] for row in result.get(statistic, [])}


# intent: HA-8, HA-2
async def test_first_sync_backfills_from_the_first_reading_a_month_at_a_time(hass: HomeAssistant) -> None:
    now = datetime(2026, 6, 10, 12, 20, tzinfo=UTC)
    first = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
    api = FakeLoadShift({first: 1.0, first + HOUR: 2.0, datetime(2026, 6, 10, 11, tzinfo=UTC): 0.5}, first)

    await StatisticsSync(hass, api, PLANT_ID, "Test House").async_sync(now)
    await async_wait_recording_done(hass)

    assert all(end - start <= timedelta(days=31) for start, end in api.requests)
    sums = await _sums(hass, "loadshift:plant_7_grid_import", first, now + HOUR)
    assert sums[first] == 1.0
    assert sums[first + HOUR] == 3.0
    assert sums[datetime(2026, 6, 10, 11, tzinfo=UTC)] == 3.5
    assert max(sums) == datetime(2026, 6, 10, 12, tzinfo=UTC)


# intent: HA-8
async def test_later_syncs_rewrite_the_last_two_days_and_carry_the_total_on(hass: HomeAssistant) -> None:
    now = datetime(2026, 6, 10, 12, 20, tzinfo=UTC)
    first = datetime(2026, 6, 1, 0, 0, tzinfo=UTC)
    late_hour = datetime(2026, 6, 10, 10, tzinfo=UTC)
    api = FakeLoadShift({first: 4.0, late_hour: 1.0}, first)
    sync = StatisticsSync(hass, api, PLANT_ID, "Test House")
    await sync.async_sync(now)
    await async_wait_recording_done(hass)

    # A reading for 10:00 arrived late, and 11:00 has some now too.
    api.imports[late_hour] = 1.5
    api.imports[late_hour + HOUR] = 2.0
    api.requests.clear()
    await sync.async_sync(now + HOUR)
    await async_wait_recording_done(hass)

    assert api.requests == [(datetime(2026, 6, 8, 13, tzinfo=UTC), datetime(2026, 6, 10, 14, tzinfo=UTC))]
    sums = await _sums(hass, "loadshift:plant_7_grid_import", first, now + 2 * HOUR)
    assert sums[first] == 4.0
    assert sums[late_hour] == 5.5
    assert sums[late_hour + HOUR] == 7.5
    assert sums[datetime(2026, 6, 10, 13, tzinfo=UTC)] == 7.5


# intent: HA-3, HA-4, HA-6
async def test_writes_energy_in_kwh_and_costs_in_pounds_without_home_use(hass: HomeAssistant) -> None:
    now = datetime(2026, 6, 10, 12, 20, tzinfo=UTC)
    api = FakeLoadShift({datetime(2026, 6, 10, 1, tzinfo=UTC): 2.0}, now - timedelta(days=1))

    await StatisticsSync(hass, api, PLANT_ID, "Test House").async_sync(now)
    await async_wait_recording_done(hass)

    statistics = {
        statistic["statistic_id"]: statistic
        for statistic in await get_instance(hass).async_add_executor_job(list_statistic_ids, hass)
    }
    assert statistics["loadshift:plant_7_grid_import"]["statistics_unit_of_measurement"] == "kWh"
    assert statistics["loadshift:plant_7_grid_import"]["unit_class"] == "energy"
    assert statistics["loadshift:plant_7_import_cost"]["statistics_unit_of_measurement"] == "GBP"
    assert statistics["loadshift:plant_7_standing_charge"]["name"] == "Test House standing charge"
    assert not any("consumption" in statistic or "home" in statistic for statistic in statistics)
    assert len([s for s in statistics if s.startswith("loadshift:")]) == len(SERIES)

    costs = await _sums(hass, "loadshift:plant_7_import_cost", now - timedelta(days=1), now + HOUR)
    assert max(costs.values()) == 0.4
    standing = await _sums(hass, "loadshift:plant_7_standing_charge", now - timedelta(days=1), now + HOUR)
    midnight = datetime(2026, 6, 10, 0, tzinfo=UTC)
    assert standing[midnight] - standing[midnight - HOUR] == 0.5
    assert standing[midnight + HOUR] == standing[midnight]
