"""Observed endpoint support and optional percentage-limit reads."""

import logging
from unittest.mock import patch

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from mill_local import Mill

ADDRESS = "192.168.2.123"
BASE_URL = f"http://{ADDRESS}"
POWER_URL = f"{BASE_URL}/limited-heating-power"
LOCKS = ["child", "commercial"]
NOT_FOUND = {"status": 404, "payload": {"status": "not found"}}


def lock_support(mill):
    return {lock: getattr(mill, f"supports_{lock}_lock") for lock in LOCKS}


async def use_lock(mill, lock, method):
    if method == "get":
        return await getattr(mill, f"fetch_{lock}_lock")()
    return await getattr(mill, f"set_{lock}_lock")(True)


@pytest.fixture
async def device():
    """Serve one canned answer for the power limit from a real HTTP server."""
    servers = []

    async def start(status, content_type, body):
        requests = []

        async def handler(request):
            requests.append(request.method)
            return web.Response(status=status, text=body, content_type=content_type)

        app = web.Application()
        app.router.add_get("/limited-heating-power", handler)
        server = TestServer(app)
        await server.start_server()
        servers.append(server)
        return f"127.0.0.1:{server.port}", requests

    yield start
    for server in servers:
        await server.close()


async def test_initial_properties_do_not_make_requests(mocked_response, client_session):
    mill = Mill(ADDRESS, client_session)
    assert lock_support(mill) == {"child": None, "commercial": None}
    assert mill.supports_limited_heating_power is None
    assert mocked_response.calls == []


async def test_control_status_does_not_establish_support(
    mocked_response, client_session, control_status_response
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/control-status", payload=control_status_response)
    assert await mill.fetch_heater_and_sensor_data() == control_status_response
    assert lock_support(mill) == {"child": None, "commercial": None}
    assert mill.supports_limited_heating_power is None


@pytest.mark.parametrize("lock", LOCKS)
@pytest.mark.parametrize("method", ["get", "post"])
async def test_lock_request_establishes_only_that_lock(
    mocked_response, client_session, lock, method
):
    mill = Mill(ADDRESS, client_session)
    getattr(mocked_response, method)(
        f"{BASE_URL}/{lock}-lock", payload={"value": True, "status": "ok"}
    )
    await use_lock(mill, lock, method)
    assert lock_support(mill) == {**dict.fromkeys(LOCKS), lock: True}
    assert mill.supports_limited_heating_power is None


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("lock", LOCKS)
@pytest.mark.parametrize("method", ["get", "post"])
async def test_lock_404_marks_only_that_lock_unsupported(
    mocked_response, client_session, known, lock, method
):
    mill = Mill(ADDRESS, client_session)
    url = f"{BASE_URL}/{lock}-lock"
    if known:
        mocked_response.get(url, payload={"value": False})
        await use_lock(mill, lock, "get")
    getattr(mocked_response, method)(url, **NOT_FOUND)
    with pytest.raises(aiohttp.ClientResponseError):
        await use_lock(mill, lock, method)
    assert lock_support(mill) == {**dict.fromkeys(LOCKS), lock: False}


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("lock", LOCKS)
@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("status", [400, 401, 500, 503])
async def test_other_lock_errors_keep_support(
    mocked_response, client_session, known, lock, method, status
):
    mill = Mill(ADDRESS, client_session)
    url = f"{BASE_URL}/{lock}-lock"
    if known:
        mocked_response.get(url, payload={"value": False})
        await use_lock(mill, lock, "get")
    getattr(mocked_response, method)(url, status=status, payload={"status": "failed"})
    with pytest.raises(aiohttp.ClientResponseError):
        await use_lock(mill, lock, method)
    assert lock_support(mill)[lock] is (True if known else None)


@pytest.mark.parametrize("percentage", [0, 9, 10, 65, 100, 101])
async def test_optional_limit_establishes_support(
    mocked_response, client_session, percentage
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, payload={"limited_heating_power": percentage})
    assert await mill.fetch_optional_limited_heating_power() == percentage
    assert mill.supports_limited_heating_power is True
    assert lock_support(mill) == {"child": None, "commercial": None}
    mocked_response.assert_called_once_with(method="GET", url=POWER_URL)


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
    ],
)
async def test_malformed_limit_is_retryable(mocked_response, client_session, body):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, body=body)
    with pytest.raises(ValueError, match="Invalid heating power limit response"):
        await mill.fetch_optional_limited_heating_power()
    assert mill.supports_limited_heating_power is not False
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 99})
    assert await mill.fetch_optional_limited_heating_power() == 99
    assert mill.supports_limited_heating_power is True
    assert all(call["method"] == "GET" for call in mocked_response.calls)


