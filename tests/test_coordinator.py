# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Tests for the coordinator's polling interval and stale-data fallback."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.pv_forecast_cz.api import (
    PVForecastApiClientAuthenticationError,
    PVForecastApiClientCommunicationError,
)
from custom_components.pv_forecast_cz.const import UPDATE_INTERVAL
from custom_components.pv_forecast_cz.coordinator import (
    PVForecastDataUpdateCoordinator,
)
from custom_components.pv_forecast_cz.forecast_data import ForecastData

PRAGUE = ZoneInfo("Europe/Prague")
OLD = ForecastData('[["2024-06-15 10:00:00", 400.0], ["2024-06-15 11:00:00", 800.0]]')
NEW = ForecastData('[["2024-06-15 10:00:00", 500.0]]')


def _coordinator(data, side_effect=None):
    coordinator = MagicMock()
    coordinator.data = data
    coordinator.config_entry.runtime_data.client.async_get_data = AsyncMock(
        return_value=NEW, side_effect=side_effect
    )
    return coordinator


async def _update(coordinator, now):
    with patch(
        "custom_components.pv_forecast_cz.coordinator.dt_util.now", return_value=now
    ):
        return await PVForecastDataUpdateCoordinator._async_update_data(coordinator)


def test_update_interval_is_three_hours():
    assert timedelta(hours=3) == UPDATE_INTERVAL


async def test_success_returns_new_data():
    now = datetime(2024, 6, 15, 10, 30, tzinfo=PRAGUE)
    assert await _update(_coordinator(OLD), now) is NEW


async def test_failure_keeps_old_data_while_it_covers_now():
    coordinator = _coordinator(OLD, PVForecastApiClientCommunicationError("down"))
    now = datetime(2024, 6, 15, 11, 59, tzinfo=PRAGUE)
    assert await _update(coordinator, now) is OLD


async def test_failure_raises_when_old_data_is_stale():
    coordinator = _coordinator(OLD, PVForecastApiClientCommunicationError("down"))
    with pytest.raises(UpdateFailed):
        await _update(coordinator, datetime(2024, 6, 15, 12, 0, tzinfo=PRAGUE))


async def test_failure_raises_without_old_data():
    coordinator = _coordinator(None, PVForecastApiClientCommunicationError("down"))
    with pytest.raises(UpdateFailed):
        await _update(coordinator, datetime(2024, 6, 15, 10, 30, tzinfo=PRAGUE))


async def test_auth_failure_is_not_masked_by_old_data():
    coordinator = _coordinator(OLD, PVForecastApiClientAuthenticationError("key"))
    with pytest.raises(ConfigEntryAuthFailed):
        await _update(coordinator, datetime(2024, 6, 15, 10, 30, tzinfo=PRAGUE))
