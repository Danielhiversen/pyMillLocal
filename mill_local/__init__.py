"""Local support for Mill wifi-enabled home heaters."""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from http import HTTPStatus

import aiohttp.client_exceptions
from aiohttp import ClientSession

_LOGGER = logging.getLogger(__name__)

REBOOT_READ_TIMEOUT_SECONDS = 3


class PredictiveHeatingType(Enum):
    """How early the heater starts heating for the next weekly program step."""

    # Change the temperature exactly at the weekly program step
    OFF = "Off"

    # Start early, with a fixed time for each degree Celsius
    SIMPLE = "Simple"

    # Start early, with a time from a room model that the heater learns
    ADVANCED = "Advanced"


class OperationMode(Enum):
    """Heater Operation Mode."""

    # Follow the single set value, but not use any timers or weekly program
    CONTROL_INDIVIDUALLY = "Control individually"

    # The device is in off mode
    OFF = "OFF"

    # Follow the weekly program, referred to from the HA integration only in read-only mode
    WEEKLY_PROGRAM = "Weekly program"

    # Follow the single set value, with timers enabled
    INDEPENDENT_DEVICE = "Independent device"


class TemperatureType(Enum):
    """Temperature type that has its own set temperature."""

    # Used by "Independent device" and "Control individually"
    NORMAL = "Normal"

    # Used by the weekly program
    COMFORT = "Comfort"
    SLEEP = "Sleep"
    AWAY = "Away"


class OilHeaterPowerLevels(Enum):
    """Heater power setting by percentage."""

    HIGH = 100
    MEDIUM = 60
    LOW = 40
    OFF = 0


class DisplayUnit(Enum):
    """Temperature unit on the heater display."""

    CELSIUS = "Celsius"
    # The firmware uses this spelling
    FAHRENHEIT = "Farenheit"


class ControllerType(Enum):
    """Regulator that controls the heating."""

    PID = "pid"
    HYSTERESIS = "hysteresis"


@dataclass(frozen=True)
class PidParameters:
    """Parameters of the PID regulator."""

    kp: float
    ki: float
    kd: float
    kd_filter_n: float
    windup_limit_percentage: float


@dataclass(frozen=True)
class HysteresisParameters:
    """Parameters of the hysteresis regulator, in degrees Celsius."""

    upper: float
    lower: float


@dataclass(frozen=True)
class OpenWindowSettings:
    """Open-window detection settings and state."""

    enabled: bool
    # True while a window is detected as open and the heater does not heat
    active: bool
    drop_temperature_threshold: float
    drop_time_range: timedelta
    increase_temperature_threshold: float
    increase_time_range: timedelta
    max_time: timedelta


@dataclass(frozen=True)
class CommercialLockCustomization:
    """Temperature range allowed while the commercial lock is on."""

    enabled: bool
    min_temperature: float
    max_temperature: float


@dataclass(frozen=True)
class VacationMode:
    """Vacation mode period. Both are None when vacation mode is off."""

    start: datetime | None
    end: datetime | None


def _from_unix_minutes(minutes: int) -> datetime | None:
    """Convert Unix time in minutes from the device. The device uses 0 for no time."""
    if minutes == 0:
        return None
    return datetime.fromtimestamp(minutes * 60, tz=UTC)


