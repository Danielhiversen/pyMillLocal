"""Verify the vacation mode endpoint."""

import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from mill_local import Mill, VacationMode

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/vacation-mode"
START = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
END = datetime(2027, 1, 8, 12, 0, tzinfo=UTC)
# Unix time in minutes of START and END
START_MINUTES = 29980080
END_MINUTES = 29990160


async def test_fetch_vacation_mode_off(mocked_response, client_session):
    """A device value of 0 means vacation mode is off."""
    response = load_fixture("gen4_panel/vacation_mode_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_vacation_mode() == VacationMode(start=None, end=None)
    mocked_response.assert_called_once_with(method="GET", url=URL)


async def test_fetch_vacation_mode_period(mocked_response, client_session):
    """Device minutes become UTC datetimes."""
    mocked_response.get(
        URL,
        payload={
            "start_timestamp": START_MINUTES,
            "end_timestamp": END_MINUTES,
            "status": "ok",
        },
    )
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_vacation_mode() == VacationMode(start=START, end=END)


@pytest.mark.parametrize("offset", [timedelta(0), timedelta(hours=1)])
async def test_set_vacation_mode(mocked_response, client_session, offset):
    """The setter sends Unix time in minutes, in any time zone."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)
    zone = timezone(offset)

    await mill.set_vacation_mode(START.astimezone(zone), END.astimezone(zone))
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps(
            {"start_timestamp": START_MINUTES, "end_timestamp": END_MINUTES}
        ),
    )


async def test_naive_datetime_never_calls_device(mocked_response, client_session):
    """Times without a time zone are ambiguous, so they are rejected."""
    mill = Mill(ADDRESS, client_session)
    with pytest.raises(ValueError, match="time zone"):
        await mill.set_vacation_mode(datetime(2027, 1, 1), END)
    assert mocked_response.calls == []


async def test_disable_vacation_mode(mocked_response, client_session):
    """Turning vacation mode off sends 0 for both times."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.disable_vacation_mode()
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps({"start_timestamp": 0, "end_timestamp": 0}),
    )
