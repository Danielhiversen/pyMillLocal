"""Verify reading the operation mode."""

from mill_local import Mill, OperationMode

from .conftest import load_fixture

ADDRESS = "192.168.2.123"
URL = f"http://{ADDRESS}/operation-mode"


async def test_fetch_operation_mode(mocked_response, client_session):
    """The device response maps to an OperationMode value."""
    response = load_fixture("gen4_panel/operation_mode_response.json")
    mocked_response.get(URL, payload=response)
    mill = Mill(ADDRESS, client_session)

    result = await mill.fetch_operation_mode()
    assert result == response
    assert OperationMode(result["mode"]) is OperationMode.INDEPENDENT_DEVICE
    mocked_response.assert_called_once_with(method="GET", url=URL)