@pytest.mark.parametrize("known", [False, True])
async def test_json_404_stops_optional_requests(mocked_response, client_session, known):
    mill = Mill(ADDRESS, client_session)
    if known:
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 60})
        await mill.fetch_optional_limited_heating_power()
    mocked_response.get(POWER_URL, **NOT_FOUND)
    assert await mill.fetch_optional_limited_heating_power() is None
    assert mill.supports_limited_heating_power is False
    calls = list(mocked_response.calls)
    assert await mill.fetch_optional_limited_heating_power() is None
    assert mocked_response.calls == calls
    assert all(call["method"] == "GET" for call in calls)


@pytest.mark.parametrize("method", ["get", "post"])
async def test_strict_404_stops_optional_requests(
    mocked_response, client_session, method
):
    mill = Mill(ADDRESS, client_session)
    getattr(mocked_response, method)(POWER_URL, **NOT_FOUND)
    with pytest.raises(aiohttp.ClientResponseError):
        if method == "get":
            await mill.fetch_limited_heating_power()
        else:
            await mill.set_limited_heating_power(65)
    assert mill.supports_limited_heating_power is False
    assert await mill.fetch_optional_limited_heating_power() is None
    assert len(mocked_response.calls) == 1


@pytest.mark.parametrize("method", ["get", "post"])
async def test_strict_success_restores_optional_requests(
    mocked_response, client_session, method
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(POWER_URL, **NOT_FOUND)
    assert await mill.fetch_optional_limited_heating_power() is None
    if method == "get":
        mocked_response.get(POWER_URL, payload={"limited_heating_power": 65})
        assert await mill.fetch_limited_heating_power() == 65
    else:
        mocked_response.post(POWER_URL, payload={"status": "ok"})
        await mill.set_limited_heating_power(65)
    assert mill.supports_limited_heating_power is True
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 70})
    assert await mill.fetch_optional_limited_heating_power() == 70


@pytest.mark.parametrize(
    ("content_type", "body"),
    [
        ("text/html", "Nothing matches the given URI"),
        ("application/json", "Nothing matches the given URI"),
        ("application/json", ""),
        ("application/json", '{"status": "not found"}'),
    ],
)
async def test_any_404_body_means_unsupported(
    device, client_session, content_type, body
):
    address, requests = await device(404, content_type, body)
    mill = Mill(address, client_session)
    assert await mill.fetch_optional_limited_heating_power() is None
    assert mill.supports_limited_heating_power is False
    assert await mill.fetch_optional_limited_heating_power() is None
    assert requests == ["GET"]
    with pytest.raises(aiohttp.ClientResponseError) as error:
        await mill.fetch_limited_heating_power()
    assert error.value.status == 404


@pytest.mark.parametrize(
    ("content_type", "body"),
    [("text/html", "<html></html>"), ("application/json", "not json")],
)
async def test_unreadable_success_is_invalid(
    device, client_session, content_type, body
):
    address, _ = await device(200, content_type, body)
    mill = Mill(address, client_session)
    with pytest.raises(ValueError, match="Invalid heating power limit response"):
        await mill.fetch_optional_limited_heating_power()
    assert mill.supports_limited_heating_power is None


