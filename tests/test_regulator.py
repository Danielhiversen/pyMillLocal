"""Verify the read-only regulator endpoints."""

import mill_local
from mill_local import Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"


async def test_fetch_controller_type(mocked_response, client_session):
    """The getter returns the type as a ControllerType."""
    url = f"http://{ADDRESS}/controller-type"
    mocked_response.get(
        url, payload=load_fixture("gen4_panel/controller_type_response.json")
    )
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_controller_type() is mill_local.ControllerType.PID
    mocked_response.assert_called_once_with(method="GET", url=url)


async def test_fetch_pid_parameters(mocked_response, client_session):
    """The getter maps the device fields to PidParameters."""
    url = f"http://{ADDRESS}/pid-parameters"
    mocked_response.get(
        url, payload=load_fixture("gen4_panel/pid_parameters_response.json")
    )
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_pid_parameters() == mill_local.PidParameters(
        kp=70, ki=0.02, kd=4500, kd_filter_n=60, windup_limit_percentage=95
    )
    mocked_response.assert_called_once_with(method="GET", url=url)


async def test_fetch_hysteresis_parameters(mocked_response, client_session):
    """The getter maps the device fields to HysteresisParameters."""
    url = f"http://{ADDRESS}/hysteresis-parameters"
    mocked_response.get(
        url, payload=load_fixture("gen4_panel/hysteresis_parameters_response.json")
    )
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_hysteresis_parameters() == mill_local.HysteresisParameters(
        upper=0.5, lower=0.5
    )
    mocked_response.assert_called_once_with(method="GET", url=url)
