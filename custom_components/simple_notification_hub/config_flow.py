"""Configure storage, automation protection and administrator log management."""
from datetime import timedelta
import logging

import probatio
from homeassistant import config_entries
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (CONF_RETENTION, CONF_SIZE, CONF_DIAGNOSTIC_SIZE, DEFAULT_RETENTION,
                    DEFAULT_SIZE, DEFAULT_DIAGNOSTIC_SIZE, DOMAIN, DOWNLOAD_PATH,
                    MAX_RETENTION, MAX_SIZE, MIN_SIZE, MIN_DIAGNOSTIC_SIZE, MAX_DIAGNOSTIC_SIZE, NAME,
                    CONF_DUPLICATE_SECONDS, CONF_RUNAWAY_MINUTES, CONF_RUNAWAY_THRESHOLD,
                    DEFAULT_DUPLICATE_SECONDS, MAX_DUPLICATE_SECONDS, DEFAULT_RUNAWAY_MINUTES,
                    MAX_RUNAWAY_MINUTES, DEFAULT_RUNAWAY_THRESHOLD, MIN_RUNAWAY_THRESHOLD,
                    MAX_RUNAWAY_THRESHOLD)

_LOGGER = logging.getLogger(__name__)
LOG_FIELDS = ((CONF_RETENTION, DEFAULT_RETENTION, 0, MAX_RETENTION, "days", "invalid_retention"),
          (CONF_SIZE, DEFAULT_SIZE, MIN_SIZE, MAX_SIZE, "MB", "invalid_size"),
          (CONF_DIAGNOSTIC_SIZE, DEFAULT_DIAGNOSTIC_SIZE, MIN_DIAGNOSTIC_SIZE, MAX_DIAGNOSTIC_SIZE, "MB", "invalid_diagnostic_size"))

PROTECTION_FIELDS = (
    (CONF_DUPLICATE_SECONDS, DEFAULT_DUPLICATE_SECONDS, 0, MAX_DUPLICATE_SECONDS, "s", "invalid_duplicate_seconds"),
    (CONF_RUNAWAY_MINUTES, DEFAULT_RUNAWAY_MINUTES, 0, MAX_RUNAWAY_MINUTES, "min", "invalid_runaway_minutes"),
    (CONF_RUNAWAY_THRESHOLD, DEFAULT_RUNAWAY_THRESHOLD, MIN_RUNAWAY_THRESHOLD, MAX_RUNAWAY_THRESHOLD, "requests", "invalid_runaway_threshold"),
)
FIELDS = LOG_FIELDS + PROTECTION_FIELDS


def settings_schema(options, fields=FIELDS):
    return probatio.Schema({
        probatio.Required(key, default=options.get(key, default)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=minimum, max=maximum, step=1,
                                          mode=selector.NumberSelectorMode.BOX, unit_of_measurement=unit))
        for key, default, minimum, maximum, unit, _ in fields
    })


def settings(data, fields=FIELDS):
    errors, values = {}, {}
    for key, _, minimum, maximum, _, error in fields:
        try:
            if isinstance(data[key], bool):
                raise ValueError
            value = int(data[key])
            if value != float(data[key]) or not minimum <= value <= maximum:
                raise ValueError
            values[key] = value
        except (ValueError, TypeError, KeyError, OverflowError):
            errors[key] = error
    return ({}, errors) if errors else (values, {})


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2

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
        self.hass.config_entries.async_update_entry(result["result"], pref_disable_polling=True)
        return result

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlow()


class OptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["settings", "protection", "notifications", "diagnostics", "remove"])

    async def _settings(self, step, fields, user_input):
        errors = {}
        if user_input is not None:
            values, errors = settings(user_input, fields)
            if not errors:
                return self.async_create_entry(title="", data={**self.config_entry.options, **values})
        return self.async_show_form(step_id=step, data_schema=settings_schema(user_input or self.config_entry.options, fields), errors=errors)

    async def async_step_settings(self, user_input=None):
        return await self._settings("settings", LOG_FIELDS, user_input)

    async def async_step_protection(self, user_input=None):
        return await self._settings("protection", PROTECTION_FIELDS, user_input)

    async def async_step_notifications(self, user_input=None):
        return self.async_show_menu(step_id="notifications", menu_options=["download_notifications", "clear_notifications", "init"])

    async def async_step_diagnostics(self, user_input=None):
        return self.async_show_menu(step_id="diagnostics", menu_options=["download_diagnostics", "clear_diagnostics", "init"])

    async def _log_menu(self, kind):
        return await (self.async_step_notifications() if kind == "notifications" else self.async_step_diagnostics())

    async def _download(self, kind, user_input):
        if user_input is not None:
            return await self._log_menu(kind)
        path = async_sign_path(self.hass, DOWNLOAD_PATH + "/" + kind, timedelta(minutes=5))
        return self.async_show_form(step_id="download_" + kind, data_schema=probatio.Schema({}),
                                    description_placeholders={"download_url": path})

    async def async_step_download_notifications(self, user_input=None):
        return await self._download("notifications", user_input)

    async def async_step_download_diagnostics(self, user_input=None):
        return await self._download("diagnostics", user_input)

    async def _clear(self, kind, user_input):
        errors = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                return await self._log_menu(kind)
            try:
                hub = self.hass.data[DOMAIN]
                await self.hass.async_add_executor_job(hub.store.clear, kind)
            except Exception:
                _LOGGER.error("SNH could not clear %s log", kind)
                errors["base"] = "clear_failed"
            else:
                return self.async_abort(reason=kind + "_cleared")
        return self.async_show_form(step_id="clear_" + kind, errors=errors,
            data_schema=probatio.Schema({probatio.Required("confirm", default=False): selector.BooleanSelector()}))

    async def async_step_clear_notifications(self, user_input=None):
        return await self._clear("notifications", user_input)

    async def async_step_clear_diagnostics(self, user_input=None):
        return await self._clear("diagnostics", user_input)

    async def async_step_remove(self, user_input=None):
        if user_input is not None:
            if not user_input.get("confirm"):
                return await self.async_step_init()
            await self.hass.config_entries.async_remove(self.config_entry.entry_id)
            return self.async_abort(reason="removed")
        return self.async_show_form(step_id="remove", data_schema=probatio.Schema({
            probatio.Required("confirm", default=False): selector.BooleanSelector()}))
