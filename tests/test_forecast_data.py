# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for ForecastData conversion methods."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.pv_forecast_cz.forecast_data import (
    ForecastData,
    PVParams,
    resolve_pv_params,
)

PRAGUE = ZoneInfo("Europe/Prague")
SAMPLE = ForecastData(
    '{"2024-06-15 08:00:00": 500.0,'
    ' "2024-06-15 12:00:00": 1000.0,'
    ' "2024-06-16 10:00:00": 800.0,'
    ' "2024-01-15 10:00:00": 400.0}'
)
P = PVParams(kwp=5.0, performance_ratio=0.8)
P_CLIP = PVParams(kwp=5.0, performance_ratio=0.8, ac_limit_kw=3.0)


def test_get_forecast():
    assert SAMPLE.get_forecast("2024-06-15 08:00:00") == 500.0
    assert SAMPLE.get_forecast("2099-01-01 00:00:00") is None


def test_power_w_and_clipping():
    assert P.power_w(500) == pytest.approx(2000)
    assert P_CLIP.power_w(1000) == pytest.approx(3000)
    assert P.power_w(-5) == 0.0


def test_get_power_now_uses_hour_slot():
    now = datetime(2024, 6, 15, 8, 37, tzinfo=PRAGUE)
    assert SAMPLE.get_power_now(now, P) == pytest.approx(2000)
    assert SAMPLE.get_power_now(datetime(2099, 1, 1, tzinfo=PRAGUE), P) is None


def test_kwh_for_date():
    assert SAMPLE.get_kwh_for_date("2024-06-15", P) == pytest.approx(6.0)
    assert SAMPLE.get_kwh_for_date("2024-06-15", P_CLIP) == pytest.approx(5.0)
    assert SAMPLE.get_kwh_for_date("2024-03-01", P) == 0.0


def test_kwh_remaining_prorates_current_hour():
    # 08:30: half of the 08:00 slot (1.0 kWh) + full 12:00 slot (4.0 kWh)
    now = datetime(2024, 6, 15, 8, 30, tzinfo=PRAGUE)
    assert SAMPLE.get_kwh_remaining_today(now, P) == pytest.approx(5.0)
    # 13:00: nothing left today
    now = datetime(2024, 6, 15, 13, 0, tzinfo=PRAGUE)
    assert SAMPLE.get_kwh_remaining_today(now, P) == 0.0


def test_wh_hours_utc_summer_and_winter_offsets():
    result = SAMPLE.compute_wh_hours_utc(
        PVParams(kwp=1.0, performance_ratio=1.0), PRAGUE
    )
    assert result["2024-06-15T06:00:00+00:00"] == pytest.approx(500)  # CEST, UTC+2
    assert result["2024-01-15T09:00:00+00:00"] == pytest.approx(400)  # CET, UTC+1
    assert len(result) == 4


def test_wh_hours_utc_follows_given_timezone():
    result = SAMPLE.compute_wh_hours_utc(P, ZoneInfo("UTC"))
    assert "2024-06-15T08:00:00+00:00" in result


def test_wh_hours_utc_spring_forward_does_not_drop_energy():
    # 02:00 does not exist on 2024-03-31 in Prague; it collides with 03:00 CEST
    fd = ForecastData('{"2024-03-31 02:00:00": 10.0, "2024-03-31 03:00:00": 20.0}')
    result = fd.compute_wh_hours_utc(PVParams(kwp=1.0, performance_ratio=1.0), PRAGUE)
    assert sum(result.values()) == pytest.approx(30.0)


def test_wh_hours_utc_fall_back_ambiguous_hour():
    fd = ForecastData('{"2024-10-27 02:00:00": 50.0}')
    result = fd.compute_wh_hours_utc(PVParams(kwp=1.0, performance_ratio=1.0), PRAGUE)
    assert result == {"2024-10-27T00:00:00+00:00": 50.0}  # fold=0: first (CEST) 02:00


def test_resolve_pv_params():
    assert resolve_pv_params({}, {}) is None
    data = {"peak_power_kwp": 5, "performance_ratio": 0.9, "inverter_limit_kw": 4}
    assert resolve_pv_params(data, {}) == PVParams(5.0, 0.9, 4.0)
    # Options replace data as a whole, so a cleared inverter limit stays cleared
    assert resolve_pv_params(data, {"peak_power_kwp": 7}) == PVParams(7.0, 0.8, None)
