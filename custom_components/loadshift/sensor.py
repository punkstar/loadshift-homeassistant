"""Live LoadShift sensors: battery level, power flows, prices and what the battery is doing (intent HA-10)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, WORK_MODES
from .coordinator import LiveData, LoadShiftConfigEntry, LoadShiftCoordinator


def _now(data: LiveData) -> dict[str, Any]:
    return data.overview.get("now") or {}


def _pounds(pence: float | None) -> float | None:
    return None if pence is None else round(pence / 100, 4)


def _battery_level(data: LiveData) -> float | None:
    # Both are the usable level (APP-12); live power is the fresher one. 0% is a
    # real reading, so only a missing one falls back.
    level = data.power.get("battery_percentage")
    return level if level is not None else _now(data).get("battery_percentage")


def _kwh(wh: float | None) -> float | None:
    return None if wh is None else round(wh / 1000, 2)


def _time(value: str | None):
    return dt_util.parse_datetime(value) if value else None


@dataclass(frozen=True, kw_only=True)
class LoadShiftSensorDescription(SensorEntityDescription):
    """A sensor and where its value comes from."""

    value: Callable[[LiveData], Any]
    attributes: Callable[[LiveData], dict[str, Any]] | None = None


def _power(key: str, field: str) -> LoadShiftSensorDescription:
    # Watts with a measurement state class, so the Energy dashboard's power
    # graphs (2025.12 and later) can use them.
    return LoadShiftSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value=lambda data: data.power.get(field),
    )


SENSORS: tuple[LoadShiftSensorDescription, ...] = (
    LoadShiftSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value=_battery_level,
    ),
    LoadShiftSensorDescription(
        # The usable capacity, for the Energy dashboard's battery settings.
        key="battery_capacity",
        translation_key="battery_capacity",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        value=lambda data: _kwh(data.overview.get("battery_capacity_wh")),
    ),
    _power("grid_import_power", "grid_import_w"),
    _power("grid_export_power", "grid_export_w"),
    _power("solar_power", "solar_w"),
    _power("battery_charge_power", "battery_charge_w"),
    _power("battery_discharge_power", "battery_discharge_w"),
    LoadShiftSensorDescription(
        key="import_price",
        translation_key="import_price",
        native_unit_of_measurement="GBP/kWh",
        suggested_display_precision=4,
        value=lambda data: _pounds(_now(data).get("import_rate")),
    ),
    LoadShiftSensorDescription(
        key="export_price",
        translation_key="export_price",
        native_unit_of_measurement="GBP/kWh",
        suggested_display_precision=4,
        value=lambda data: _pounds(_now(data).get("export_rate")),
    ),
    LoadShiftSensorDescription(
        key="work_mode",
        translation_key="work_mode",
        device_class=SensorDeviceClass.ENUM,
        options=WORK_MODES,
        value=lambda data: _now(data).get("work_mode") if _now(data).get("work_mode") in WORK_MODES else None,
        attributes=lambda data: {"reason": _now(data).get("reason")},
    ),
    LoadShiftSensorDescription(
        key="work_mode_until",
        translation_key="work_mode_until",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda data: _time(_now(data).get("work_mode_until")),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: LoadShiftConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors for this LoadShift home."""
    coordinator = entry.runtime_data
    async_add_entities(LoadShiftSensor(coordinator, description) for description in SENSORS)


class LoadShiftSensor(CoordinatorEntity[LoadShiftCoordinator], SensorEntity):
    """One reading from LoadShift."""

    _attr_has_entity_name = True
    entity_description: LoadShiftSensorDescription

    def __init__(self, coordinator: LoadShiftCoordinator, description: LoadShiftSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.plant_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.plant_id))},
            name=coordinator.config_entry.title,
            manufacturer="LoadShift",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.config_entry.data.get("url"),
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator.data)
