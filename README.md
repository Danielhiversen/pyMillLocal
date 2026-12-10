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
- read limited heating power when available (`fetch_optional_limited_heating_power()`)
- inspect whether the lock and heating power limit endpoints have answered (`supports_*`)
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
