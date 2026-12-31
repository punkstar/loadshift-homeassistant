"""Shared fixtures: a LoadShift home answering like the real API."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.const import CONF_TOKEN, CONF_URL
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.loadshift.const import CONF_PLANT_ID, DOMAIN

URL = "https://loadshift.test"
TOKEN = "lsha_test"
PLANT_ID = 7


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Load custom_components/loadshift in every test, with a recorder (it depends on one)."""
    yield


def overview() -> dict[str, Any]:
    return {
        "id": PLANT_ID,
        "name": "Test House",
        "battery_capacity_wh": 10368.0,
        "now": {
            "work_mode": "export",
            "work_mode_until": "2026-06-10T18:00:00Z",
            "reason": "Export pays 25.0p, the best of the day",
            "battery_percentage": 64.0,
            "import_rate": 21.5,
            "export_rate": 25.0,
        },
    }


def live_power() -> dict[str, Any]:
    return {
        "plant_id": PLANT_ID,
        "measured_at": "2026-06-10T16:55:00Z",
        "grid_import_w": 0,
        "grid_export_w": 3200,
        "solar_w": 1500,
        "battery_charge_w": 0,
        "battery_discharge_w": 1900,
        "battery_percentage": 63.5,
    }


def schedule() -> dict[str, Any]:
    return {
        "plant_id": PLANT_ID,
        "slots": [
            {"starts_at": "2026-06-10T17:00:00Z", "ends_at": "2026-06-10T17:30:00Z", "solar_wh": 400.0},
            {"starts_at": "2026-06-10T17:30:00Z", "ends_at": "2026-06-10T18:00:00Z", "solar_wh": 250.0},
            {"starts_at": "2026-06-10T18:00:00Z", "ends_at": "2026-06-10T18:30:00Z", "solar_wh": 100.0},
        ],
    }


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Test House",
        unique_id=str(PLANT_ID),
        data={CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_PLANT_ID: PLANT_ID},
    )


def register(aioclient_mock, live: dict[str, Any] | None = None):
    """Answer the plant's endpoints; energy statistics answer with no readings."""
    aioclient_mock.get(f"{URL}/api/v1/plants", json={"plants": [{"id": PLANT_ID, "name": "Test House"}]})
    aioclient_mock.get(f"{URL}/api/v1/plants/{PLANT_ID}/schedule", json=schedule())
    aioclient_mock.get(f"{URL}/api/v1/plants/{PLANT_ID}/live_power", json=live or live_power())
    aioclient_mock.get(
        re.compile(rf"{re.escape(URL)}/api/v1/plants/{PLANT_ID}/energy_statistics.*"),
        json={"plant_id": PLANT_ID, "history_starts_at": None, "hours": []},
    )
    aioclient_mock.get(f"{URL}/api/v1/plants/{PLANT_ID}", json=overview())
    return aioclient_mock


@pytest.fixture
def loadshift_api(aioclient_mock):
    """The plant's endpoints."""
    return register(aioclient_mock)
