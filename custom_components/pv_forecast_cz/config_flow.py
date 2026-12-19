# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""
Config flow for PVForecast.

The entry holds the API key and location (data) and the system-wide
parameters, performance ratio and inverter limit (options). Every PV string
(panels sharing a tilt and an azimuth) is a config subentry, so strings can be
added, edited and removed from the integration page.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from slugify import slugify

from .api import (
    PVForecastApiClient,
    PVForecastApiClientAuthenticationError,
    PVForecastApiClientCommunicationError,
    PVForecastApiClientError,
)
from .const import (
    CONF_AZIMUTH,
    CONF_INVERTER_LIMIT_KW,
    CONF_PANEL_COUNT,
    CONF_PANEL_POWER_WP,
    CONF_PERFORMANCE_RATIO,
    CONF_SENSORS,
    CONF_STRING_NAME,
    CONF_TILT,
    DEFAULT_AZIMUTH,
    DEFAULT_PERFORMANCE_RATIO,
    DEFAULT_SENSORS,
    DEFAULT_TILT,
    DOMAIN,
    LOGGER,
    MAX_PANEL_POWER_WP,
    SENSORS_BOTH,
    SENSORS_PER_STRING,
    SENSORS_TOTAL,
    SUBENTRY_TYPE_STRING,
)

DEFAULT_STRING_NAME = "PV string"


def _number(
    minimum: float,
    maximum: float,
    step: float | str,
    unit: str | None = None,
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit is not None:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


SYSTEM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PERFORMANCE_RATIO): _number(0.1, 1.0, 0.01),
        vol.Optional(CONF_INVERTER_LIMIT_KW): _number(0.1, 100.0, 0.1, "kW"),
    }
)

OPTIONS_SCHEMA = SYSTEM_SCHEMA.extend(
    {
        vol.Required(CONF_SENSORS): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[SENSORS_TOTAL, SENSORS_PER_STRING, SENSORS_BOTH],
                mode=selector.SelectSelectorMode.LIST,
                translation_key=CONF_SENSORS,
            )
        ),
    }
)

STRING_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_STRING_NAME): selector.TextSelector(),
        vol.Required(CONF_AZIMUTH): _number(0, 359, 1, "°"),
        vol.Required(CONF_TILT): _number(0, 90, 1, "°"),
        vol.Required(CONF_PANEL_COUNT): _number(1, 500, 1),
        vol.Required(CONF_PANEL_POWER_WP): _number(1, MAX_PANEL_POWER_WP, "any", "Wp"),
    }
)

STRING_DEFAULTS: dict[str, Any] = {
    CONF_STRING_NAME: DEFAULT_STRING_NAME,
    CONF_AZIMUTH: DEFAULT_AZIMUTH,
    CONF_TILT: DEFAULT_TILT,
}


