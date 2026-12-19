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
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PANEL_COUNT,
    CONF_PANEL_POWER_WP,
    CONF_SENSORS,
    DEFAULT_SENSORS,
    DOMAIN,
    SENSORS_PER_STRING,
    SENSORS_TOTAL,
    SUBENTRY_TYPE_STRING,
)
from .entity import PVForecastEntity
from .forecast_data import resolve_pv_params

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigSubentry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .coordinator import PVForecastDataUpdateCoordinator
    from .data import PVForecastConfigEntry

KEY_IRRADIANCE_NOW = "photo_energy_forecast_now"
KEY_POWER_NOW = "power_production_now"
KEY_ENERGY_TODAY = "energy_production_today"
KEY_ENERGY_TODAY_REMAINING = "energy_production_today_remaining"
KEY_ENERGY_TOMORROW = "energy_production_tomorrow"
KEY_PLANE_IRRADIANCE_NOW = "plane_irradiance_forecast_now"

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

# Per string: irradiance on the string's own plane, then the same power and
# energy sensors as the total.
STRING_ENTITY_DESCRIPTIONS = (
    SensorEntityDescription(
        key=KEY_PLANE_IRRADIANCE_NOW,
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        suggested_display_precision=0,
        name="Plane irradiance forecast",
        icon="mdi:solar-panel",
    ),
    *(d for d in ENTITY_DESCRIPTIONS if d.key != KEY_IRRADIANCE_NOW),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PVForecastConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the total and/or per-string sensors, as chosen in the options."""
    coordinator = entry.runtime_data.coordinator
    mode = entry.options.get(CONF_SENSORS, DEFAULT_SENSORS)
    wanted: set[str] = set()

    if mode != SENSORS_PER_STRING:
        totals = [
            PVForecastSensor(coordinator, description)
            for description in ENTITY_DESCRIPTIONS
        ]
        wanted.update(str(sensor.unique_id) for sensor in totals)
        async_add_entities(totals)

    if mode != SENSORS_TOTAL:
        for subentry in entry.subentries.values():
            if subentry.subentry_type != SUBENTRY_TYPE_STRING:
                continue
            sensors = [
                PVForecastStringSensor(coordinator, description, subentry)
                for description in STRING_ENTITY_DESCRIPTIONS
            ]
            wanted.update(str(sensor.unique_id) for sensor in sensors)
            async_add_entities(sensors, config_subentry_id=subentry.subentry_id)

    _async_remove_unwanted(hass, entry, wanted)


@callback
def _async_remove_unwanted(
    hass: HomeAssistant, entry: PVForecastConfigEntry, wanted: set[str]
) -> None:
    """Remove sensors (and emptied devices) of the mode or strings not in use."""
    entity_registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        if (
            entity.domain == "sensor"
            and entity.platform == DOMAIN
            and entity.unique_id not in wanted
        ):
            entity_registry.async_remove(entity.entity_id)

    device_registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        if not er.async_entries_for_device(
            entity_registry, device.id, include_disabled_entities=True
        ):
            device_registry.async_remove_device(device.id)


class PVForecastSensor(PVForecastEntity, SensorEntity):
    """PV Forecast sensor of the whole system."""

    _string_id: str | None = None  # set by string sensors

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

        params = resolve_pv_params(self.coordinator.config_entry)
        if params is None:
            return None

        string_id = self._string_id
        if key == KEY_PLANE_IRRADIANCE_NOW and string_id is not None:
            return data.get_plane_irradiance_now(now_local, params, string_id)
        if key == KEY_POWER_NOW:
            return data.get_power_now(now_local, params, string_id)
        if key == KEY_ENERGY_TODAY:
            return data.get_kwh_for_date(
                now_local.strftime("%Y-%m-%d"), params, now_local.tzinfo, string_id
            )
        if key == KEY_ENERGY_TODAY_REMAINING:
            return data.get_kwh_remaining_today(now_local, params, string_id)
        if key == KEY_ENERGY_TOMORROW:
            tomorrow = (now_local + timedelta(days=1)).strftime("%Y-%m-%d")
            return data.get_kwh_for_date(tomorrow, params, now_local.tzinfo, string_id)
        return None

    @property
    def extra_state_attributes(self) -> dict | None:
        """Hourly irradiance (raw API labels) on the irradiance sensor only."""
        if self.entity_description.key == KEY_IRRADIANCE_NOW:
            return self.coordinator.data.as_attributes()
        return None


class PVForecastStringSensor(PVForecastSensor):
    """PV Forecast sensor of one PV string, on the string's own device."""

    def __init__(
        self,
        coordinator: PVForecastDataUpdateCoordinator,
        entity_description: SensorEntityDescription,
        subentry: ConfigSubentry,
    ) -> None:
        """Initialize the sensor class."""
        super().__init__(coordinator, entity_description)
        entry_id = coordinator.config_entry.entry_id
        self._string_id = subentry.subentry_id
        self._attr_unique_id = (
            f"{entry_id}_{subentry.subentry_id}_{entity_description.key}"
        )
        self._attr_name = f"{subentry.title} {entity_description.name}"
        count = int(subentry.data[CONF_PANEL_COUNT])
        panel_wp = float(subentry.data[CONF_PANEL_POWER_WP])
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{subentry.subentry_id}")},
            name=subentry.title,
            model=f"PV string, {count} x {panel_wp:g} Wp "
            f"({count * panel_wp / 1000:.2f} kWp)",
        )

    @property
    def extra_state_attributes(self) -> dict | None:
        """No hourly attributes on string sensors."""
        return None
