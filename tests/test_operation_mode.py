"""Verify reading the operation mode."""

import pytest

from mill_local import Mill, OperationMode

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/operation-mode"


async def test_fetch_operation_mode(mocked_response, client_session):
    """The device response maps to an OperationMode."""
    response = load_fixture("gen4_panel/operation_mode_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_operation_mode() is OperationMode.INDEPENDENT_DEVICE
    mocked_response.assert_called_once_with(method="GET", url=URL)


@pytest.mark.parametrize(
    "mode",
    [
        OperationMode.CONTROL_INDIVIDUALLY,
        OperationMode.WEEKLY_PROGRAM,
        OperationMode.INDEPENDENT_DEVICE,
    ],
)
async def test_fetch_each_operation_mode(mocked_response, client_session, mode):
    """Each mode that the device reports maps to its enum member."""
    mocked_response.get(URL, payload={"mode": mode.value, "status": "ok"})
    mill = Mill(ADDRESS, client_session)

    assert await mill.fetch_operation_mode() is mode


async def test_unknown_operation_mode_raises(mocked_response, client_session):
    """A mode that the enum does not know raises ValueError."""
    mocked_response.get(URL, payload={"mode": "Invalid", "status": "ok"})
    mill = Mill(ADDRESS, client_session)

    with pytest.raises(ValueError):
        await mill.fetch_operation_mode()
