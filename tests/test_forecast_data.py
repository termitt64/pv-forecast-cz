# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for ForecastData conversion methods."""

import json
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.pv_forecast_cz.forecast_data import (
    ForecastData,
    PVParams,
    PVString,
)

PRAGUE = ZoneInfo("Europe/Prague")


def flat(kwp: float, pr: float = 0.8, limit: float | None = None) -> PVParams:
    """One horizontal string: power = irradiance * kwp * pr, as before strings."""
    return PVParams(
        strings=(PVString(kwp=kwp),), performance_ratio=pr, ac_limit_kw=limit
    )


P = flat(5.0)  # W = irradiance * 4
P_CLIP = flat(5.0, limit=3.0)
UNIT = flat(1.0, pr=1.0)  # W = irradiance
NOON_UTC = datetime(2024, 6, 15, 10, tzinfo=UTC)


def fd(*pairs) -> ForecastData:
    """Build ForecastData from the API's list-of-pairs JSON."""
    return ForecastData(json.dumps([list(p) for p in pairs]))


# 10:00 400, 11:00 800, 12:00 1000 -> slots 10-11: 600, 11-12: 900, 12-13: 1000
DAY = fd(
    ("2024-06-15 10:00:00", 400.0),
    ("2024-06-15 11:00:00", 800.0),
    ("2024-06-15 12:00:00", 1000.0),
    ("2024-06-16 10:00:00", 500.0),
)


def slot_values(data: ForecastData) -> dict[str, float | None]:
    return {
        s.start.astimezone(UTC).isoformat(): s.irradiance for s in data.slots(PRAGUE)
    }


# --- parsing and irradiance sensor (unchanged behaviour) -----------------


def test_parses_list_of_pairs_and_object():
    obj = ForecastData('{"2024-06-15 10:00:00": 400.0}')
    assert obj.get_forecast("2024-06-15 10:00:00") == 400.0
    assert DAY.get_forecast("2024-06-15 11:00:00") == 800.0
    assert DAY.get_forecast("2099-01-01 00:00:00") is None


def test_irradiance_attributes_keep_raw_labels():
    assert DAY.as_attributes()["2024-06-15 11:00:00"] == 800.0


def test_power_w_and_clipping():
    assert P.power_w(500, NOON_UTC) == pytest.approx(2000)
    assert P_CLIP.power_w(1000, NOON_UTC) == pytest.approx(3000)
    assert P.power_w(-5, NOON_UTC) == 0.0


# --- item 3: centred labels -> slot h..h+1 = mean(h, h+1) ----------------


def test_slots_average_label_and_next_label():
    assert slot_values(DAY) == {
        "2024-06-15T08:00:00+00:00": pytest.approx(600.0),
        "2024-06-15T09:00:00+00:00": pytest.approx(900.0),
        "2024-06-15T10:00:00+00:00": pytest.approx(1000.0),  # last of the run
        "2024-06-16T08:00:00+00:00": pytest.approx(500.0),  # end of data
    }


def test_labels_two_hours_apart_are_not_averaged():
    data = fd(("2024-06-15 10:00:00", 400.0), ("2024-06-15 12:00:00", 1000.0))
    assert list(slot_values(data).values()) == [400.0, 1000.0]


def test_power_now_uses_slot_containing_now():
    now = datetime(2024, 6, 15, 10, 37, tzinfo=PRAGUE)
    assert DAY.get_power_now(now, P) == pytest.approx(2400)  # 600 * 4
    assert DAY.get_power_now(datetime(2099, 1, 1, tzinfo=PRAGUE), P) is None


def test_kwh_for_date():
    # (600 + 900 + 1000) * 4 W for one hour each
    assert DAY.get_kwh_for_date("2024-06-15", P, PRAGUE) == pytest.approx(10.0)
    # clipped at 3000 W: 2400 + 3000 + 3000
    assert DAY.get_kwh_for_date("2024-06-15", P_CLIP, PRAGUE) == pytest.approx(8.4)
    assert DAY.get_kwh_for_date("2024-03-01", P, PRAGUE) == 0.0


def test_kwh_remaining_prorates_current_slot():
    # 11:30: half of the 11-12 slot (1.8 kWh) + full 12-13 slot (4.0 kWh)
    now = datetime(2024, 6, 15, 11, 30, tzinfo=PRAGUE)
    assert DAY.get_kwh_remaining_today(now, P) == pytest.approx(5.8)
    now = datetime(2024, 6, 15, 13, 0, tzinfo=PRAGUE)
    assert DAY.get_kwh_remaining_today(now, P) == 0.0
    now = datetime(2024, 6, 15, 6, 0, tzinfo=PRAGUE)
    assert DAY.get_kwh_remaining_today(now, P) == pytest.approx(10.0)


def test_wh_hours_utc_uses_same_slots():
    assert DAY.compute_wh_hours_utc(UNIT, PRAGUE) == slot_values(DAY)


def test_wh_hours_utc_winter_offset_and_timezone():
    data = fd(("2024-01-15 10:00:00", 400.0), ("2024-01-15 11:00:00", 200.0))
    assert data.compute_wh_hours_utc(UNIT, PRAGUE) == {
        "2024-01-15T09:00:00+00:00": pytest.approx(300.0),  # CET, UTC+1
        "2024-01-15T10:00:00+00:00": pytest.approx(200.0),
    }
    assert "2024-01-15T10:00:00+00:00" in data.compute_wh_hours_utc(
        UNIT, ZoneInfo("UTC")
    )


# --- item 1: null values -------------------------------------------------

NULLS = fd(
    ("2024-06-15 10:00:00", 400.0),
    ("2024-06-15 11:00:00", None),
    ("2024-06-15 12:00:00", None),
    ("2024-06-15 13:00:00", 200.0),
)


