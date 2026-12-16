"""Configure storage and expose administrator log management."""
from datetime import timedelta
import logging

import probatio
from homeassistant import config_entries
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (CONF_RETENTION, CONF_SIZE, DEFAULT_RETENTION, DEFAULT_SIZE,
                    DOMAIN, DOWNLOAD_PATH, MAX_SIZE, MIN_SIZE, NAME)

_LOGGER = logging.getLogger(__name__)


def settings_schema(options):
    return probatio.Schema({
        probatio.Optional(CONF_RETENTION, description={"suggested_value": str(options.get(CONF_RETENTION, DEFAULT_RETENTION))}): selector.TextSelector(),
        probatio.Required(CONF_SIZE, default=options.get(CONF_SIZE, DEFAULT_SIZE)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=MIN_SIZE, max=MAX_SIZE, step=1,
                                          mode=selector.NumberSelectorMode.BOX, unit_of_measurement="MB")),
    })


def settings(data):
    errors = {}
    try:
        raw = str(data.get(CONF_RETENTION, "")).strip()
        retention = int(raw) if raw else 0
        if retention < 0:
            raise ValueError
    except (ValueError, TypeError):
        errors[CONF_RETENTION] = "invalid_retention"
    try:
        size = int(data[CONF_SIZE])
        if size != float(data[CONF_SIZE]) or not MIN_SIZE <= size <= MAX_SIZE:
            raise ValueError
    except (ValueError, TypeError, KeyError, OverflowError):
        errors[CONF_SIZE] = "invalid_size"
    if errors:
        return {}, errors
    return {CONF_RETENTION: retention, CONF_SIZE: size}, {}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            values, errors = settings(user_input)
            if not errors:
                return self.async_create_entry(title=NAME, data={}, options=values)
        return self.async_show_form(step_id="user", data_schema=settings_schema(user_input or {}), errors=errors)

    async def async_on_create_entry(self, result):
        """Disable polling for newly created entries without changing existing preferences."""
        self.hass.config_entries.async_update_entry(
            result["result"], pref_disable_polling=True
        )
        return result

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlow()


class OptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["settings", "download", "clear", "remove"])

    async def async_step_settings(self, user_input=None):
        errors = {}
        if user_input is not None:
            values, errors = settings(user_input)
            if not errors:
                return self.async_create_entry(title="", data=values)
        return self.async_show_form(step_id="settings", data_schema=settings_schema(user_input or self.config_entry.options), errors=errors)

    async def async_step_download(self, user_input=None):
        if user_input is not None:
            return await self.async_step_init()
        path = async_sign_path(self.hass, DOWNLOAD_PATH, timedelta(minutes=5))
        return self.async_show_form(step_id="download", data_schema=probatio.Schema({}),
                                    description_placeholders={"download_url": path})

    async def async_step_clear(self, user_input=None):
        errors = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                return await self.async_step_init()
            try:
                hub = self.hass.data[DOMAIN]
                await self.hass.async_add_executor_job(hub.store.clear)
            except Exception:
                _LOGGER.error("SNH could not clear its log")
                errors["base"] = "clear_failed"
            else:
                return self.async_abort(reason="log_cleared")
        return self.async_show_form(step_id="clear", errors=errors,
            data_schema=probatio.Schema({probatio.Required("confirm", default=False): selector.BooleanSelector()}))

    async def async_step_remove(self, user_input=None):
        if user_input is not None:
            if not user_input.get("confirm"):
                return await self.async_step_init()
            # The native entry removal API runs the integration's unload/remove hooks.
            await self.hass.config_entries.async_remove(self.config_entry.entry_id)
            return self.async_abort(reason="removed")
        return self.async_show_form(step_id="remove", data_schema=probatio.Schema({
            probatio.Required("confirm", default=False): selector.BooleanSelector()}))
