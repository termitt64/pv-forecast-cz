# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for sun geometry and transposition to tilted PV strings."""

import math
from datetime import UTC, datetime

import pytest

from custom_components.pv_forecast_cz.forecast_data import PVParams, PVString
from custom_components.pv_forecast_cz.solar import hour_geometry, sun_vector

LAT, LON = 50.08, 14.42  # Prague
SUMMER_NOON = datetime(2024, 6, 21, 10, 30, tzinfo=UTC)  # hour around solar noon
WINTER_NOON = datetime(2024, 12, 21, 10, 30, tzinfo=UTC)
SUMMER_MORNING = datetime(2024, 6, 21, 5, 0, tzinfo=UTC)  # 07:00 CEST
SUMMER_EVENING = datetime(2024, 6, 21, 16, 0, tzinfo=UTC)  # 18:00 CEST
NIGHT = datetime(2024, 6, 21, 22, 0, tzinfo=UTC)


def elevation(when: datetime) -> float:
    return math.degrees(math.asin(sun_vector(when, LAT, LON).up))


def test_sun_elevation_at_solar_noon():
    # 90 - latitude +/- declination (23.44 deg)
    assert elevation(datetime(2024, 6, 21, 11, 2, tzinfo=UTC)) == pytest.approx(
        63.4, abs=0.5
    )
    assert elevation(datetime(2024, 12, 21, 10, 57, tzinfo=UTC)) == pytest.approx(
        16.5, abs=0.5
    )


def test_sun_is_east_in_the_morning_and_south_at_noon():
    morning = sun_vector(SUMMER_MORNING, LAT, LON)
    noon = sun_vector(datetime(2024, 6, 21, 11, 2, tzinfo=UTC), LAT, LON)
    assert morning.east > 0
    assert noon.north < 0
    assert abs(noon.east) < 0.01


@pytest.mark.parametrize("start", [SUMMER_NOON, WINTER_NOON, SUMMER_MORNING, NIGHT])
def test_horizontal_plane_gets_ghi(start):
    geometry = hour_geometry(start, LAT, LON)
    assert geometry.transpose(500.0, 0.0, 180.0) == 500.0


def test_night_has_no_beam():
    geometry = hour_geometry(NIGHT, LAT, LON)
    assert geometry.extraterrestrial_horizontal == 0.0
    # Diffuse only: sky view (1 + cos 90) / 2 plus ground reflection
    assert geometry.transpose(10.0, 90.0, 180.0) == pytest.approx(5.0 + 1.0)
    assert geometry.transpose(0.0, 35.0, 180.0) == 0.0


def test_south_tilt_gains_in_winter_and_north_loses():
    geometry = hour_geometry(WINTER_NOON, LAT, LON)
    ghi = 300.0  # clear winter noon
    south = geometry.transpose(ghi, 60.0, 180.0)
    north = geometry.transpose(ghi, 60.0, 0.0)
    assert south > 1.8 * ghi
    assert north < 0.5 * ghi


def test_overcast_tilt_loses_a_little():
    # Low clearness: nearly all diffuse, a tilted plane sees less sky
    geometry = hour_geometry(SUMMER_NOON, LAT, LON)
    poa = geometry.transpose(100.0, 35.0, 180.0)
    assert 0.85 * 100 < poa < 1.0 * 100


def test_east_and_west_follow_the_sun():
    morning = hour_geometry(SUMMER_MORNING, LAT, LON)
    evening = hour_geometry(SUMMER_EVENING, LAT, LON)
    assert morning.transpose(400.0, 30.0, 90.0) > morning.transpose(400.0, 30.0, 270.0)
    assert evening.transpose(400.0, 30.0, 270.0) > evening.transpose(400.0, 30.0, 90.0)


def test_beam_ratio_is_capped_near_the_horizon():
    sunrise = hour_geometry(datetime(2024, 6, 21, 2, 30, tzinfo=UTC), LAT, LON)
    assert sunrise.beam_ratio(90.0, 45.0) <= 5.0


# --- PVParams with strings ----------------------------------------------


def test_split_string_equals_one_string():
    one = PVParams(strings=(PVString(5.0, 35, 180),), latitude=LAT, longitude=LON)
    two = PVParams(
        strings=(PVString(2.0, 35, 180), PVString(3.0, 35, 180)),
        latitude=LAT,
        longitude=LON,
    )
    assert one.kwp == two.kwp == 5.0
    assert two.power_w(600, SUMMER_NOON) == pytest.approx(one.power_w(600, SUMMER_NOON))


def test_strings_add_up_and_clip_together():
    east = PVString(4.0, 30, 90)
    west = PVString(4.0, 30, 270)
    both = PVParams(strings=(east, west), latitude=LAT, longitude=LON)
    only_east = PVParams(strings=(east,), latitude=LAT, longitude=LON)
    only_west = PVParams(strings=(west,), latitude=LAT, longitude=LON)
    for start in (SUMMER_MORNING, SUMMER_NOON, SUMMER_EVENING):
        assert both.power_w(500, start) == pytest.approx(
            only_east.power_w(500, start) + only_west.power_w(500, start)
        )
    clipped = PVParams(
        strings=(east, west), ac_limit_kw=2.0, latitude=LAT, longitude=LON
    )
    assert clipped.power_w(800, SUMMER_NOON) == pytest.approx(2000.0)


# --- per-string values ---------------------------------------------------

EAST = PVString(4.0, 30, 90, "east")
WEST = PVString(2.0, 30, 270, "west")
SYSTEM = PVParams(strings=(EAST, WEST), latitude=LAT, longitude=LON)
SYSTEM_CLIP = PVParams(
    strings=(EAST, WEST), ac_limit_kw=2.0, latitude=LAT, longitude=LON
)


@pytest.mark.parametrize("params", [SYSTEM, SYSTEM_CLIP])
@pytest.mark.parametrize("start", [SUMMER_MORNING, SUMMER_NOON, SUMMER_EVENING])
def test_string_values_add_up_to_total(params, start):
    total = params.power_w(500, start)
    assert params.power_w(500, start, "east") + params.power_w(
        500, start, "west"
    ) == pytest.approx(total)
    assert params.power_w(500, start, "unknown") == 0.0


def test_clipping_is_shared_in_proportion():
    unclipped = [SYSTEM.power_w(800, SUMMER_NOON, s) for s in ("east", "west")]
    clipped = [SYSTEM_CLIP.power_w(800, SUMMER_NOON, s) for s in ("east", "west")]
    assert sum(clipped) == pytest.approx(2000.0)
    assert clipped[0] / clipped[1] == pytest.approx(unclipped[0] / unclipped[1])


def test_string_plane_irradiance():
    geometry = hour_geometry(SUMMER_MORNING, LAT, LON)
    assert SYSTEM.string_plane_irradiance(400, SUMMER_MORNING, "east") == (
        pytest.approx(geometry.transpose(400, 30, 90))
    )
    assert SYSTEM.string_plane_irradiance(400, SUMMER_MORNING, "nope") is None


def test_unphysical_input_is_capped():
    # 800 W/m2 at a December noon is beyond clear sky; no plane exceeds the sun
    geometry = hour_geometry(WINTER_NOON, LAT, LON)
    assert geometry.transpose(800.0, 60.0, 180.0) <= 1367.0