def test_null_is_missing_in_slots():
    # 10-11: only 400 known; 11-12: both null; 12-13: only 200; 13-14: 200
    assert list(slot_values(NULLS).values()) == [400.0, None, 200.0, 200.0]


def test_null_power_now_is_none():
    now = datetime(2024, 6, 15, 11, 15, tzinfo=PRAGUE)
    assert NULLS.get_power_now(now, P) is None
    assert NULLS.get_forecast("2024-06-15 11:00:00") is None


def test_null_ignored_in_sums_and_wh_hours():
    assert NULLS.get_kwh_for_date("2024-06-15", UNIT, PRAGUE) == pytest.approx(0.8)
    now = datetime(2024, 6, 15, 10, 0, tzinfo=PRAGUE)
    assert NULLS.get_kwh_remaining_today(now, UNIT) == pytest.approx(0.8)
    wh = NULLS.compute_wh_hours_utc(UNIT, PRAGUE)
    assert "2024-06-15T09:00:00+00:00" not in wh
    assert sum(wh.values()) == pytest.approx(800.0)


def test_all_null_data():
    data = fd(("2024-06-15 10:00:00", None))
    assert data.compute_wh_hours_utc(UNIT, PRAGUE) == {}
    assert data.get_kwh_for_date("2024-06-15", UNIT, PRAGUE) == 0.0
    assert not data.covers(datetime(2024, 6, 15, 10, 30, tzinfo=PRAGUE))


# --- DST changes ---------------------------------------------------------


def test_spring_forward_without_0200_label():
    # 2024-03-31 Prague: 01:00 CET -> 03:00 CEST is one real hour
    data = fd(
        ("2024-03-31 01:00:00", 10.0),
        ("2024-03-31 03:00:00", 30.0),
        ("2024-03-31 04:00:00", 50.0),
    )
    assert slot_values(data) == {
        "2024-03-31T00:00:00+00:00": pytest.approx(20.0),
        "2024-03-31T01:00:00+00:00": pytest.approx(40.0),
        "2024-03-31T02:00:00+00:00": pytest.approx(50.0),
    }
    now = datetime(2024, 3, 31, 1, 30, tzinfo=PRAGUE)
    assert data.get_power_now(now, UNIT) == pytest.approx(20.0)
    assert data.get_kwh_remaining_today(now, UNIT) == pytest.approx(0.1)  # 10+40+50


def test_spring_forward_nonexistent_label_does_not_drop_energy():
    # 02:00 does not exist on 2024-03-31; it lands on the same UTC hour as 03:00
    data = fd(("2024-03-31 02:00:00", 10.0), ("2024-03-31 03:00:00", 20.0))
    result = data.compute_wh_hours_utc(UNIT, PRAGUE)
    assert sum(result.values()) == pytest.approx(30.0)


def test_fall_back_with_repeated_0200_label():
    # 2024-10-27 Prague: 02:00 occurs twice (CEST, then CET)
    data = fd(
        ("2024-10-27 01:00:00", 10.0),
        ("2024-10-27 02:00:00", 20.0),
        ("2024-10-27 02:00:00", 40.0),
        ("2024-10-27 03:00:00", 60.0),
    )
    assert slot_values(data) == {
        "2024-10-26T23:00:00+00:00": pytest.approx(15.0),
        "2024-10-27T00:00:00+00:00": pytest.approx(30.0),
        "2024-10-27T01:00:00+00:00": pytest.approx(50.0),
        "2024-10-27T02:00:00+00:00": pytest.approx(60.0),
    }
    second_0230 = datetime(2024, 10, 27, 2, 30, fold=1, tzinfo=PRAGUE)
    assert data.get_power_now(second_0230, UNIT) == pytest.approx(50.0)
    # half of 50 + 60
    assert data.get_kwh_remaining_today(second_0230, UNIT) == pytest.approx(0.085)
    assert data.get_kwh_for_date("2024-10-27", UNIT, PRAGUE) == pytest.approx(0.155)


def test_fall_back_with_single_0200_label():
    # 02:00 sent once: 02:00 (fold=0, CEST) -> 03:00 CET is one clock hour
    data = fd(
        ("2024-10-27 02:00:00", 20.0),
        ("2024-10-27 03:00:00", 60.0),
    )
    assert slot_values(data) == {
        "2024-10-27T00:00:00+00:00": pytest.approx(40.0),
        "2024-10-27T02:00:00+00:00": pytest.approx(60.0),
    }


# --- coverage (used by the coordinator's stale-data fallback) ------------


def test_covers():
    assert DAY.covers(datetime(2024, 6, 15, 12, 59, tzinfo=PRAGUE))
    assert not DAY.covers(datetime(2024, 6, 15, 13, 0, tzinfo=PRAGUE))
    assert not DAY.covers(datetime(2024, 6, 15, 9, 59, tzinfo=PRAGUE))


def test_per_string_getters():
    params = PVParams(
        strings=(PVString(3.0, string_id="a"), PVString(2.0, string_id="b")),
        performance_ratio=0.8,
    )
    now = datetime(2024, 6, 15, 10, 37, tzinfo=PRAGUE)
    assert DAY.get_power_now(now, params, "a") == pytest.approx(600 * 2.4)
    assert DAY.get_plane_irradiance_now(now, params, "b") == pytest.approx(600)
    assert DAY.get_kwh_for_date("2024-06-15", params, PRAGUE, "b") == pytest.approx(4.0)
    morning = datetime(2024, 6, 15, 6, 0, tzinfo=PRAGUE)
    assert DAY.get_kwh_remaining_today(morning, params, "a") == pytest.approx(6.0)
    assert DAY.get_kwh_for_date("2024-06-15", params, PRAGUE) == pytest.approx(10.0)
