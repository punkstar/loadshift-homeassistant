"""Diagnostics for a LoadShift home, with the token taken out."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import LoadShiftConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: LoadShiftConfigEntry) -> dict[str, Any]:
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_TOKEN}),
        "data": asdict(entry.runtime_data.data) if entry.runtime_data.data else None,
    }
