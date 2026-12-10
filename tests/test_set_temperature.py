"""Verify reading and setting the set temperature per temperature type."""

import json

import pytest

from mill_local import Mill, TemperatureType

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/set-temperature"


@pytest.mark.parametrize("temperature_type", list(TemperatureType))
async def test_fetch_target_temperature(
    mocked_response, client_session, temperature_type
):
    """The temperature type goes in the JSON body of the GET request."""
    response = load_fixture(
        f"gen4_panel/set_temperature_{temperature_type.value.lower()}_response.json"
    )
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_target_temperature(temperature_type) == response["value"]
    mocked_response.assert_called_once_with(
        method="GET", url=URL, data=json.dumps({"type": temperature_type.value})
    )


async def test_fetch_target_temperature_defaults_to_normal(
    mocked_response, client_session
):
    """Without a type, the Normal set temperature is read."""
    response = load_fixture("gen4_panel/set_temperature_normal_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_target_temperature() == 20

    mocked_response.assert_called_once_with(
        method="GET", url=URL, data=json.dumps({"type": "Normal"})
    )


@pytest.mark.parametrize("temperature_type", list(TemperatureType))
async def test_set_target_temperature(
    mocked_response, client_session, temperature_type
):
    """The setter sends the selected type with the value."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_target_temperature(21.5, temperature_type)
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps({"type": temperature_type.value, "value": 21.5}),
    )
