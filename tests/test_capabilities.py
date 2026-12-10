"""Observed lock support and optional percentage-limit discovery."""

from functools import partial
from unittest.mock import MagicMock, patch

import aiohttp
import pytest
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from mill_local import Mill

ADDRESS = "192.168.2.123"
BASE_URL = f"http://{ADDRESS}"
POWER_URL = f"{BASE_URL}/limited-heating-power"


async def test_initial_properties_do_not_make_requests(mocked_response, client_session):
    mill = Mill(ADDRESS, client_session)
    assert mill.supports_child_lock is None
    assert mill.supports_commercial_lock is None
    assert mill.supports_limited_heating_power is None
    assert mocked_response.calls == []


@pytest.mark.parametrize("state", ["No lock", "Child lock", "Commercial lock"])
async def test_control_status_establishes_both_locks(
    mocked_response, client_session, state
):
    mill = Mill(ADDRESS, client_session)
    data = {"lock_active": state, "set_temperature": 22}
    mocked_response.get(f"{BASE_URL}/control-status", payload=data)
    assert await mill.fetch_heater_and_sensor_data() == data
    assert mill.supports_child_lock is True
    assert mill.supports_commercial_lock is True
    assert mill.supports_limited_heating_power is None
    mocked_response.assert_called_once_with(
        method="GET", url=f"{BASE_URL}/control-status"
    )


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize(
    "data",
    [
        {},
        {"lock_active": None},
        {"lock_active": "Unknown"},
        {"lock_active": []},
        {"lock_active": {}},
        {"lock_active": False},
        [],
    ],
)
async def test_unrecognized_status_keeps_support_unknown_or_known(
    mocked_response, client_session, known, data
):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(
            f"{BASE_URL}/control-status", payload={"lock_active": "No lock"}
        )
        await mill.fetch_heater_and_sensor_data()
    mocked_response.get(f"{BASE_URL}/control-status", payload=data)
    assert await mill.fetch_heater_and_sensor_data() == data
    assert mill.supports_child_lock is (True if known else None)
    assert mill.supports_commercial_lock is (True if known else None)
    assert all(call["method"] == "GET" for call in mocked_response.calls)


@pytest.mark.parametrize("percentage", [10, 65, 99, 100])
async def test_optional_limit_establishes_support(
    mocked_response, client_session, percentage
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, payload={"limited_heating_power": percentage})
    assert await mill.fetch_optional_limited_heating_power() == percentage
    assert mill.supports_limited_heating_power is True
    assert mill.supports_child_lock is None
    mocked_response.assert_called_once_with(method="GET", url=POWER_URL)


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize(
    "body",
    [
        "{}",
        "null",
        "[]",
        '"wrong"',
        "invalid json",
        '{"limited_heating_power": null}',
        '{"limited_heating_power": true}',
        '{"limited_heating_power": false}',
        '{"limited_heating_power": 10.0}',
        '{"limited_heating_power": "10"}',
        '{"limited_heating_power": []}',
        '{"limited_heating_power": 9}',
        '{"limited_heating_power": 101}',
    ],
)
async def test_malformed_limit_is_retryable(
    mocked_response, client_session, known, body
):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 60})
        await mill.fetch_optional_limited_heating_power()
    mocked_response.get(POWER_URL, body=body)
    with pytest.raises(ValueError, match="Invalid heating power limit response"):
        await mill.fetch_optional_limited_heating_power()
    assert mill.supports_limited_heating_power is (True if known else None)
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 99})
    assert await mill.fetch_optional_limited_heating_power() == 99
    assert mill.supports_limited_heating_power is True
    assert all(call["method"] == "GET" for call in mocked_response.calls)


@pytest.mark.parametrize("known", [False, True])
async def test_json_404_caches_unsupported(mocked_response, client_session, known):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 60})
        await mill.fetch_optional_limited_heating_power()
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    assert await mill.fetch_optional_limited_heating_power() is None
    assert mill.supports_limited_heating_power is False
    calls = list(mocked_response.calls)
    assert await mill.fetch_optional_limited_heating_power() is None
    assert mocked_response.calls == calls
    assert all(call["method"] == "GET" for call in calls)


