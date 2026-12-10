"""Verify the predictive heating type endpoint."""

import json

import pytest

from mill_local import Mill, PredictiveHeatingType

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/predictive-heating-type"


async def test_fetch_predictive_heating_type(mocked_response, client_session):
    """The device response maps to a PredictiveHeatingType value."""
    response = load_fixture("gen4_panel/predictive_heating_type_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    result = await mill.fetch_predictive_heating_type()
    assert result == response
    assert (
        PredictiveHeatingType(result["predictive_heating_type"])
        is PredictiveHeatingType.OFF
    )
    mocked_response.assert_called_once_with(method="GET", url=URL)


@pytest.mark.parametrize("heating_type", list(PredictiveHeatingType))
async def test_set_predictive_heating_type(
    mocked_response, client_session, heating_type
):
    """The setter sends the enum value."""
    mocked_response.post(URL, payload=load_fixture("gen4_panel/post_ok_response.json"))
    mill = Mill(ADDRESS, client_session)

    await mill.set_predictive_heating_type(heating_type)
    mocked_response.assert_called_once_with(
        method="POST",
        url=URL,
        data=json.dumps({"predictive_heating_type": heating_type.value}),
    )
