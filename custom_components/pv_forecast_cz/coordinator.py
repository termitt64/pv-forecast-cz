# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""DataUpdateCoordinator for PV Forecast intregration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    PVForecastApiClientAuthenticationError,
    PVForecastApiClientError,
)
from .forecast_data import ForecastData

if TYPE_CHECKING:
    from .data import PVForecastConfigEntry


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class PVForecastDataUpdateCoordinator(DataUpdateCoordinator[ForecastData]):
    """Class to manage fetching data from the API."""

    config_entry: PVForecastConfigEntry

    async def _async_update_data(self) -> ForecastData:
        """Update data via library."""
        try:
            return await self.config_entry.runtime_data.client.async_get_data()
        except PVForecastApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(exception) from exception
        except PVForecastApiClientError as exception:
            raise UpdateFailed(exception) from exception
