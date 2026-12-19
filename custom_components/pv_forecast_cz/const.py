# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Constants for PV Forecast."""

from datetime import timedelta
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "pv_forecast_cz"
ATTRIBUTION = "Data provided by https://www.pvforecast.cz/"

# Legacy (config entry version 1): one horizontal array given by its kWp.
CONF_PEAK_POWER_KWP = "peak_power_kwp"
CONF_PERFORMANCE_RATIO = "performance_ratio"
CONF_INVERTER_LIMIT_KW = "inverter_limit_kw"

# Which sensors are created (option).
CONF_SENSORS = "sensors"
SENSORS_TOTAL = "total"
SENSORS_PER_STRING = "per_string"
SENSORS_BOTH = "both"
DEFAULT_SENSORS = SENSORS_TOTAL

# PV strings are config subentries of this type.
SUBENTRY_TYPE_STRING = "pv_string"
CONF_STRING_NAME = "name"
CONF_TILT = "tilt"  # degrees, 0 = horizontal, 90 = vertical
CONF_AZIMUTH = "azimuth"  # degrees, 0 = N, 90 = E, 180 = S, 270 = W
CONF_PANEL_COUNT = "panel_count"
CONF_PANEL_POWER_WP = "panel_power_wp"

DEFAULT_PERFORMANCE_RATIO = 0.80
DEFAULT_TILT = 35
DEFAULT_AZIMUTH = 180
MAX_PANEL_POWER_WP = 1000

# The API manual (v2.3) allows at most 5 requests per forecast; forecasts are
# published twice a day (before 12:00 and 24:00). Every 3 h is 4 per forecast.
UPDATE_INTERVAL = timedelta(hours=3)