class Mill:
    """Mill data handler."""

    def __init__(
        self, device_ip: str, websession: ClientSession, timeout_seconds: int = 15
    ) -> None:
        """Init Mill data handler."""
        self.device_ip = device_ip.replace("http://", "").replace("/", "").strip()
        self.websession = websession
        self.url = "http://" + self.device_ip
        self._timeout_seconds = timeout_seconds
        self._status = {}
        self._supports_locks: bool | None = None
        self._supports_limited_heating_power: bool | None = None

    @property
    def supports_child_lock(self) -> bool | None:
        """Return True after observing lock status, or None if not yet known."""
        return self._supports_locks

    @property
    def supports_commercial_lock(self) -> bool | None:
        """Return True after observing lock status, or None if not yet known."""
        return self._supports_locks

    @property
    def supports_limited_heating_power(self) -> bool | None:
        """Return support observed by the optional getter, or None if unknown."""
        return self._supports_limited_heating_power

    def _reset_capabilities(self) -> None:
        """Forget observations from a previous connection or device version."""
        self._supports_locks = None
        self._supports_limited_heating_power = None

    @property
    def version(self) -> str:
        """Return the API version."""
        return self._status.get("version", "")

    @property
    def name(self) -> str:
        """Return heater name."""
        return self._status.get("name", "")

    @property
    def mac_address(self) -> str | None:
        """Return heater MAC address."""
        return self._status.get("mac_address")

    async def fetch_target_temperature(
        self, temperature_type: TemperatureType = TemperatureType.NORMAL
    ) -> float:
        """Get the set temperature of a temperature type, in degrees Celsius."""
        response = await self._get_request(
            "set-temperature", payload={"type": temperature_type.value}
        )
        return response["value"]

    async def set_target_temperature(
        self,
        target_temperature: float,
        temperature_type: TemperatureType = TemperatureType.NORMAL,
    ) -> None:
        """Set the set temperature of a temperature type."""
        _LOGGER.debug(
            "Setting %s target temperature to: '%s'",
            temperature_type.value,
            target_temperature,
        )
        await self._post_request(
            command="set-temperature",
            payload={
                "type": temperature_type.value,
                "value": target_temperature,
            },
        )

    async def set_operation_mode_control_individually(self) -> None:
        """Set operation mode to 'control individually'."""
        await self._set_operation_mode(OperationMode.CONTROL_INDIVIDUALLY)

    async def set_operation_mode_weekly_program(self) -> None:
        """Set operation mode to 'weekly program'."""
        await self._set_operation_mode(OperationMode.WEEKLY_PROGRAM)

    async def fetch_operation_mode(self) -> OperationMode:
        """Get the operation mode that the heater uses when it is on.

        This is never OperationMode.OFF. The control status shows if the
        heater is off.
        """
        response = await self._get_request("operation-mode")
        return OperationMode(response["mode"])

    async def set_operation_mode_off(self) -> None:
        """Set operation mode to 'off'."""
        await self._set_operation_mode(OperationMode.OFF)

    async def fetch_vacation_mode(self) -> VacationMode:
        """Get the vacation mode period."""
        response = await self._get_request("vacation-mode")
        return VacationMode(
            start=_from_unix_minutes(response["start_timestamp"]),
            end=_from_unix_minutes(response["end_timestamp"]),
        )

    async def set_vacation_mode(self, start: datetime, end: datetime) -> None:
        """Set the vacation mode period. Both times must have a time zone."""
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Vacation mode times must have a time zone")
        await self._post_request(
            command="vacation-mode",
            payload={
                "start_timestamp": int(start.timestamp() // 60),
                "end_timestamp": int(end.timestamp() // 60),
            },
        )

    async def disable_vacation_mode(self) -> None:
        """Turn vacation mode off."""
        await self._post_request(
            command="vacation-mode",
            payload={"start_timestamp": 0, "end_timestamp": 0},
        )

    async def connect(self) -> dict:
        """Connect to the device and return its status."""
        self._reset_capabilities()
        return await self.get_status()

    async def fetch_predictive_heating_type(self) -> PredictiveHeatingType:
        """Get the predictive heating type."""
        response = await self._get_request("predictive-heating-type")
        return PredictiveHeatingType(response["predictive_heating_type"])

    async def set_predictive_heating_type(
        self, predictive_heating_type: PredictiveHeatingType
    ) -> None:
        """Set the predictive heating type."""
        await self._post_request(
            command="predictive-heating-type",
            payload={"predictive_heating_type": predictive_heating_type.value},
        )

    async def get_status(self) -> dict:
        """Get status summary of the device."""
        status = await self._get_request("status")
        if any(
            status.get(key) != self._status.get(key)
            for key in ("name", "mac_address", "version")
        ):
            self._reset_capabilities()
        self._status = status
        return self._status

    async def reboot(self) -> None:
        """Reboot the heater control unit. Settings are kept."""
        # The device reboots before it answers. A read timeout or a closed
        # connection means the request arrived. A connect failure still raises.
        timeout = aiohttp.ClientTimeout(
            total=None,
            sock_connect=self._timeout_seconds,
            sock_read=REBOOT_READ_TIMEOUT_SECONDS,
        )
        try:
            async with self.websession.post(
                url=f"{self.url}/reboot", timeout=timeout
            ) as response:
                response.raise_for_status()
        except (aiohttp.SocketTimeoutError, aiohttp.ServerDisconnectedError):
            pass

    async def fetch_heater_and_sensor_data(self) -> dict:
        """Get current heater state and control status."""
        response = await self._get_request("control-status")
        if isinstance(response, dict) and response.get("lock_active") in (
            "No lock",
            "Child lock",
            "Commercial lock",
        ):
            self._supports_locks = True
        return response

    async def fetch_controller_type(self) -> ControllerType:
        """Get the regulator type that controls the heating."""
        response = await self._get_request("controller-type")
        return ControllerType(response["regulator_type"])

    async def fetch_pid_parameters(self) -> PidParameters:
        """Get the parameters of the PID regulator."""
        response = await self._get_request("pid-parameters")
        return PidParameters(
            kp=response["kp"],
            ki=response["ki"],
            kd=response["kd"],
            kd_filter_n=response["kd_filter_N"],
            windup_limit_percentage=response["windup_limit_percentage"],
        )

    async def fetch_hysteresis_parameters(self) -> HysteresisParameters:
        """Get the parameters of the hysteresis regulator."""
        response = await self._get_request("hysteresis-parameters")
        return HysteresisParameters(
            upper=response["temp_hysteresis_upper"],
            lower=response["temp_hysteresis_lower"],
        )

    async def fetch_temperature_calibration_offset(self) -> dict:
        """Get the current temperature calibration offset."""
        return await self._get_request("temperature-calibration-offset")

    async def fetch_display_unit(self) -> DisplayUnit:
        """Get the temperature unit on the display."""
        response = await self._get_request("display-unit")
        return DisplayUnit(response["value"])

    async def set_display_unit(self, unit: DisplayUnit) -> None:
        """Set the temperature unit on the display."""
        await self._post_request(command="display-unit", payload={"value": unit.value})

    async def fetch_limited_heating_power(self) -> int:
        """Read the percentage power limit on supported panel/storage heaters."""
        response = await self._get_request("limited-heating-power")
        return response["limited_heating_power"]

    async def fetch_optional_limited_heating_power(self) -> int | None:
        """Read the limit, or return None when the endpoint is unsupported.

        Cache HTTP 404 until reconnect or an observed identity/version change.
        Other errors propagate and can be retried without losing known support.
        Malformed successful responses raise ValueError. No writes are made.
        """
        if self._supports_limited_heating_power is False:
            return None
        try:
            percentage = await self.fetch_limited_heating_power()
        except aiohttp.ClientResponseError as err:
            # Includes ContentTypeError for devices returning an HTML 404.
            if isinstance(err, aiohttp.ContentTypeError) and 200 <= err.status < 300:
                raise ValueError("Invalid heating power limit response") from err
            if err.status != HTTPStatus.NOT_FOUND:
                raise
            self._supports_limited_heating_power = False
            return None
        except (KeyError, TypeError, ValueError) as err:
            raise ValueError("Invalid heating power limit response") from err

        if (
            isinstance(percentage, bool)
            or not isinstance(percentage, int)
            or not 10 <= percentage <= 100
        ):
            raise ValueError("Invalid heating power limit response")
        self._supports_limited_heating_power = True
        return percentage

    async def set_limited_heating_power(self, percentage: int) -> None:
        """Set a panel/storage heater's power limit to 10–100 percent.

        This does not change the target temperature or operation mode. It is
        separate from the rated wattage and oil-heater power levels.
        """
        if isinstance(percentage, bool) or not isinstance(percentage, int):
            raise ValueError("Heating power limit must be an integer percentage")
        if not 10 <= percentage <= 100:
            raise ValueError("Heating power limit must be between 10 and 100 percent")
        await self._post_request(
            command="limited-heating-power",
            payload={"limited_heating_power": percentage},
        )

    async def fetch_child_lock(self) -> bool:
        """Get whether the child lock is on."""
        response = await self._get_request("child-lock")
        return response["value"]

    async def set_child_lock(self, enabled: bool) -> None:
        """Enable or disable the child lock."""
        if not isinstance(enabled, bool):
            raise ValueError("Child-lock state must be a boolean")
        await self._post_request(command="child-lock", payload={"value": enabled})

    async def fetch_commercial_lock_customization(
        self,
    ) -> CommercialLockCustomization:
        """Get the temperature range allowed while the commercial lock is on."""
        response = await self._get_request("commercial-lock-customization")
        return CommercialLockCustomization(
            enabled=response["enabled"],
            min_temperature=response["min_allowed_temp_in_commercial_lock"],
            max_temperature=response["max_allowed_temp_in_commercial_lock"],
        )

    async def set_commercial_lock_customization(
        self, *, enabled: bool, min_temperature: float, max_temperature: float
    ) -> None:
        """Set the temperature range allowed while the commercial lock is on."""
        await self._post_request(
            command="commercial-lock-customization",
            payload={
                "enabled": enabled,
                "min_allowed_temp_in_commercial_lock": min_temperature,
                "max_allowed_temp_in_commercial_lock": max_temperature,
            },
        )

    async def fetch_commercial_lock(self) -> bool:
        """Get whether the commercial lock is on."""
        response = await self._get_request("commercial-lock")
        return response["value"]

    async def set_commercial_lock(self, enabled: bool) -> None:
        """Enable or disable the commercial lock."""
        if not isinstance(enabled, bool):
            raise ValueError("Commercial-lock state must be a boolean")
        await self._post_request(command="commercial-lock", payload={"value": enabled})

    async def fetch_cloud_communication(self) -> bool:
        """Get whether the device communicates with the Mill cloud."""
        response = await self._get_request("cloud-communication")
        return response["value"]

    async def set_cloud_communication(self, enabled: bool) -> None:
        """Enable or disable communication with the Mill cloud."""
        if not isinstance(enabled, bool):
            raise ValueError("Cloud-communication state must be a boolean")
        await self._post_request(
            command="cloud-communication", payload={"value": enabled}
        )

    async def set_temperature_calibration_offset(self, offset: float) -> None:
        """Set the temperature calibration offset."""
        _LOGGER.debug("Setting temperature calibration offset to: '%s'", offset)
        await self._post_request(
            command="temperature-calibration-offset", payload={"value": offset}
        )

    async def fetch_open_window(self) -> OpenWindowSettings:
        """Get the open-window detection settings and state."""
        response = await self._get_request("open-window")
        return OpenWindowSettings(
            enabled=response["enabled"],
            active=response["active_now"],
            drop_temperature_threshold=response["drop_temperature_threshold"],
            drop_time_range=timedelta(seconds=response["drop_time_range"]),
            increase_temperature_threshold=response["increase_temperature_threshold"],
            increase_time_range=timedelta(seconds=response["increase_time_range"]),
            max_time=timedelta(seconds=response["max_time"]),
        )

    async def set_open_window(
        self,
        *,
        enabled: bool,
        drop_temperature_threshold: float,
        drop_time_range: timedelta,
        increase_temperature_threshold: float,
        increase_time_range: timedelta,
        max_time: timedelta,
    ) -> None:
        """Set the open-window detection settings.

        Thresholds are in degrees Celsius.
        """
        # The device rejects the request unless every setting is present.
        await self._post_request(
            command="open-window",
            payload={
                "enabled": enabled,
                "drop_temperature_threshold": drop_temperature_threshold,
                "drop_time_range": int(drop_time_range.total_seconds()),
                "increase_temperature_threshold": increase_temperature_threshold,
                "increase_time_range": int(increase_time_range.total_seconds()),
                "max_time": int(max_time.total_seconds()),
            },
        )

    async def _set_operation_mode(self, mode: OperationMode) -> None:
        """Set heater operation mode."""
        _LOGGER.debug("Setting operation mode to: '%s'", mode.value)
        await self._post_request(command="operation-mode", payload={"mode": mode.value})

    async def _post_request(self, command: str, payload: dict) -> None:
        """HTTP POST request to Mill Local Api."""
        async with asyncio.timeout(self._timeout_seconds):
            async with self.websession.post(
                url=f"{self.url}/{command}", data=json.dumps(payload)
            ) as response:
                # Since body is not available when using raise_for_status=True, we use raise_for_status()
                json_response = await response.json()

                # Guard in case response body is missing and Error is raised
                if json_response is None:
                    json_response = {"status": ""}

                try:
                    response.raise_for_status()
                except aiohttp.ClientResponseError:
                    _LOGGER.error(
                        "POST request to '%s' failed with status code: '%s (%s)' and status message: '%s'",
                        command,
                        response.status,
                        response.reason,
                        json_response.get(
                            "status", ""
                        ),  # Guard in case status property is missing in body
                    )
                    raise

    async def _get_request(
        self, command: str, payload: dict | None = None
    ) -> dict | None:
        """HTTP GET request to Mill Local Api."""
        # Some endpoints read their GET parameters from a JSON body.
        kwargs = {} if payload is None else {"data": json.dumps(payload)}
        async with asyncio.timeout(self._timeout_seconds):
            async with self.websession.get(
                url=f"{self.url}/{command}", **kwargs
            ) as response:
                # Since body is not available when using raise_for_status=True, we use raise_for_status()
                json_response = await response.json()

                # Guard in case response body is missing and Error is raised
                if json_response is None:
                    json_response = {"status": ""}

                try:
                    response.raise_for_status()
                    return json_response
                except aiohttp.ClientResponseError:
                    _LOGGER.error(
                        "GET request to '%s' failed with status code: '%s (%s)' and status message: '%s'",
                        command,
                        response.status,
                        response.reason,
                        json_response.get(
                            "status", ""
                        ),  # Guard in case status property is missing in body
                    )
                    raise


class MillOilHeater(Mill):
    """Mill Oil Heater data handler."""

    async def set_heater_power(self, power: OilHeaterPowerLevels) -> None:
        """Set oil oven heater power"""
        _LOGGER.debug("Setting oil oven heater power to: '%s'", power.value)
        await self._post_request(
            command="oil-heater-power",
            payload={
                "heating_level_percentage": power.value,
            },
        )

    async def fetch_heater_power_data(self) -> dict:
        """Get current heater state and control status."""
        return await self._get_request("oil-heater-power")
