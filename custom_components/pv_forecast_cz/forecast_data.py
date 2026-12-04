# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Data classes for PV Forecast integration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from typing import TYPE_CHECKING

from .const import (
    CONF_INVERTER_LIMIT_KW,
    CONF_PEAK_POWER_KWP,
    CONF_PERFORMANCE_RATIO,
    DEFAULT_PERFORMANCE_RATIO,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class PVParams:
    """Physical PV system parameters for irradiance to power conversion."""

    kwp: float
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO
    ac_limit_kw: float | None = None

    def power_w(self, irradiance: float) -> float:
        """Convert irradiance (W/m2) to AC power (W), clipped to the inverter limit."""
        power = irradiance * self.kwp * self.performance_ratio
        if self.ac_limit_kw is not None:
            power = min(power, self.ac_limit_kw * 1000.0)
        return max(power, 0.0)


def resolve_pv_params(
    data: Mapping[str, Any], options: Mapping[str, Any]
) -> PVParams | None:
    """Return PV params from options if set there, else from entry data."""
    source = options if CONF_PEAK_POWER_KWP in options else data
    kwp = source.get(CONF_PEAK_POWER_KWP)
    if kwp is None:
        return None
    return PVParams(
        kwp=float(kwp),
        performance_ratio=float(
            source.get(CONF_PERFORMANCE_RATIO, DEFAULT_PERFORMANCE_RATIO)
        ),
        ac_limit_kw=(
            float(source[CONF_INVERTER_LIMIT_KW])
            if source.get(CONF_INVERTER_LIMIT_KW) is not None
            else None
        ),
    )


class ForecastData:
    """Data class for PV Forecast integration."""

    def __init__(self, data: str) -> None:
        """Initialize instance with list of pairs."""
        self._data = dict(json.loads(data))

    def get_forecast(self, time: str) -> float | None:
        """Return forecast for given datetime (YYYY-MM-dd HH:mm:ss)."""
        return self._data.get(time)

    def as_attributes(self) -> dict[str, float]:
        """Return dictionary in Hour:forecast format."""
        return self._data

    def get_power_now(self, now_local: datetime, params: PVParams) -> float | None:
        """Return forecast AC power (W) for the hour slot containing now_local."""
        irradiance = self._data.get(now_local.strftime("%Y-%m-%d %H:00:00"))
        if irradiance is None:
            return None
        return params.power_w(irradiance)

    def get_kwh_for_date(self, date_prefix: str, params: PVParams) -> float:
        """Return total forecast kWh for a local date (YYYY-MM-DD)."""
        return (
            sum(
                params.power_w(irradiance)
                for time_str, irradiance in self._data.items()
                if time_str.startswith(date_prefix)
            )
            / 1000.0
        )

    def get_kwh_remaining_today(self, now_local: datetime, params: PVParams) -> float:
        """Return forecast kWh from now_local to end of day, current hour prorated."""
        date_prefix = now_local.strftime("%Y-%m-%d")
        current_hour_fraction = 1.0 - (now_local.minute * 60 + now_local.second) / 3600
        total_wh = 0.0
        for time_str, irradiance in self._data.items():
            if not time_str.startswith(date_prefix):
                continue
            hour = int(time_str[11:13])
            if hour > now_local.hour:
                total_wh += params.power_w(irradiance)
            elif hour == now_local.hour:
                total_wh += params.power_w(irradiance) * current_hour_fraction
        return total_wh / 1000.0

    def compute_wh_hours_utc(self, params: PVParams, tz: tzinfo) -> dict[str, float]:
        """
        Return {utc_iso_timestamp: Wh}, reading API times as naive local in tz.

        A nonexistent spring-forward hour resolves with fold=0 and can collide with
        the next hour in UTC; values are summed so no energy is dropped.
        """
        result: dict[str, float] = {}
        for time_str, irradiance in self._data.items():
            local_dt = datetime.strptime(time_str, TIME_FORMAT).replace(tzinfo=tz)
            key = local_dt.astimezone(UTC).isoformat()
            result[key] = result.get(key, 0.0) + params.power_w(irradiance)
        return result
