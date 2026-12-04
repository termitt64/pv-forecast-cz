# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Constants for PV Forecast."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "pv_forecast_cz"
ATTRIBUTION = "Data provided by https://www.pvforecast.cz/"

CONF_PEAK_POWER_KWP = "peak_power_kwp"
CONF_PERFORMANCE_RATIO = "performance_ratio"
CONF_INVERTER_LIMIT_KW = "inverter_limit_kw"

DEFAULT_PERFORMANCE_RATIO = 0.80