@pytest.mark.parametrize("status", [200, 401, 403, 404, 503])
async def test_real_html_response_classification(
    mocked_response, client_session, status
):
    """Exercise aiohttp's real ContentTypeError on an already received body."""
    mill = Mill(ADDRESS, client_session)
    headers = CIMultiDictProxy(CIMultiDict({"Content-Type": "text/html"}))
    response = MagicMock(spec=aiohttp.ClientResponse)
    response.__aenter__.return_value = response
    response.status = status
    response.headers = headers
    response.request_info = aiohttp.RequestInfo(URL(POWER_URL), "GET", headers)
    response.history = ()
    response._body = b"Nothing matches the given URI"
    response.json = partial(aiohttp.ClientResponse.json, response)
    with patch.object(client_session, "get", return_value=response) as get:
        if status == 404:
            assert await mill.fetch_optional_limited_heating_power() is None
            assert mill.supports_limited_heating_power is False
            assert await mill.fetch_optional_limited_heating_power() is None
        elif status == 200:
            with pytest.raises(
                ValueError, match="Invalid heating power limit response"
            ):
                await mill.fetch_optional_limited_heating_power()
            assert mill.supports_limited_heating_power is None
        else:
            with pytest.raises(aiohttp.ContentTypeError) as error:
                await mill.fetch_optional_limited_heating_power()
            assert error.value.status == status
            assert mill.supports_limited_heating_power is None
        get.assert_called_once_with(url=POWER_URL)
    assert mocked_response.calls == []


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("status", [400, 401, 403, 429, 500, 503])
async def test_other_http_errors_propagate_and_allow_retry(
    mocked_response, client_session, known, status
):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 60})
        await mill.fetch_optional_limited_heating_power()
    mocked_response.get(POWER_URL, status=status, payload={"status": "failed"})
    with pytest.raises(aiohttp.ClientResponseError) as error:
        await mill.fetch_optional_limited_heating_power()
    assert error.value.status == status
    assert mill.supports_limited_heating_power is (True if known else None)
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 100})
    assert await mill.fetch_optional_limited_heating_power() == 100
    assert all(call["method"] == "GET" for call in mocked_response.calls)


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("error", [TimeoutError, aiohttp.ClientConnectionError])
async def test_transport_errors_preserve_support_and_allow_retry(
    mocked_response, client_session, known, error
):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 60})
        await mill.fetch_optional_limited_heating_power()
    with patch.object(client_session, "get", side_effect=error), pytest.raises(error):
        await mill.fetch_optional_limited_heating_power()
    assert mill.supports_limited_heating_power is (True if known else None)
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 10})
    assert await mill.fetch_optional_limited_heating_power() == 10


async def test_strict_getter_ignores_and_preserves_optional_cache(
    mocked_response, client_session
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    assert await mill.fetch_optional_limited_heating_power() is None
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 65})
    assert await mill.fetch_limited_heating_power() == 65
    assert mill.supports_limited_heating_power is False
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    with pytest.raises(aiohttp.ClientResponseError):
        await mill.fetch_limited_heating_power()
    assert len(mocked_response.calls) == 3


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("Mill HeaterGen3Panel", 404),
        ("Mill HeaterGen4Socket", 404),
        ("Unrecognized future device", 200),
    ],
)
async def test_support_is_not_inferred_from_name(
    mocked_response, client_session, name, status
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/status", payload={"name": name})
    await mill.connect()
    mocked_response.get(
        f"{BASE_URL}/control-status", payload={"lock_active": "No lock"}
    )
    await mill.fetch_heater_and_sensor_data()
    mocked_response.get(POWER_URL, status=status, payload={"limited_heating_power": 70})
    assert await mill.fetch_optional_limited_heating_power() == (
        70 if status == 200 else None
    )
    assert mill.supports_limited_heating_power is (status == 200)
    assert mill.supports_child_lock is True
    assert mill.supports_commercial_lock is True


@pytest.mark.parametrize("change", ["name", "mac_address", "version", "reconnect"])
async def test_identity_change_or_reconnect_resets_observations(
    mocked_response, client_session, status_command_response, change
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/status", payload=status_command_response)
    await mill.connect()
    mocked_response.get(
        f"{BASE_URL}/control-status", payload={"lock_active": "No lock"}
    )
    await mill.fetch_heater_and_sensor_data()
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    await mill.fetch_optional_limited_heating_power()

    updated = dict(status_command_response)
    if change != "reconnect":
        updated[change] = "changed"
    mocked_response.get(f"{BASE_URL}/status", payload=updated)
    fetch = mill.connect if change == "reconnect" else mill.get_status
    assert await fetch() == updated
    assert mill.supports_child_lock is None
    assert mill.supports_commercial_lock is None
    assert mill.supports_limited_heating_power is None
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 99})
    assert await mill.fetch_optional_limited_heating_power() == 99


async def test_unchanged_identity_and_status_failure_preserve_observations(
    mocked_response, client_session, status_command_response
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/status", payload=status_command_response)
    await mill.connect()
    mocked_response.get(
        f"{BASE_URL}/control-status", payload={"lock_active": "Child lock"}
    )
    await mill.fetch_heater_and_sensor_data()
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    await mill.fetch_optional_limited_heating_power()
    # A user-editable custom name is not device identity.
    updated = {**status_command_response, "custom_name": "Renamed room"}
    mocked_response.get(f"{BASE_URL}/status", payload=updated)
    assert await mill.get_status() == updated
    mocked_response.get(f"{BASE_URL}/status", status=503, payload={"status": "failed"})
    with pytest.raises(aiohttp.ClientResponseError):
        await mill.get_status()
    mocked_response.get(
        f"{BASE_URL}/control-status", status=503, payload={"status": "failed"}
    )
    with pytest.raises(aiohttp.ClientResponseError):
        await mill.fetch_heater_and_sensor_data()
    assert mill.supports_limited_heating_power is False
    assert mill.supports_child_lock is True
    assert mill.supports_commercial_lock is True


async def test_instances_do_not_share_observations(mocked_response, client_session):
    first = Mill(ADDRESS, client_session)
    second = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, status=404, payload={"status": "not found"})
    await first.fetch_optional_limited_heating_power()
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 70})
    assert await second.fetch_optional_limited_heating_power() == 70
    mocked_response.get(
        f"{BASE_URL}/control-status", payload={"lock_active": "Commercial lock"}
    )
    await second.fetch_heater_and_sensor_data()
    assert first.supports_limited_heating_power is False
    assert first.supports_child_lock is None
    assert first.supports_commercial_lock is None
    assert second.supports_limited_heating_power is True
    assert second.supports_child_lock is True
    assert second.supports_commercial_lock is True
