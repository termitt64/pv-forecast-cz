# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""
Solar geometry and transposition of horizontal irradiance to a tilted plane.

The PV Forecast API gives the hourly mean global irradiance on the horizontal
plane (GHI). A PV string with a tilt and an azimuth receives a different
irradiance (plane of array, POA). The conversion is the usual chain:

1. Sun position (NOAA general solar position equations, ~0.5 deg).
2. Decomposition of GHI into beam and diffuse parts (Erbs, 1982), using the
   clearness index of the hour.
3. Transposition to the tilted plane (Hay-Davies sky diffuse, isotropic
   ground reflection).

The geometry is integrated over the hour (sampled every 5 minutes), so hours
around sunrise and sunset are handled without the spikes a single mid-hour
sun position gives. A horizontal plane always gets exactly the GHI.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

SOLAR_CONSTANT = 1367.0  # W/m2
DEFAULT_ALBEDO = 0.2
SAMPLES_PER_HOUR = 12
# Cap of the beam ratio tilted/horizontal over an hour. Close to the horizon
# the ratio grows without bound while the forecast itself is least reliable.
MAX_BEAM_RATIO = 5.0
_MIN_COS_ZENITH_SUM = 1e-6


@dataclass(frozen=True)
class SunSample:
    """Unit vector to the sun in local east/north/up coordinates."""

    east: float
    north: float
    up: float


@dataclass(frozen=True)
class HourGeometry:
    """Sun positions over one hour and the hour's extraterrestrial irradiance."""

    samples: tuple[SunSample, ...]
    extraterrestrial_horizontal: float  # hour mean, W/m2

    def beam_ratio(self, tilt_deg: float, azimuth_deg: float) -> float:
        """Return hour-integrated beam ratio tilted/horizontal (Rb)."""
        normal = _plane_normal(tilt_deg, azimuth_deg)
        horizontal = 0.0
        tilted = 0.0
        for s in self.samples:
            if s.up <= 0.0:
                continue
            horizontal += s.up
            tilted += max(
                0.0, s.east * normal[0] + s.north * normal[1] + s.up * normal[2]
            )
        if horizontal < _MIN_COS_ZENITH_SUM:
            return 0.0
        return min(tilted / horizontal, MAX_BEAM_RATIO)

    def transpose(
        self,
        ghi: float,
        tilt_deg: float,
        azimuth_deg: float,
        albedo: float = DEFAULT_ALBEDO,
    ) -> float:
        """Return plane-of-array irradiance (W/m2) for the hour mean GHI."""
        if ghi <= 0.0:
            return 0.0
        if tilt_deg <= 0.0:
            return ghi

        diffuse, beam_horizontal = self._decompose(ghi)
        rb = self.beam_ratio(tilt_deg, azimuth_deg)
        cos_tilt = math.cos(math.radians(tilt_deg))

        anisotropy = (
            min(beam_horizontal / self.extraterrestrial_horizontal, 1.0)
            if self.extraterrestrial_horizontal > 0.0
            else 0.0
        )
        beam = beam_horizontal * rb
        sky = diffuse * (anisotropy * rb + (1.0 - anisotropy) * (1.0 + cos_tilt) / 2)
        ground = ghi * albedo * (1.0 - cos_tilt) / 2
        # A forecast GHI above what the sun can give (kt clipped to 1) would
        # otherwise be multiplied up by the beam ratio at low sun.
        return min(max(beam + sky + ground, 0.0), SOLAR_CONSTANT)

    def _decompose(self, ghi: float) -> tuple[float, float]:
        """Split GHI into (diffuse, beam on horizontal) with the Erbs model."""
        if self.extraterrestrial_horizontal <= 0.0:
            return ghi, 0.0  # sun below the horizon all hour: all diffuse
        kt = min(ghi / self.extraterrestrial_horizontal, 1.0)
        if kt <= 0.22:  # noqa: PLR2004 Erbs model breakpoints
            fraction = 1.0 - 0.09 * kt
        elif kt <= 0.80:  # noqa: PLR2004
            fraction = (
                0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
            )
        else:
            fraction = 0.165
        diffuse = ghi * fraction
        return diffuse, ghi - diffuse


def _plane_normal(tilt_deg: float, azimuth_deg: float) -> tuple[float, float, float]:
    """Return the panel normal (east, north, up); azimuth 0 = N, 90 = E, 180 = S."""
    tilt = math.radians(tilt_deg)
    azimuth = math.radians(azimuth_deg)
    return (
        math.sin(tilt) * math.sin(azimuth),
        math.sin(tilt) * math.cos(azimuth),
        math.cos(tilt),
    )


def sun_vector(when: datetime, latitude: float, longitude: float) -> SunSample:
    """Return the unit vector to the sun at an aware datetime."""
    utc = when.astimezone(UTC)
    day_of_year = utc.timetuple().tm_yday
    hours = utc.hour + utc.minute / 60 + utc.second / 3600
    gamma = 2 * math.pi / 365 * (day_of_year - 1 + (hours - 12) / 24)

    eq_time = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    declination = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    true_solar_minutes = hours * 60 + eq_time + 4 * longitude
    hour_angle = math.radians(true_solar_minutes / 4 - 180)  # > 0 afternoon
    lat = math.radians(latitude)

    return SunSample(
        east=-math.cos(declination) * math.sin(hour_angle),
        north=math.sin(declination) * math.cos(lat)
        - math.cos(declination) * math.cos(hour_angle) * math.sin(lat),
        up=math.sin(declination) * math.sin(lat)
        + math.cos(declination) * math.cos(hour_angle) * math.cos(lat),
    )


@lru_cache(maxsize=512)
def hour_geometry(
    start_utc: datetime, latitude: float, longitude: float
) -> HourGeometry:
    """Return the sun geometry of the hour start_utc..start_utc + 1 h."""
    step = timedelta(hours=1) / SAMPLES_PER_HOUR
    samples = tuple(
        sun_vector(start_utc + step * (i + 0.5), latitude, longitude)
        for i in range(SAMPLES_PER_HOUR)
    )
    day_of_year = start_utc.astimezone(UTC).timetuple().tm_yday
    normal_irradiance = SOLAR_CONSTANT * (
        1 + 0.033 * math.cos(2 * math.pi * day_of_year / 365)
    )
    mean_up = sum(max(s.up, 0.0) for s in samples) / SAMPLES_PER_HOUR
    return HourGeometry(
        samples=samples, extraterrestrial_horizontal=normal_irradiance * mean_up
    )
