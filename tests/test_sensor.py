"""Live sensors and the solar forecast."""

from homeassistant.core import HomeAssistant

from custom_components.loadshift.energy import async_get_solar_forecast

from .conftest import live_power, register


# intent: HA-10
async def test_live_sensors(hass: HomeAssistant, config_entry, loadshift_api) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.test_house_battery_level").state == "63.5"
    capacity = hass.states.get("sensor.test_house_battery_capacity")
    assert capacity.state == "10.37"
    assert capacity.attributes["unit_of_measurement"] == "kWh"
    export = hass.states.get("sensor.test_house_grid_export_power")
    assert export.state == "3200"
    assert export.attributes["unit_of_measurement"] == "W"
    assert export.attributes["state_class"] == "measurement"
    assert export.attributes["device_class"] == "power"
    assert hass.states.get("sensor.test_house_import_price").state == "0.215"
    mode = hass.states.get("sensor.test_house_battery_mode")
    assert mode.state == "export"
    assert mode.attributes["reason"] == "Export pays 25.0p, the best of the day"
    assert hass.states.get("sensor.test_house_battery_mode_until").state == "2026-06-10T18:00:00+00:00"


# intent: HA-9
async def test_solar_forecast_from_the_plan(hass: HomeAssistant, config_entry, loadshift_api) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    forecast = await async_get_solar_forecast(hass, config_entry.entry_id)

    assert forecast == {"wh_hours": {"2026-06-10T17:00:00+00:00": 650.0, "2026-06-10T18:00:00+00:00": 100.0}}
    assert await async_get_solar_forecast(hass, "missing") is None


# intent: HA-10, APP-12
async def test_empty_battery_reads_zero(hass: HomeAssistant, config_entry, loadshift_api) -> None:
    loadshift_api.clear_requests()
    register(loadshift_api, live={**live_power(), "battery_percentage": 0.0})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.test_house_battery_level").state == "0.0"
