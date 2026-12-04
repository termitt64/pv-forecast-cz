# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Energy platform for PV Forecast: solar forecast for the Energy dashboard."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .forecast_data import resolve_pv_params

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def async_get_solar_forecast(
    hass: HomeAssistant,
    config_entry_id: str,
) -> dict[str, Any] | None:
    """Return {"wh_hours": {utc_iso_timestamp: Wh}}, or None if unavailable."""
    entry = hass.config_entries.async_get_entry(config_entry_id)
    if entry is None or entry.domain != DOMAIN:
        return None

    runtime = getattr(entry, "runtime_data", None)
    if runtime is None or runtime.coordinator.data is None:
        return None

    params = resolve_pv_params(entry.data, entry.options)
    if params is None:
        return None

    return {
        "wh_hours": runtime.coordinator.data.compute_wh_hours_utc(
            params, dt_util.get_default_time_zone()
        )
    }
