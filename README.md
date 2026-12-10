# Python module for local access to Gen 3 Mill heaters

Python module for local access to the Gen 3 Mill Heaters using
the [local REST API over WiFi](https://github.com/Mill-International-AS/Generation_3_REST_API).

This python module is used to integrate Gen 3 Mill heaters into Home Assistant,
see Mill Integration [documentation](https://www.home-assistant.io/integrations/mill/)
and [source](https://github.com/home-assistant/core/tree/dev/homeassistant/components/mill).

## Implemented features

Not all REST API endpoints are available through this module.

These features are currently supported:

- read device information summary (`GET /status`)
- read predictive heating type (`GET /predictive-heating-type`)
- set predictive heating type (`POST /predictive-heating-type`)
- read detailed device state and control status (`GET /control-status`)
- read target temperature for Normal, Comfort, Sleep and Away types (`GET /set-temperature`)
- set target temperature for Normal, Comfort, Sleep and Away types (`POST /set-temperature`)
- set operation mode to `Control individually` and `Off` (`POST /operation-mode`)
- read vacation mode start and end time (`GET /vacation-mode`)
- set vacation mode start and end time (`POST /vacation-mode`)
- read temperature calibration offset (`GET /temperature-calibration-offset`)
- reboot the heater control unit (`POST /reboot`)
- set temperature calibration offset (`POST /temperature-calibration-offset`)
- read open-window detection settings and state (`GET /open-window`)
- set open-window detection settings (`POST /open-window`)
- read limited heating power (`GET /limited-heating-power`)
- read operation mode (`GET /operation-mode`)
- set limited heating power (`POST /limited-heating-power`)
- read display temperature unit (`GET /display-unit`)
- set display temperature unit (`POST /display-unit`)
- read child lock (`GET /child-lock`)
- read regulator type (`GET /controller-type`)
- read PID regulator parameters (`GET /pid-parameters`)
- read hysteresis regulator parameters (`GET /hysteresis-parameters`)
- set child lock (`POST /child-lock`)
- read commercial lock temperature range (`GET /commercial-lock-customization`)
- set commercial lock temperature range (`POST /commercial-lock-customization`)
- read commercial lock (`GET /commercial-lock`)
- set commercial lock (`POST /commercial-lock`)
- read cloud communication state (`GET /cloud-communication`)
- set cloud communication state (`POST /cloud-communication`)

## Observed feature support

`supports_child_lock` and `supports_commercial_lock` become `True` after
`fetch_heater_and_sensor_data()` returns a recognized `lock_active` value,
including `No lock`. Both locks are common API functions, with no model filter
or extra requests. Until observed, these properties are `None` (unknown), not
`False`. Missing or unfamiliar lock states do not erase previously observed
support; callers must still check the current response for availability.

`fetch_optional_limited_heating_power()` returns an integer from 10 to 100 and
sets `supports_limited_heating_power` to `True`. An HTTP 404, including an HTML
response, sets it to `False` and returns `None`. Further optional reads skip
the unsupported endpoint. Other HTTP and transport errors propagate; malformed
successful payloads raise `ValueError`. These failures leave support unchanged
and allow retry. Before discovery, support is `None`. Unknown model names do
not prevent discovery, and no setting is written during discovery.

Observations belong to each `Mill` instance. `connect()` resets them, as does a
`get_status()` response with a changed name, MAC address or API version.
Status is not refreshed automatically; reconnect after firmware changes to
rediscover support even when the API version stays the same. Properties make
no requests and describe observed support, not current availability or a
guarantee that writes will succeed. The existing strict
`fetch_limited_heating_power()` retains its return/error behavior and does not
use or update the optional getter's support cache.

## Install

```bash
pip install mill_local
```

## Contribution

### Install requirements

```bash
pip install -r requirements.txt
```

### Run tests

```bash
pip install -r requirements-test.txt
python -m pytest -v

# with logging to STDOUT
python -m pytest -v -p no:logging -s
```
