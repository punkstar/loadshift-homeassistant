"""LoadShift as a solar forecast on the Energy dashboard (intent HA-9)."""

from __future__ import annotations

from collections import defaultdict

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import LoadShiftCoordinator


async def async_get_solar_forecast(hass: HomeAssistant, config_entry_id: str) -> dict[str, dict[str, float]] | None:
    """The planner's expected solar, summed from half hours into hours."""
    entry = hass.config_entries.async_get_entry(config_entry_id)
    if (
        entry is None
        or entry.domain != DOMAIN
        or not isinstance(getattr(entry, "runtime_data", None), LoadShiftCoordinator)
    ):
        return None

    hours: dict[str, float] = defaultdict(float)
    for slot in entry.runtime_data.data.schedule.get("slots", []):
        starts_at = dt_util.parse_datetime(slot["starts_at"])
        if starts_at is None or slot.get("solar_wh") is None:
            continue
        hour = dt_util.as_utc(starts_at).replace(minute=0, second=0, microsecond=0)
        hours[hour.isoformat()] += slot["solar_wh"]

    return {"wh_hours": dict(hours)}