@pytest.mark.parametrize("status", [401, 403, 500, 503])
@pytest.mark.parametrize(
    ("content_type", "body"),
    [("text/html", "<html></html>"), ("application/json", "not json")],
)
async def test_unreadable_error_body_keeps_its_status(
    device, client_session, status, content_type, body
):
    address, requests = await device(status, content_type, body)
    mill = Mill(address, client_session)
    for _ in range(2):
        with pytest.raises(aiohttp.ClientResponseError) as error:
            await mill.fetch_optional_limited_heating_power()
        assert error.value.status == status
    assert mill.supports_limited_heating_power is None
    assert requests == ["GET", "GET"]


@pytest.mark.parametrize(
    ("status", "level"),
    [(404, logging.DEBUG), (400, logging.ERROR), (500, logging.ERROR)],
)
@pytest.mark.parametrize("method", ["get", "post"])
async def test_missing_endpoint_is_not_logged_as_error(
    mocked_response, client_session, status, level, method
):
    mill = Mill(ADDRESS, client_session)
    getattr(mocked_response, method)(
        POWER_URL, status=status, payload={"status": "failed"}
    )
    with patch("mill_local._LOGGER") as logger, pytest.raises(
        aiohttp.ClientResponseError
    ):
        if method == "get":
            await mill.fetch_limited_heating_power()
        else:
            await mill.set_limited_heating_power(65)
    assert logger.log.call_args.args[0] == level
    assert logger.log.call_args.args[2] == method.upper()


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


async def observe_everything(mill, mocked_response):
    mocked_response.get(f"{BASE_URL}/child-lock", payload={"value": False})
    await mill.fetch_child_lock()
    mocked_response.get(f"{BASE_URL}/commercial-lock", **NOT_FOUND)
    with pytest.raises(aiohttp.ClientResponseError):
        await mill.fetch_commercial_lock()
    mocked_response.get(POWER_URL, **NOT_FOUND)
    await mill.fetch_optional_limited_heating_power()
    assert lock_support(mill) == {"child": True, "commercial": False}
    assert mill.supports_limited_heating_power is False


@pytest.mark.parametrize(
    "change", ["name", "mac_address", "version", "not a dict", "reconnect"]
)
async def test_identity_change_or_reconnect_resets_observations(
    mocked_response, client_session, status_command_response, change
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/status", payload=status_command_response)
    await mill.connect()
    await observe_everything(mill, mocked_response)

    updated = dict(status_command_response)
    if change == "not a dict":
        updated = ["unexpected"]
    elif change != "reconnect":
        updated[change] = "changed"
    mocked_response.get(f"{BASE_URL}/status", payload=updated)
    fetch = mill.connect if change == "reconnect" else mill.get_status
    assert await fetch() == updated
    assert lock_support(mill) == {"child": None, "commercial": None}
    assert mill.supports_limited_heating_power is None
    mocked_response.get(POWER_URL, payload={"limited_heating_power": 99})
    assert await mill.fetch_optional_limited_heating_power() == 99


async def test_unchanged_identity_and_status_failure_preserve_observations(
    mocked_response, client_session, status_command_response
):
    mill = Mill(ADDRESS, client_session)
    mocked_response.get(f"{BASE_URL}/status", payload=status_command_response)
    await mill.connect()
    await observe_everything(mill, mocked_response)
    # A user-editable custom name is not device identity.
    updated = {**status_command_response, "custom_name": "Renamed room"}
    mocked_response.get(f"{BASE_URL}/status", payload=updated)
    assert await mill.get_status() == updated
    mocked_response.get(f"{BASE_URL}/status", status=503, payload={"status": "failed"})
    with pytest.raises(aiohttp.ClientResponseError):
        await mill.get_status()
    assert lock_support(mill) == {"child": True, "commercial": False}
    assert mill.supports_limited_heating_power is False
