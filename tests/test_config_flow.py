"""Connecting with a token from LoadShift's Settings tab."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.loadshift.const import CONF_PLANT_ID, DOMAIN

from .conftest import PLANT_ID, TOKEN, URL


# intent: HA-1
async def test_a_token_connects_its_home(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/v1/plants", json={"plants": [{"id": PLANT_ID, "name": "Test House"}]})

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: f" {TOKEN} ", CONF_URL: URL}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test House"
    assert result["data"][CONF_PLANT_ID] == PLANT_ID
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {TOKEN}"


# intent: HA-1
async def test_a_refused_token_says_so(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/v1/plants", status=401, json={"error": "Unauthorized"})

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "lsha_wrong", CONF_URL: URL}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
