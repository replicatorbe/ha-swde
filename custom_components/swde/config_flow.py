"""Ajout d'un code postal depuis l'interface."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .api import SwdeClient, SwdeError
from .const import CONF_INTERVAL, CONF_POSTCODE, DEFAULT_INTERVAL, DOMAIN, MAX_INTERVAL, MIN_INTERVAL
from .coordinator import SwdeConfigEntry
from .parser import LayoutError, parse_active


class SwdeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Un code postal par entrée."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Demande le code postal et vérifie que le site répond."""
        errors: dict[str, str] = {}
        if user_input is not None:
            postcode = user_input[CONF_POSTCODE].strip()
            if not re.fullmatch(r"[1-9][0-9]{3}", postcode):
                errors[CONF_POSTCODE] = "invalid_postcode"
            else:
                await self.async_set_unique_id(postcode)
                self._abort_if_unique_id_configured()
                try:
                    html = await SwdeClient(async_get_clientsession(self.hass)).search(postcode)
                    await self.hass.async_add_executor_job(parse_active, html)
                except SwdeError:
                    errors["base"] = "cannot_connect"
                except LayoutError:
                    errors["base"] = "layout_changed"
                else:
                    return self.async_create_entry(title=f"SWDE {postcode}", data={CONF_POSTCODE: postcode})
        schema = self.add_suggested_values_to_schema(vol.Schema({vol.Required(CONF_POSTCODE): str}), user_input)
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: SwdeConfigEntry) -> SwdeOptionsFlow:
        """Réglage de la fréquence."""
        return SwdeOptionsFlow()


class SwdeOptionsFlow(OptionsFlowWithReload):
    """Fréquence de lecture du site."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Demande le nombre de minutes entre deux lectures."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_INTERVAL: int(user_input[CONF_INTERVAL])})
        minutes = NumberSelector(
            NumberSelectorConfig(
                min=MIN_INTERVAL, max=MAX_INTERVAL, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="min"
            )
        )
        current = self.config_entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema({vol.Required(CONF_INTERVAL, default=current): minutes})
        )
