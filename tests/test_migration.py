# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for migrating version 1 entries (one kWp value) to PV strings."""

from unittest.mock import MagicMock

import pytest

from custom_components.pv_forecast_cz.migration import async_migrate_entry

BASE = {"api_key": "k", "latitude": 50.0, "longitude": 14.5}


def _entry(data, options=None, version=1):
    entry = MagicMock()
    entry.version = version
    entry.entry_id = "id"
    entry.data = data
    entry.options = options or {}
    return entry


async def _migrate(entry):
    hass = MagicMock()
    assert await async_migrate_entry(hass, entry)
    return hass.config_entries


async def test_kwp_becomes_one_horizontal_string():
    entry = _entry(
        {
            **BASE,
            "peak_power_kwp": 7.3,
            "performance_ratio": 0.9,
            "inverter_limit_kw": 5,
        }
    )
    config_entries = await _migrate(entry)

    subentry = config_entries.async_add_subentry.call_args.args[1]
    assert subentry.subentry_type == "pv_string"
    assert subentry.data["tilt"] == 0.0
    assert subentry.data["panel_count"] == 8
    assert subentry.data["panel_count"] * subentry.data["panel_power_wp"] == (
        pytest.approx(7300.0)
    )
    config_entries.async_update_entry.assert_called_once_with(
        entry,
        data=BASE,
        options={"performance_ratio": 0.9, "inverter_limit_kw": 5},
        version=2,
    )


async def test_options_replace_data():
    entry = _entry(
        {**BASE, "peak_power_kwp": 5.0, "inverter_limit_kw": 4},
        {"peak_power_kwp": 3.0},
    )
    config_entries = await _migrate(entry)
    subentry = config_entries.async_add_subentry.call_args.args[1]
    assert subentry.data["panel_count"] == 3
    assert subentry.data["panel_power_wp"] == pytest.approx(1000.0)
    # a cleared inverter limit stays cleared
    assert config_entries.async_update_entry.call_args.kwargs["options"] == {
        "performance_ratio": 0.8
    }


async def test_without_kwp_no_string():
    config_entries = await _migrate(_entry(dict(BASE)))
    config_entries.async_add_subentry.assert_not_called()


async def test_current_and_future_versions():
    hass = MagicMock()
    assert await async_migrate_entry(hass, _entry(BASE, version=2))
    assert not await async_migrate_entry(hass, _entry(BASE, version=3))
    hass.config_entries.async_update_entry.assert_not_called()
