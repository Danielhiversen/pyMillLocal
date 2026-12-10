"""Verify the vacation mode endpoint."""

import json

import pytest

from mill_local import Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/vacation-mode"


async def test_fetch_vacation_mode(mocked_response, client_session):
    """The getter returns the device response unchanged."""
    response = load_fixture("gen4_panel/vacation_mode_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_vacation_mode() == response
    mocked_response.assert_called_once_with(method="GET", url=URL)


@pytest.mark.parametrize("start, end", [(29000000, 29001440), (0, 0)])
async def test_set_vacation_mode(mocked_response, client_session, start, end):
    """The setter sends both timestamps."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_vacation_mode(start, end)
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps({"start_timestamp": start, "end_timestamp": end}),
    )
