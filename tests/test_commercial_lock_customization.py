"""Verify the commercial lock temperature range endpoint."""

import json

from mill_local import CommercialLockCustomization, Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/commercial-lock-customization"


async def test_fetch_commercial_lock_customization(mocked_response, client_session):
    """The getter maps the device fields to CommercialLockCustomization."""
    response = load_fixture("gen4_panel/commercial_lock_customization_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_commercial_lock_customization() == (
        CommercialLockCustomization(
            enabled=False, min_temperature=23, max_temperature=21
        )
    )

    mocked_response.assert_called_once_with(method="GET", url=URL)


async def test_set_commercial_lock_customization(mocked_response, client_session):
    """The setter maps the arguments to the device field names."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_commercial_lock_customization(
        enabled=True, min_temperature=18, max_temperature=21
    )
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps(
            {
                "enabled": True,
                "min_allowed_temp_in_commercial_lock": 18,
                "max_allowed_temp_in_commercial_lock": 21,
            }
        ),
    )
