# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Data classes for PV Forecast integration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE

from .const import (
    CONF_AZIMUTH,
    CONF_INVERTER_LIMIT_KW,
    CONF_PANEL_COUNT,
    CONF_PANEL_POWER_WP,
    CONF_PERFORMANCE_RATIO,
    CONF_TILT,
    DEFAULT_AZIMUTH,
    DEFAULT_PERFORMANCE_RATIO,
    SUBENTRY_TYPE_STRING,
)
from .solar import hour_geometry

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
SLOT_LENGTH = timedelta(hours=1)


@dataclass(frozen=True)
class PVString:
    """One PV string: panels sharing a tilt and an azimuth."""

    kwp: float
    tilt: float = 0.0  # degrees, 0 = horizontal
    azimuth: float = DEFAULT_AZIMUTH  # degrees, 0 = N, 90 = E, 180 = S
    string_id: str = ""  # config subentry id


@dataclass(frozen=True)
class PVParams:
    """Physical PV system parameters for irradiance to power conversion."""

    strings: tuple[PVString, ...]
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO
    ac_limit_kw: float | None = None
    latitude: float = 50.0
    longitude: float = 14.5

    @property
    def kwp(self) -> float:
        """Return the total DC peak power of all strings."""
        return sum(s.kwp for s in self.strings)

    def plane_irradiance(self, irradiance: float, start_utc: datetime) -> list[float]:
        """Return plane-of-array irradiance (W/m2) per string, in string order."""
        if irradiance <= 0.0:
            return [0.0] * len(self.strings)
        geometry = None
        result: list[float] = []
        for string in self.strings:
            if string.tilt <= 0.0:
                result.append(irradiance)
                continue
            if geometry is None:
                geometry = hour_geometry(
                    start_utc.astimezone(UTC), self.latitude, self.longitude
                )
            result.append(geometry.transpose(irradiance, string.tilt, string.azimuth))
        return result

    def string_powers_w(self, irradiance: float, start_utc: datetime) -> list[float]:
        """
        Return AC power (W) per string, in string order, for one hour.

        irradiance is the hour mean on the horizontal plane; each string gets
        it transposed to its own plane. When the sum exceeds the inverter
        limit, every string is scaled by the same factor, so the per-string
        values always add up to the clipped total.
        """
        powers = [
            max(poa * string.kwp * self.performance_ratio, 0.0)
            for poa, string in zip(
                self.plane_irradiance(irradiance, start_utc), self.strings, strict=True
            )
        ]
        total = sum(powers)
        if self.ac_limit_kw is not None and total > self.ac_limit_kw * 1000.0:
            scale = self.ac_limit_kw * 1000.0 / total
            powers = [power * scale for power in powers]
        return powers

    def power_w(
        self, irradiance: float, start_utc: datetime, string_id: str | None = None
    ) -> float:
        """Return AC power (W) of the system, or of one string if string_id."""
        powers = self.string_powers_w(irradiance, start_utc)
        if string_id is None:
            return sum(powers)
        return sum(
            power
            for power, string in zip(powers, self.strings, strict=True)
            if string.string_id == string_id
        )

    def string_plane_irradiance(
        self, irradiance: float, start_utc: datetime, string_id: str
    ) -> float | None:
        """Return plane-of-array irradiance (W/m2) of one string."""
        for poa, string in zip(
            self.plane_irradiance(irradiance, start_utc), self.strings, strict=True
        ):
            if string.string_id == string_id:
                return poa
        return None


def string_from_subentry(data: Mapping[str, Any], string_id: str = "") -> PVString:
    """Build a PVString from a PV string subentry's data."""
    return PVString(
        string_id=string_id,
        kwp=int(data[CONF_PANEL_COUNT]) * float(data[CONF_PANEL_POWER_WP]) / 1000.0,
        tilt=float(data.get(CONF_TILT, 0.0)),
        azimuth=float(data.get(CONF_AZIMUTH, DEFAULT_AZIMUTH)),
    )


def resolve_pv_params(entry: ConfigEntry) -> PVParams | None:
    """Return PV params of a config entry, None if it has no PV string."""
    strings = tuple(
        string_from_subentry(subentry.data, subentry.subentry_id)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_TYPE_STRING
    )
    if not strings:
        return None
    options = entry.options
    limit = options.get(CONF_INVERTER_LIMIT_KW)
    return PVParams(
        strings=strings,
        performance_ratio=float(
            options.get(CONF_PERFORMANCE_RATIO, DEFAULT_PERFORMANCE_RATIO)
        ),
        ac_limit_kw=float(limit) if limit is not None else None,
        latitude=float(entry.data[CONF_LATITUDE]),
        longitude=float(entry.data[CONF_LONGITUDE]),
    )


@dataclass(frozen=True)
class EnergySlot:
    """Forecast for one real hour, start..start + 1 h."""

    label: str  # API label of the slot start, local wall-clock time
    start: datetime  # aware, in the local time zone
    irradiance: float | None  # mean W/m2 over the hour, None if unknown

    @property
    def start_utc(self) -> datetime:
        """Return the start of the slot in UTC."""
        return self.start.astimezone(UTC)

    @property
    def end_utc(self) -> datetime:
        """Return the end of the slot in UTC (one real hour, also on DST days)."""
        return self.start_utc + SLOT_LENGTH


def _parse(raw: str) -> list[tuple[str, float | None]]:
    """Parse the API JSON (list of [time, value] pairs, or an object)."""
    parsed = json.loads(raw)
    items = parsed.items() if isinstance(parsed, dict) else parsed
    return [
        (str(time_str), None if value is None else float(value))
        for time_str, value in items
    ]