def _string_subentry(user_input: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return (title, data) of a PV string subentry from form input."""
    title = str(user_input[CONF_STRING_NAME]).strip() or DEFAULT_STRING_NAME
    data = {
        CONF_AZIMUTH: float(user_input[CONF_AZIMUTH]),
        CONF_TILT: float(user_input[CONF_TILT]),
        CONF_PANEL_COUNT: int(user_input[CONF_PANEL_COUNT]),
        CONF_PANEL_POWER_WP: float(user_input[CONF_PANEL_POWER_WP]),
    }
    return title, data


def _string_placeholders(data: dict[str, Any]) -> dict[str, str]:
    kwp = int(data[CONF_PANEL_COUNT]) * float(data[CONF_PANEL_POWER_WP]) / 1000
    return {"kwp": f"{kwp:.2f}"}


class PVForecastFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for PVForecast."""

    VERSION = 2

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,  # noqa: ARG004
    ) -> PVForecastOptionsFlowHandler:
        """Return the options flow handler."""
        return PVForecastOptionsFlowHandler()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls,
        config_entry: config_entries.ConfigEntry,  # noqa: ARG003
    ) -> dict[str, type[config_entries.ConfigSubentryFlow]]:
        """Return the subentry types: PV strings."""
        return {SUBENTRY_TYPE_STRING: PVStringSubentryFlowHandler}

    async def async_step_user(
        self,
        user_input: dict | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle a flow initialized by the user: API key, location, system."""
        _errors = {}

        if user_input is not None:
            try:
                await self._test_key(
                    key=user_input[CONF_API_KEY],
                    lat=user_input[CONF_LATITUDE],
                    lon=user_input[CONF_LONGITUDE],
                )
            except PVForecastApiClientAuthenticationError as exception:
                LOGGER.warning(exception)
                _errors["base"] = "auth"
            except PVForecastApiClientCommunicationError as exception:
                LOGGER.error(exception)
                _errors["base"] = "connection"
            except PVForecastApiClientError as exception:
                LOGGER.exception(exception)
                _errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(
                    ## Do NOT use this in production code
                    ## The unique_id should never be something that can change
                    ## https://developers.home-assistant.io/docs/config_entries_config_flow_handler#unique-ids
                    unique_id=slugify(user_input[CONF_API_KEY])
                )
                self._abort_if_unique_id_configured()
                self._data = {
                    key: user_input[key]
                    for key in (CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE)
                }
                self._options = {
                    key: user_input[key]
                    for key in (CONF_PERFORMANCE_RATIO, CONF_INVERTER_LIMIT_KW)
                    if user_input.get(key) is not None
                }
                return await self.async_step_string()

        schema = vol.Schema(
            {
                vol.Required(CONF_API_KEY): selector.TextSelector(),
                vol.Required(CONF_LATITUDE): _number(48.5, 51, 0.001),
                vol.Required(CONF_LONGITUDE): _number(12, 19, 0.001),
            }
        ).extend(SYSTEM_SCHEMA.schema)
        suggested = {
            CONF_LATITUDE: round(self.hass.config.latitude, 3),
            CONF_LONGITUDE: round(self.hass.config.longitude, 3),
            CONF_PERFORMANCE_RATIO: DEFAULT_PERFORMANCE_RATIO,
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=_errors,
        )

    async def async_step_string(
        self,
        user_input: dict | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Set up the first PV string; more are added from the entry page."""
        if user_input is not None:
            title, data = _string_subentry(user_input)
            return self.async_create_entry(
                title=self._data[CONF_API_KEY],
                data=self._data,
                options=self._options,
                subentries=[
                    config_entries.ConfigSubentryData(
                        data=data,
                        subentry_type=SUBENTRY_TYPE_STRING,
                        title=title,
                        unique_id=None,
                    )
                ],
            )

        return self.async_show_form(
            step_id="string",
            data_schema=self.add_suggested_values_to_schema(
                STRING_SCHEMA, STRING_DEFAULTS
            ),
        )

    async def _test_key(self, key: str, lat: float, lon: float) -> None:
        """Validate API key."""
        client = PVForecastApiClient(
            apikey=key,
            session=async_create_clientsession(self.hass),
            latitude=lat,
            longitude=lon,
        )
        await client.async_get_data()


class PVForecastOptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow: performance ratio, inverter limit, sensors shown."""

    async def async_step_init(
        self,
        user_input: dict | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        suggested = {
            CONF_PERFORMANCE_RATIO: DEFAULT_PERFORMANCE_RATIO,
            CONF_SENSORS: DEFAULT_SENSORS,
            **self.config_entry.options,
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, suggested),
        )


class PVStringSubentryFlowHandler(config_entries.ConfigSubentryFlow):
    """Add or edit one PV string."""

    async def async_step_user(
        self,
        user_input: dict | None = None,
    ) -> config_entries.SubentryFlowResult:
        """Add a PV string."""
        if user_input is not None:
            title, data = _string_subentry(user_input)
            return self.async_create_entry(title=title, data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STRING_SCHEMA, STRING_DEFAULTS
            ),
        )

    async def async_step_reconfigure(
        self,
        user_input: dict | None = None,
    ) -> config_entries.SubentryFlowResult:
        """Edit a PV string."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            title, data = _string_subentry(user_input)
            return self.async_update_and_abort(
                self._get_entry(), subentry, title=title, data=data
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STRING_SCHEMA,
                {CONF_STRING_NAME: subentry.title, **subentry.data},
            ),
            description_placeholders=_string_placeholders(dict(subentry.data)),
        )
