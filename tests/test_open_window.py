"""Verify the open-window detection endpoint."""

import json
from datetime import timedelta

from mill_local import Mill, OpenWindowSettings

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/open-window"


async def test_fetch_open_window(mocked_response, client_session):
    """The getter maps the device fields to OpenWindowSettings."""
    response = load_fixture("gen4_panel/open_window_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_open_window() == OpenWindowSettings(
        enabled=True,
        active=False,
        drop_temperature_threshold=5,
        drop_time_range=timedelta(minutes=15),
        increase_temperature_threshold=3,
        increase_time_range=timedelta(minutes=15),
        max_time=timedelta(hours=1),
    )
    mocked_response.assert_called_once_with(method="GET", url=URL)


async def test_set_open_window(mocked_response, client_session):
    """The setter always sends every setting."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_open_window(
        enabled=True,
        drop_temperature_threshold=4,
        drop_time_range=timedelta(minutes=15),
        increase_temperature_threshold=3,
        increase_time_range=timedelta(minutes=15),
        max_time=timedelta(hours=1),
    )
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps(
            {
                "enabled": True,
                "drop_temperature_threshold": 4,
                "drop_time_range": 900,
                "increase_temperature_threshold": 3,
                "increase_time_range": 900,
                "max_time": 3600,
            }
        ),
    )
