"""Verify the display unit endpoint."""

import json

import pytest

from mill_local import DisplayUnit, Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/display-unit"


@pytest.mark.parametrize(
    "fixture, unit",
    [
        ("display_unit_response.json", DisplayUnit.CELSIUS),
        ("display_unit_farenheit_response.json", DisplayUnit.FAHRENHEIT),
    ],
)
async def test_fetch_display_unit(mocked_response, client_session, fixture, unit):
    """The device response maps to a DisplayUnit value."""
    response = load_fixture(f"gen4_panel/{fixture}")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    result = await mill.fetch_display_unit()
    assert result == response
    assert DisplayUnit(result["value"]) is unit
    mocked_response.assert_called_once_with(method="GET", url=URL)


@pytest.mark.parametrize(
    "unit, value",
    [(DisplayUnit.CELSIUS, "Celsius"), (DisplayUnit.FAHRENHEIT, "Farenheit")],
)
async def test_set_display_unit(mocked_response, client_session, unit, value):
    """The setter sends the firmware spelling of the unit."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_display_unit(unit)
    mocked_response.assert_called_once_with(
        method="POST", url=URL, data=json.dumps({"value": value})
    )
