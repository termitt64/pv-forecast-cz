# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Sensor platform for PV Forecast."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.components.sensor.const import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfEnergy, UnitOfIrradiance, UnitOfPower
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .entity import PVForecastEntity
from .forecast_data import resolve_pv_params

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import PVForecastDataUpdateCoordinator
    from .data import PVForecastConfigEntry

KEY_IRRADIANCE_NOW = "photo_energy_forecast_now"
KEY_POWER_NOW = "power_production_now"
KEY_ENERGY_TODAY = "energy_production_today"
KEY_ENERGY_TODAY_REMAINING = "energy_production_today_remaining"
KEY_ENERGY_TOMORROW = "energy_production_tomorrow"

# Forecast totals are not meters, so energy sensors carry no state_class
# (HA only allows total/total_increasing for the energy device class).
ENTITY_DESCRIPTIONS = (
    SensorEntityDescription(
        key=KEY_IRRADIANCE_NOW,
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        name="Current irradiance forecast",
        icon="mdi:solar-power",
    ),
    SensorEntityDescription(
        key=KEY_POWER_NOW,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        name="Power production now",
        icon="mdi:solar-power",
    ),
    SensorEntityDescription(
        key=KEY_ENERGY_TODAY,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        name="Energy production today",
        icon="mdi:solar-power",
    ),
    SensorEntityDescription(
        key=KEY_ENERGY_TODAY_REMAINING,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        name="Energy production today remaining",
        icon="mdi:solar-power",
    ),
    SensorEntityDescription(
        key=KEY_ENERGY_TOMORROW,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        name="Energy production tomorrow",
        icon="mdi:solar-power",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001 Unused function argument: `hass`
    entry: PVForecastConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    async_add_entities(
        PVForecastSensor(
            coordinator=entry.runtime_data.coordinator,
            entity_description=entity_description,
        )
        for entity_description in ENTITY_DESCRIPTIONS
    )


class PVForecastSensor(PVForecastEntity, SensorEntity):
    """PV Forecast Sensor class."""

    def __init__(
        self,
        coordinator: PVForecastDataUpdateCoordinator,
        entity_description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor class."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        # The irradiance sensor keeps the bare entry_id it has always had so
        # existing entity registry entries are not orphaned.
        if entity_description.key != KEY_IRRADIANCE_NOW:
            self._attr_unique_id = (
                f"{coordinator.config_entry.entry_id}_{entity_description.key}"
            )

    async def async_added_to_hass(self) -> None:
        """Refresh state on the clock, not only when the coordinator polls."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._handle_clock_tick, minute=range(0, 60, 5), second=0
            )
        )

    @callback
    def _handle_clock_tick(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:  # noqa: PLR0911
        """Return the native value of the sensor."""
        data = self.coordinator.data
        now_local = dt_util.now()
        key = self.entity_description.key

        if key == KEY_IRRADIANCE_NOW:
            return data.get_forecast(now_local.strftime("%Y-%m-%d %H:00:00"))

        entry = self.coordinator.config_entry
        params = resolve_pv_params(entry.data, entry.options)
        if params is None:
            return None

        if key == KEY_POWER_NOW:
            return data.get_power_now(now_local, params)
        if key == KEY_ENERGY_TODAY:
            return data.get_kwh_for_date(
                now_local.strftime("%Y-%m-%d"), params, now_local.tzinfo
            )
        if key == KEY_ENERGY_TODAY_REMAINING:
            return data.get_kwh_remaining_today(now_local, params)
        if key == KEY_ENERGY_TOMORROW:
            tomorrow = (now_local + timedelta(days=1)).strftime("%Y-%m-%d")
            return data.get_kwh_for_date(tomorrow, params, now_local.tzinfo)
        return None

    @property
    def extra_state_attributes(self) -> dict | None:
        """Hourly irradiance (raw API labels) on the irradiance sensor only."""
        if self.entity_description.key == KEY_IRRADIANCE_NOW:
            return self.coordinator.data.as_attributes()
        return None
