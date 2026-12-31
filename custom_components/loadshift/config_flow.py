"""Connects Home Assistant to a LoadShift home with a token from its Settings tab."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import LoadShiftAuthError, LoadShiftClient, LoadShiftError
from .const import CONF_PLANT_ID, DEFAULT_URL, DOMAIN


class LoadShiftConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the token (and the server, which is loadshift.app for everyone)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            plant, error = await self._plant(user_input[CONF_URL], user_input[CONF_TOKEN])
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(str(plant["id"]))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=plant["name"],
                    data={
                        CONF_URL: user_input[CONF_URL],
                        CONF_TOKEN: user_input[CONF_TOKEN],
                        CONF_PLANT_ID: plant["id"],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TOKEN): str,
                    vol.Required(CONF_URL, default=DEFAULT_URL): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token was revoked: ask for a new one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            plant, error = await self._plant(entry.data[CONF_URL], user_input[CONF_TOKEN])
            if error:
                errors["base"] = error
            elif plant["id"] != entry.data[CONF_PLANT_ID]:
                errors["base"] = "wrong_plant"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]})

        return self.async_show_form(
            step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}), errors=errors
        )

    async def _plant(self, url: str, token: str) -> tuple[dict[str, Any] | None, str | None]:
        client = LoadShiftClient(async_get_clientsession(self.hass), url, token.strip())
        try:
            plants = await client.plants()
        except LoadShiftAuthError:
            return None, "invalid_auth"
        except LoadShiftError:
            return None, "cannot_connect"
        if not plants:
            return None, "no_plant"
        return plants[0], None
