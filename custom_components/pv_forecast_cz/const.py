# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Constants for PV Forecast."""

from datetime import timedelta
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "pv_forecast_cz"
ATTRIBUTION = "Data provided by https://www.pvforecast.cz/"

CONF_PEAK_POWER_KWP = "peak_power_kwp"
CONF_PERFORMANCE_RATIO = "performance_ratio"
CONF_INVERTER_LIMIT_KW = "inverter_limit_kw"

DEFAULT_PERFORMANCE_RATIO = 0.80

# The API manual (v2.3) allows at most 5 requests per forecast; forecasts are
# published twice a day (before 12:00 and 24:00). Every 3 h is 4 per forecast.
UPDATE_INTERVAL = timedelta(hours=3)
