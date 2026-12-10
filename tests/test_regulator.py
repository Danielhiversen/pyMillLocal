"""Verify the read-only regulator endpoints."""

import pytest

from mill_local import Mill

from .conftest import load_fixture

ADDRESS = "192.168.2.123"


@pytest.mark.parametrize(
    "endpoint", ["controller-type", "pid-parameters", "hysteresis-parameters"]
)
async def test_fetch_regulator_endpoint(mocked_response, client_session, endpoint):
    """Each getter returns the device response unchanged."""
    name = endpoint.replace("-", "_")
    url = f"http://{ADDRESS}/{endpoint}"
    response = load_fixture(f"gen4_panel/{name}_response.json")
    mocked_response.get(url, payload=response)
    mill = Mill(ADDRESS, client_session)

    assert await getattr(mill, f"fetch_{name}")() == response
    mocked_response.assert_called_once_with(method="GET", url=url)
