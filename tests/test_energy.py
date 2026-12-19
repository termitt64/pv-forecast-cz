# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for the energy platform."""

from types import MappingProxyType
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentry

from custom_components.pv_forecast_cz.energy import async_get_solar_forecast
from custom_components.pv_forecast_cz.forecast_data import ForecastData

SAMPLE = '[["2024-06-15 10:00:00", 800.0], ["2024-06-15 11:00:00", 1000.0]]'


FLAT_5KWP = {"tilt": 0, "azimuth": 180, "panel_count": 10, "panel_power_wp": 500}


def _hass(strings=(FLAT_5KWP,), options=None, domain="pv_forecast_cz", forecast=SAMPLE):
    entry = MagicMock()
    entry.domain = domain
    entry.data = {"api_key": "k", "latitude": 50.0, "longitude": 14.5}
    entry.options = {"performance_ratio": 0.8} if options is None else options
    entry.subentries = {
        str(i): ConfigSubentry(
            data=MappingProxyType(s),
            subentry_type="pv_string",
            title="s",
            unique_id=None,
        )
        for i, s in enumerate(strings)
    }
    entry.runtime_data.coordinator.data = ForecastData(forecast)
    hass = MagicMock()
    hass.config_entries.async_get_entry.return_value = entry
    return hass


@pytest.fixture(autouse=True)
def _prague_tz():
    with patch(
        "custom_components.pv_forecast_cz.energy.dt_util.get_default_time_zone",
        return_value=ZoneInfo("Europe/Prague"),
    ):
        yield


async def test_returns_wh_hours_in_utc():
    result = await async_get_solar_forecast(_hass(), "id")
    assert result == {
        "wh_hours": {
            "2024-06-15T08:00:00+00:00": pytest.approx(3600.0),  # mean(800, 1000)
            "2024-06-15T09:00:00+00:00": pytest.approx(4000.0),  # end of data
        }
    }


async def test_clipping():
    hass = _hass(options={"inverter_limit_kw": 3.0})
    result = await async_get_solar_forecast(hass, "id")
    assert result["wh_hours"]["2024-06-15T09:00:00+00:00"] == pytest.approx(3000.0)


async def test_strings_add_up():
    hass = _hass(strings=(FLAT_5KWP, FLAT_5KWP))
    result = await async_get_solar_forecast(hass, "id")
    assert result["wh_hours"]["2024-06-15T08:00:00+00:00"] == pytest.approx(7200.0)


async def test_none_without_strings():
    assert await async_get_solar_forecast(_hass(strings=()), "id") is None


async def test_none_for_missing_or_foreign_entry():
    hass = MagicMock()
    hass.config_entries.async_get_entry.return_value = None
    assert await async_get_solar_forecast(hass, "id") is None
    assert await async_get_solar_forecast(_hass(domain="other"), "id") is None


async def test_null_hours_are_left_out():
    forecast = '[["2024-06-15 10:00:00", null], ["2024-06-15 11:00:00", null]]'
    assert await async_get_solar_forecast(_hass(forecast=forecast), "id") == {
        "wh_hours": {}
    }