def _adjacent(
    naive: datetime, next_naive: datetime, start: datetime, next_start: datetime
) -> bool:
    """
    Return True if the next label is the next hour.

    One hour later on the clock or in real time: on DST change days the two
    differ (spring 01:00 -> 03:00 is one real hour; autumn 02:00 -> 03:00 is
    one clock hour when the API sends 02:00 only once).
    """
    real = next_start.astimezone(UTC) - start.astimezone(UTC)
    return real > timedelta(0) and SLOT_LENGTH in (next_naive - naive, real)


class ForecastData:
    """Data class for PV Forecast integration."""

    def __init__(self, data: str) -> None:
        """Initialize instance from the API JSON."""
        self._series = _parse(data)
        self._data = dict(self._series)

    def get_forecast(self, time: str) -> float | None:
        """Return forecast for given datetime (YYYY-MM-dd HH:mm:ss)."""
        return self._data.get(time)

    def as_attributes(self) -> dict[str, float | None]:
        """Return dictionary in Hour:forecast format."""
        return self._data

    def slots(self, tz: tzinfo) -> list[EnergySlot]:
        """
        Return hourly energy slots, start..start + 1 h, in API order.

        API labels are centred: label h is the mean irradiance around h, not
        over h..h+1. The slot starting at label h is therefore the mean of
        labels h and h+1; at the end of the data (or across a gap) label h is
        used alone. Null values are missing and are left out of the mean.

        Labels are local wall-clock time (dst=1). A label that repeats in the
        autumn fall-back hour gets fold=1 the second time. A label that does
        not exist in spring resolves with fold=0.
        """
        naives: list[datetime] = []
        starts: list[datetime] = []
        previous_label = None
        for label, _ in self._series:
            naive = datetime.strptime(label, TIME_FORMAT)  # noqa: DTZ007 local wall-clock label
            naives.append(naive)
            starts.append(naive.replace(tzinfo=tz, fold=int(label == previous_label)))
            previous_label = label

        result: list[EnergySlot] = []
        for i, (label, value) in enumerate(self._series):
            values = [value]
            if i + 1 < len(self._series) and _adjacent(
                naives[i], naives[i + 1], starts[i], starts[i + 1]
            ):
                values.append(self._series[i + 1][1])
            known = [v for v in values if v is not None]
            result.append(
                EnergySlot(
                    label=label,
                    start=starts[i],
                    irradiance=sum(known) / len(known) if known else None,
                )
            )
        return result

    def covers(self, now: datetime) -> bool:
        """Return True if some slot with a known value contains now."""
        return self._slot_at(now) is not None

    def _slot_at(self, now: datetime) -> EnergySlot | None:
        now_utc = now.astimezone(UTC)
        for slot in self.slots(now.tzinfo or UTC):
            if slot.irradiance is not None and slot.start_utc <= now_utc < slot.end_utc:
                return slot
        return None

    def get_power_now(
        self, now_local: datetime, params: PVParams, string_id: str | None = None
    ) -> float | None:
        """Return forecast AC power (W) for the slot containing now_local."""
        slot = self._slot_at(now_local)
        if slot is None:
            return None
        return params.power_w(slot.irradiance, slot.start_utc, string_id)

    def get_plane_irradiance_now(
        self, now_local: datetime, params: PVParams, string_id: str
    ) -> float | None:
        """Return forecast irradiance (W/m2) on one string's plane, slot of now."""
        slot = self._slot_at(now_local)
        if slot is None:
            return None
        return params.string_plane_irradiance(
            slot.irradiance, slot.start_utc, string_id
        )

    def get_kwh_for_date(
        self,
        date_prefix: str,
        params: PVParams,
        tz: tzinfo,
        string_id: str | None = None,
    ) -> float:
        """Return forecast kWh for slots starting on a local date."""
        return (
            sum(
                params.power_w(slot.irradiance, slot.start_utc, string_id)
                for slot in self.slots(tz)
                if slot.irradiance is not None and slot.label.startswith(date_prefix)
            )
            / 1000.0
        )

    def get_kwh_remaining_today(
        self, now_local: datetime, params: PVParams, string_id: str | None = None
    ) -> float:
        """Return forecast kWh from now_local to end of day, current slot prorated."""
        date_prefix = now_local.strftime("%Y-%m-%d")
        now_utc = now_local.astimezone(UTC)
        total_wh = 0.0
        for slot in self.slots(now_local.tzinfo or UTC):
            if slot.irradiance is None or not slot.label.startswith(date_prefix):
                continue
            if now_utc >= slot.end_utc:
                continue
            fraction = (
                1.0
                if now_utc <= slot.start_utc
                else (slot.end_utc - now_utc) / SLOT_LENGTH
            )
            total_wh += (
                params.power_w(slot.irradiance, slot.start_utc, string_id) * fraction
            )
        return total_wh / 1000.0

    def compute_wh_hours_utc(self, params: PVParams, tz: tzinfo) -> dict[str, float]:
        """
        Return {utc_iso_timestamp_of_slot_start: Wh}, null hours left out.

        A nonexistent spring-forward label can land on the same UTC hour as the
        next one; values are summed so no energy is dropped.
        """
        result: dict[str, float] = {}
        for slot in self.slots(tz):
            if slot.irradiance is None:
                continue
            key = slot.start_utc.isoformat()
            result[key] = result.get(key, 0.0) + params.power_w(
                slot.irradiance, slot.start_utc
            )
        return result
