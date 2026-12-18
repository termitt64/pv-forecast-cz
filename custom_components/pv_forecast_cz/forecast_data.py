# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Data classes for PV Forecast integration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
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
SLOT_LENGTH = timedelta(hours=1)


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

    def get_power_now(self, now_local: datetime, params: PVParams) -> float | None:
        """Return forecast AC power (W) for the slot containing now_local."""
        slot = self._slot_at(now_local)
        return None if slot is None else params.power_w(slot.irradiance)

    def get_kwh_for_date(self, date_prefix: str, params: PVParams, tz: tzinfo) -> float:
        """Return total forecast kWh for slots starting on a local date."""
        return (
            sum(
                params.power_w(slot.irradiance)
                for slot in self.slots(tz)
                if slot.irradiance is not None and slot.label.startswith(date_prefix)
            )
            / 1000.0
        )

    def get_kwh_remaining_today(self, now_local: datetime, params: PVParams) -> float:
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
            total_wh += params.power_w(slot.irradiance) * fraction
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
            result[key] = result.get(key, 0.0) + params.power_w(slot.irradiance)
        return result
