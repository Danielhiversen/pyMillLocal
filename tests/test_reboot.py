"""Verify the reboot command."""

from unittest.mock import patch

import pytest
from aiohttp import (
    ClientConnectionError,
    ClientResponseError,
    ConnectionTimeoutError,
    ServerDisconnectedError,
    SocketTimeoutError,
)

from mill_local import Mill

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/reboot"


async def test_reboot_sends_post(mocked_response, client_session):
    """The command posts to the reboot endpoint with short timeouts."""
    mocked_response.post(URL, payload={"status": "ok"})
    mill = Mill(ADDRESS, client_session)

    await mill.reboot()
    [call] = mocked_response.calls
    assert call["method"] == "POST"
    assert call["url"] == URL
    assert call["timeout"].sock_read == 3
    assert call["timeout"].sock_connect == 15


@pytest.mark.parametrize("error", [SocketTimeoutError, ServerDisconnectedError])
async def test_missing_answer_is_success(client_session, error):
    """The device reboots before it answers."""
    mill = Mill(ADDRESS, client_session)
    with patch.object(client_session, "post", side_effect=error):
        await mill.reboot()


@pytest.mark.parametrize("error", [ConnectionTimeoutError, ClientConnectionError])
async def test_connect_errors_propagate(client_session, error):
    """An unreachable device must not look like a successful reboot."""
    mill = Mill(ADDRESS, client_session)
    with patch.object(client_session, "post", side_effect=error), pytest.raises(error):
        await mill.reboot()


async def test_http_error_propagates(mocked_response, client_session):
    """An error answer from the device reaches the caller."""
    mocked_response.post(URL, status=404, body="Nothing matches the given URI")
    mill = Mill(ADDRESS, client_session)
    with pytest.raises(ClientResponseError):
        await mill.reboot()
