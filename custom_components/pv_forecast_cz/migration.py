# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Config entry migration for PV Forecast."""

from __future__ import annotations

import math
from types import MappingProxyType
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE

from .const import (
    CONF_AZIMUTH,
    CONF_INVERTER_LIMIT_KW,
    CONF_PANEL_COUNT,
    CONF_PANEL_POWER_WP,
    CONF_PEAK_POWER_KWP,
    CONF_PERFORMANCE_RATIO,
    CONF_TILT,
    DEFAULT_AZIMUTH,
    DEFAULT_PERFORMANCE_RATIO,
    LOGGER,
    MAX_PANEL_POWER_WP,
    SUBENTRY_TYPE_STRING,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import PVForecastConfigEntry


# https://developers.home-assistant.io/docs/config_entries_config_flow_handler/#config-entry-migration
async def async_migrate_entry(
    hass: HomeAssistant,
    entry: PVForecastConfigEntry,
) -> bool:
    """
    Migrate a version 1 entry (one kWp value) to PV string subentries.

    The old kWp was used on the horizontal irradiance, so it becomes one
    horizontal string (tilt 0) and the forecast stays the same until the user
    edits the string. Its total kWp is kept exactly, split into panels of at
    most MAX_PANEL_POWER_WP.
    """
    if entry.version > 2:  # noqa: PLR2004 downgraded from a future version
        return False
    if entry.version == 2:  # noqa: PLR2004
        return True

    source = entry.options if CONF_PEAK_POWER_KWP in entry.options else entry.data
    data = {
        key: entry.data[key]
        for key in (CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE)
        if key in entry.data
    }
    options = {
        CONF_PERFORMANCE_RATIO: source.get(
            CONF_PERFORMANCE_RATIO, DEFAULT_PERFORMANCE_RATIO
        )
    }
    if source.get(CONF_INVERTER_LIMIT_KW) is not None:
        options[CONF_INVERTER_LIMIT_KW] = source[CONF_INVERTER_LIMIT_KW]

    kwp = source.get(CONF_PEAK_POWER_KWP)
    if kwp is not None and float(kwp) > 0:
        watts = float(kwp) * 1000.0
        count = max(1, math.ceil(watts / MAX_PANEL_POWER_WP))
        hass.config_entries.async_add_subentry(
            entry,
            ConfigSubentry(
                data=MappingProxyType(
                    {
                        CONF_AZIMUTH: float(DEFAULT_AZIMUTH),
                        CONF_TILT: 0.0,
                        CONF_PANEL_COUNT: count,
                        CONF_PANEL_POWER_WP: watts / count,
                    }
                ),
                subentry_type=SUBENTRY_TYPE_STRING,
                title="PV string (migrated)",
                unique_id=None,
            ),
        )

    hass.config_entries.async_update_entry(entry, data=data, options=options, version=2)
    LOGGER.info("Migrated PV Forecast entry %s to version 2", entry.entry_id)
    return True
