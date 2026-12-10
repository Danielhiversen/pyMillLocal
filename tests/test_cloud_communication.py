"""Verify the cloud communication endpoint."""

import json

import pytest

from mill_local import Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/cloud-communication"


async def test_fetch_cloud_communication(mocked_response, client_session):
    """The getter returns the device response unchanged."""
    response = load_fixture("gen4_panel/cloud_communication_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_cloud_communication() == response
    mocked_response.assert_called_once_with(method="GET", url=URL)


@pytest.mark.parametrize("enabled", [True, False])
async def test_set_cloud_communication(mocked_response, client_session, enabled):
    """The setter sends a JSON boolean."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_cloud_communication(enabled)
    mocked_response.assert_called_once_with(
        method="POST", url=URL, data=json.dumps({"value": enabled})
    )


@pytest.mark.parametrize("enabled", [0, 1, "true", "false", None])
async def test_invalid_state_never_calls_device(
    mocked_response, client_session, enabled
):
    """Truthy values that are not booleans are rejected."""
    mill = Mill(ADDRESS, client_session)
    with pytest.raises(ValueError, match="must be a boolean"):
        await mill.set_cloud_communication(enabled)
    assert mocked_response.calls == []
