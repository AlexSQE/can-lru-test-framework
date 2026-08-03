"""
Async communication services for the CAN LRU test framework.

This module demonstrates how asyncio can coordinate concurrent I/O with:

1. A CAN device through python-can.
2. A simulated SCPI-over-TCP instrument.

The existing python-can BusABC.recv() API is synchronous and blocking.
To avoid blocking the asyncio event loop, CAN reads are executed with
asyncio.to_thread().

The SCPI client uses asyncio's native TCP streams.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

import can


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CanSample:
    """One CAN message captured during an asynchronous test run."""

    received_at: float
    arbitration_id: int
    data: bytes
    is_extended_id: bool


@dataclass(frozen=True)
class InstrumentSample:
    """One response received from a SCPI-over-TCP instrument."""

    received_at: float
    command: str
    response: str


@dataclass
class AsyncRunResult:
    """Data collected from concurrent CAN and instrument communication."""

    can_messages: list[CanSample] = field(default_factory=list)
    instrument_samples: list[InstrumentSample] = field(default_factory=list)

    @property
    def can_message_count(self) -> int:
        return len(self.can_messages)

    @property
    def instrument_sample_count(self) -> int:
        return len(self.instrument_samples)


class ScpiCommunicationError(RuntimeError):
    """Raised when communication with a SCPI instrument fails."""


class ScpiTcpClient:
    """
    Minimal asynchronous SCPI-over-TCP client.

    The instrument is expected to accept newline-terminated commands and
    return one newline-terminated response for each query.

    Example commands:

        *IDN?
        MEAS:VOLT?
        MEAS:CURR?
    """

    def __init__(
        self,
        host: str,
        port: int,
        *,
        connect_timeout: float = 2.0,
        response_timeout: float = 2.0,
    ) -> None:
        if not host:
            raise ValueError("SCPI host must not be empty")

        if not 1 <= port <= 65535:
            raise ValueError(f"Invalid SCPI TCP port: {port}")

        if connect_timeout <= 0:
            raise ValueError("connect_timeout must be greater than zero")

        if response_timeout <= 0:
            raise ValueError("response_timeout must be greater than zero")

        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.response_timeout = response_timeout

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._command_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return (
            self._reader is not None
            and self._writer is not None
            and not self._writer.is_closing()
        )

    async def connect(self) -> None:
        """Open the TCP connection if it is not already open."""

        if self.is_connected:
            return

        logger.info(
            "Connecting to SCPI instrument at %s:%s",
            self.host,
            self.port,
        )

        try:
            async with asyncio.timeout(self.connect_timeout):
                reader, writer = await asyncio.open_connection(
                    self.host,
                    self.port,
                )
        except TimeoutError as exc:
            raise ScpiCommunicationError(
                f"Timed out connecting to SCPI instrument "
                f"at {self.host}:{self.port}"
            ) from exc
        except OSError as exc:
            raise ScpiCommunicationError(
                f"Could not connect to SCPI instrument "
                f"at {self.host}:{self.port}: {exc}"
            ) from exc

        self._reader = reader
        self._writer = writer

        logger.info(
            "Connected to SCPI instrument at %s:%s",
            self.host,
            self.port,
        )

    async def close(self) -> None:
        """Close the TCP connection safely."""

        writer = self._writer

        self._reader = None
        self._writer = None

        if writer is None:
            return

        if not writer.is_closing():
            writer.close()

        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            logger.debug(
                "Connection closed with an error",
                exc_info=True,
            )

        logger.info("SCPI connection closed")

    async def write(self, command: str) -> None:
        """Send a SCPI setter command without waiting for a response."""

        normalized_command = command.strip()

        if not normalized_command:
            raise ValueError("SCPI command must not be empty")

        if normalized_command.endswith("?"):
            raise ValueError(
                f"SCPI write command must not be a query: "
                f"{normalized_command}"
            )

        async with self._command_lock:
            await self.connect()

            if self._writer is None:
                raise ScpiCommunicationError(
                    "SCPI connection was not initialized"
                )

            payload = f"{normalized_command}\n".encode("ascii")

            logger.debug("SCPI TX: %s", normalized_command)

            try:
                self._writer.write(payload)
                await self._writer.drain()

            except (ConnectionError, OSError) as exc:
                await self.close()
                raise ScpiCommunicationError(
                    f"SCPI write failed for "
                    f"{normalized_command!r}: {exc}"
                ) from exc

    async def query(self, command: str) -> str:
        """
        Send one SCPI query and return its response.

        A lock ensures that concurrent callers cannot mix commands and
        responses on the same TCP connection.
        """

        normalized_command = command.strip()

        if not normalized_command:
            raise ValueError("SCPI command must not be empty")

        if not normalized_command.endswith("?"):
            raise ValueError(
                f"SCPI query must end with '?': {normalized_command}"
            )

        async with self._command_lock:
            await self.connect()

            if self._reader is None or self._writer is None:
                raise ScpiCommunicationError(
                    "SCPI connection was not initialized"
                )

            payload = f"{normalized_command}\n".encode("ascii")

            logger.debug("SCPI TX: %s", normalized_command)

            try:
                self._writer.write(payload)
                await self._writer.drain()

                async with asyncio.timeout(self.response_timeout):
                    raw_response = await self._reader.readline()

            except TimeoutError as exc:
                await self.close()
                raise ScpiCommunicationError(
                    f"Timed out waiting for response to "
                    f"{normalized_command!r}"
                ) from exc

            except (ConnectionError, OSError) as exc:
                await self.close()
                raise ScpiCommunicationError(
                    f"SCPI communication failed for "
                    f"{normalized_command!r}: {exc}"
                ) from exc

            if not raw_response:
                await self.close()
                raise ScpiCommunicationError(
                    "SCPI instrument closed the connection "
                    f"while processing {normalized_command!r}"
                )

            response = raw_response.decode(
                "ascii",
                errors="replace",
            ).strip()

            logger.debug(
                "SCPI RX for %s: %s",
                normalized_command,
                response,
            )

            return response

    async def __aenter__(self) -> ScpiTcpClient:
        await self.connect()
        return self

    async def __aexit__(
        self,
        exc_type: object,
        exc_value: object,
        traceback: object,
    ) -> None:
        await self.close()


async def receive_can_message(
    bus: can.BusABC,
    *,
    timeout: float = 0.2,
) -> can.Message | None:
    """
    Receive one CAN message without blocking the asyncio event loop.

    python-can's bus.recv() is synchronous, so it is executed in a worker
    thread through asyncio.to_thread().
    """

    if timeout <= 0:
        raise ValueError("CAN receive timeout must be greater than zero")

    return await asyncio.to_thread(
        bus.recv,
        timeout,
    )


async def collect_can_messages(
    bus: can.BusABC,
    stop_event: asyncio.Event,
    output: list[CanSample],
    *,
    receive_timeout: float = 0.2,
    arbitration_id: int | None = None,
) -> None:
    """
    Continuously collect CAN messages until stop_event is set.

    Args:
        bus:
            Open python-can bus instance.

        stop_event:
            Shared asyncio event used for graceful shutdown.

        output:
            List where captured messages are stored.

        receive_timeout:
            Maximum time for one bus.recv() call. A short timeout allows
            the service to notice stop_event without a long delay.

        arbitration_id:
            Optional CAN ID filter applied in this service. If None, all
            received messages are recorded.
    """

    logger.info("CAN collection service started")

    try:
        while not stop_event.is_set():
            message = await receive_can_message(
                bus,
                timeout=receive_timeout,
            )

            if message is None:
                continue

            if (
                arbitration_id is not None
                and message.arbitration_id != arbitration_id
            ):
                continue

            sample = CanSample(
                received_at=time.monotonic(),
                arbitration_id=message.arbitration_id,
                data=bytes(message.data),
                is_extended_id=message.is_extended_id,
            )

            output.append(sample)

            logger.debug(
                "CAN RX: id=0x%X data=%s",
                sample.arbitration_id,
                sample.data.hex(" "),
            )

    except asyncio.CancelledError:
        logger.info("CAN collection service was cancelled")
        raise

    except can.CanError:
        logger.exception("CAN communication failed")
        raise

    finally:
        logger.info(
            "CAN collection service stopped; messages=%d",
            len(output),
        )


async def poll_scpi_instrument(
    client: ScpiTcpClient,
    stop_event: asyncio.Event,
    output: list[InstrumentSample],
    *,
    command: str = "MEAS:VOLT?",
    interval: float = 0.1,
) -> None:
    """
    Periodically query a SCPI-over-TCP instrument.

    The schedule uses a monotonic absolute time grid. This prevents the
    command execution time from being added to every polling interval.
    """

    if interval <= 0:
        raise ValueError("SCPI polling interval must be greater than zero")

    normalized_command = command.strip()

    if not normalized_command:
        raise ValueError("SCPI polling command must not be empty")

    logger.info(
        "SCPI polling service started: command=%s interval=%.3f s",
        normalized_command,
        interval,
    )

    loop = asyncio.get_running_loop()
    next_poll_time = loop.time()

    try:
        while not stop_event.is_set():
            response = await client.query(normalized_command)

            output.append(
                InstrumentSample(
                    received_at=time.monotonic(),
                    command=normalized_command,
                    response=response,
                )
            )

            next_poll_time += interval
            remaining_time = next_poll_time - loop.time()

            if remaining_time <= 0:
                # The operation took longer than one period.
                # Reset the schedule instead of trying to execute many
                # delayed polls immediately.
                next_poll_time = loop.time()
                continue

            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=remaining_time,
                )
            except TimeoutError:
                # Normal case: the interval expired and the next query
                # should be sent.
                pass

    except asyncio.CancelledError:
        logger.info("SCPI polling service was cancelled")
        raise


    finally:
        logger.info(
            "SCPI polling service stopped; samples=%d",
            len(output),
        )


async def run_concurrent_communication(
    bus: can.BusABC,
    *,
    scpi_host: str,
    scpi_port: int,
    duration: float,
    scpi_command: str = "MEAS:VOLT?",
    scpi_interval: float = 0.1,
    can_receive_timeout: float = 0.2,
    can_arbitration_id: int | None = None,
    scpi_connect_timeout: float = 2.0,
    scpi_response_timeout: float = 2.0,
) -> AsyncRunResult:
    """
    Run CAN reception and SCPI polling concurrently.

    This function is the asynchronous coordination layer.

    During the same test window, asyncio coordinates:

    - blocking CAN reception through asyncio.to_thread();
    - native asynchronous TCP communication with the SCPI instrument;
    - periodic instrument polling;
    - the overall execution duration;
    - graceful shutdown of both services.

    If either communication service raises an exception, asyncio.TaskGroup
    cancels the other service and propagates the failure to the caller.
    """

    if duration <= 0:
        raise ValueError("duration must be greater than zero")

    result = AsyncRunResult()
    stop_event = asyncio.Event()

    scpi_client = ScpiTcpClient(
        scpi_host,
        scpi_port,
        connect_timeout=scpi_connect_timeout,
        response_timeout=scpi_response_timeout,
    )

    logger.info(
        "Starting concurrent communication for %.3f seconds",
        duration,
    )

    started_at = time.monotonic()

    try:
        async with asyncio.TaskGroup() as task_group:
            task_group.create_task(
                collect_can_messages(
                    bus,
                    stop_event,
                    result.can_messages,
                    receive_timeout=can_receive_timeout,
                    arbitration_id=can_arbitration_id,
                ),
                name="can-message-collector",
            )

            task_group.create_task(
                poll_scpi_instrument(
                    scpi_client,
                    stop_event,
                    result.instrument_samples,
                    command=scpi_command,
                    interval=scpi_interval,
                ),
                name="scpi-instrument-poller",
            )

            try:
                await asyncio.sleep(duration)
            finally:
                stop_event.set()

    finally:
        stop_event.set()
        await scpi_client.close()

    elapsed = time.monotonic() - started_at

    logger.info(
        "Concurrent communication completed in %.3f seconds: "
        "CAN messages=%d, instrument samples=%d",
        elapsed,
        result.can_message_count,
        result.instrument_sample_count,
    )

    return result