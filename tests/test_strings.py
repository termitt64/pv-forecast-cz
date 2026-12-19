# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for building PV params from a config entry and its PV strings."""

from types import MappingProxyType
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigSubentry

from custom_components.pv_forecast_cz.forecast_data import (
    PVParams,
    PVString,
    resolve_pv_params,
)


def string(tilt, azimuth, count, wp, subentry_type="pv_string"):
    return ConfigSubentry(
        data=MappingProxyType(
            {
                "tilt": tilt,
                "azimuth": azimuth,
                "panel_count": count,
                "panel_power_wp": wp,
            }
        ),
        subentry_type=subentry_type,
        title="s",
        unique_id=None,
    )


def entry(subentries, options=None):
    e = MagicMock()
    e.data = {"api_key": "k", "latitude": 50.0, "longitude": 14.5}
    e.options = options or {}
    e.subentries = {s.subentry_id: s for s in subentries}
    return e


def test_no_strings_is_none():
    assert resolve_pv_params(entry([])) is None
    assert resolve_pv_params(entry([string(0, 180, 1, 400, "other")])) is None


def test_strings_and_options():
    east, west = string(35, 90, 10, 450), string(35.0, 270.0, 8, 450.0)
    params = resolve_pv_params(
        entry([east, west], {"performance_ratio": 0.85, "inverter_limit_kw": 6})
    )
    assert params == PVParams(
        strings=(
            PVString(4.5, 35.0, 90.0, east.subentry_id),
            PVString(3.6, 35.0, 270.0, west.subentry_id),
        ),
        performance_ratio=0.85,
        ac_limit_kw=6.0,
        latitude=50.0,
        longitude=14.5,
    )
    assert params.kwp == 8.1


def test_defaults():
    params = resolve_pv_params(entry([string(0, 180, 1, 400)]))
    assert params.performance_ratio == 0.8
    assert params.ac_limit_kw is None
