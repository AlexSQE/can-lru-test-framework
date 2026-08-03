"""
Asynchronous SCPI-over-TCP instrument emulator.

The emulator accepts newline-terminated SCPI commands and returns
newline-terminated responses.

Supported commands:

    *IDN?
    MEAS:VOLT?
    MEAS:CURR?
    MEAS:TEMP?
    OUTP?
    OUTP ON
    OUTP OFF
    VOLT <value>
    CURR <value>
    SYST:ERR?
    *RST

This module is intended for tests and local development. It provides a
simulated instrument that can be polled concurrently with CAN communication.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field


logger = logging.getLogger(__name__)


@dataclass
class ScpiInstrumentState:
    """Mutable state of the simulated instrument."""

    manufacturer: str = "SIMULATED"
    model: str = "SIM-PSU-100"
    serial_number: str = "SIM0001"
    firmware_version: str = "1.0"

    voltage: float = 12.0
    current: float = 1.5
    temperature: float = 25.0
    output_enabled: bool = True

    response_delay: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def identification(self) -> str:
        """Return a SCPI-compatible identification string."""

        return (
            f"{self.manufacturer},"
            f"{self.model},"
            f"{self.serial_number},"
            f"{self.firmware_version}"
        )

    def reset(self) -> None:
        """Restore the simulated instrument to its default state."""

        self.voltage = 12.0
        self.current = 1.5
        self.temperature = 25.0
        self.output_enabled = True
        self.response_delay = 0.0
        self.errors.clear()


class ScpiCommandError(ValueError):
    """Raised when a SCPI command is invalid."""


class ScpiInstrumentEmulator:
    """
    Asynchronous SCPI-over-TCP instrument emulator.

    Example:

        emulator = ScpiInstrumentEmulator()

        await emulator.start()

        print(emulator.host)
        print(emulator.port)

        await emulator.stop()

    The emulator uses port 0 by default, allowing the operating system to
    select an available TCP port. This is useful for automated tests.
    """

    def __init__(
            self,
            host: str = "127.0.0.1",
            port: int = 0,
            *,
            state: ScpiInstrumentState | None = None,
    ) -> None:
        if not host:
            raise ValueError("host must not be empty")

        if not 0 <= port <= 65535:
            raise ValueError(f"Invalid TCP port: {port}")

        self.host = host
        self.port = port
        self.state = state or ScpiInstrumentState()

        self._server: asyncio.AbstractServer | None = None

    @property
    def is_running(self) -> bool:
        """Return True when the TCP server is active."""

        return self._server is not None and self._server.is_serving()

    async def start(self) -> None:
        """
        Start the SCPI TCP server.
        """

        if self.is_running:
            return

        self._server = await asyncio.start_server(
            self._handle_client,
            host=self.host,
            port=self.port,
        )

        sockets = self._server.sockets

        if not sockets:
            await self.stop()
            raise RuntimeError("SCPI emulator started without a TCP socket")

        socket_address = sockets[0].getsockname()

        self.port = int(socket_address[1])

        logger.info(
            "SCPI emulator started at %s:%d",
            self.host,
            self.port,
        )

    async def stop(self) -> None:
        """Stop the SCPI emulator."""

        server = self._server
        self._server = None

        if server is None:
            return

        server.close()
        await server.wait_closed()

        logger.info("SCPI emulator stopped")

    async def _handle_client(
            self,
            reader: asyncio.StreamReader,
            writer: asyncio.StreamWriter,
    ) -> None:
        """Handle one TCP client connection."""

        peer_name = writer.get_extra_info("peername")

        logger.debug(
            "SCPI client connected: %s",
            peer_name,
        )

        try:
            while True:
                raw_command = await reader.readline()

                if not raw_command:
                    break

                command = raw_command.decode(
                    "ascii",
                    errors="replace",
                ).strip()

                if not command:
                    continue

                logger.debug(
                    "SCPI RX from %s: %s",
                    peer_name,
                    command,
                )

                if self.state.response_delay > 0:
                    await asyncio.sleep(self.state.response_delay)

                response = self.execute(command)

                if response is not None:
                    writer.write(
                        f"{response}\n".encode("ascii")
                    )
                    await writer.drain()

                    logger.debug(
                        "SCPI TX to %s: %s",
                        peer_name,
                        response,
                    )

        except asyncio.CancelledError:
            logger.debug(
                "SCPI client task cancelled: %s",
                peer_name,
            )
            raise

        except (
            ConnectionError,
            OSError,
            UnicodeError,
        ):
            logger.exception(
                "SCPI client communication failed: %s",
                peer_name,
            )
        finally:
            if not writer.is_closing():
                writer.close()

            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                logger.debug(
                    "Error while closing SCPI client connection",
                    exc_info=True,
                )

            logger.debug(
                "SCPI client disconnected: %s",
                peer_name,
            )

    def execute(self, command: str) -> str | None:
        """
        Execute one SCPI command.

        Query commands return a response.
        Setter commands return None.

        Invalid commands are added to the SCPI error queue and do not produce
        an unsolicited TCP response. The client can retrieve the error later
        with SYST:ERR?.
        """

        normalized = " ".join(
            command.strip().upper().split()
        )

        try:
            return self._execute_validated(normalized)

        except ScpiCommandError as exc:
            error_message = f'-113,"{exc}"'
            self.state.errors.append(error_message)

            logger.warning(
                "Invalid SCPI command %r: %s",
                command,
                exc,
            )

            return None

    def _execute_validated(
        self,
        command: str,
    ) -> str | None:
        """Execute a normalized SCPI command."""

        if not command:
            raise ScpiCommandError("Empty command")

        if command == "*IDN?":
            return self.state.identification

        if command == "*RST":
            self.state.reset()
            return None

        if command == "MEAS:VOLT?":
            return f"{self.state.voltage:.6f}"

        if command == "MEAS:CURR?":
            return f"{self.state.current:.6f}"

        if command == "MEAS:TEMP?":
            return f"{self.state.temperature:.6f}"

        if command == "OUTP?":
            return "1" if self.state.output_enabled else "0"

        if command == "OUTP ON":
            self.state.output_enabled = True
            return None

        if command == "OUTP OFF":
            self.state.output_enabled = False
            return None

        if command.startswith("VOLT "):
            self.state.voltage = self._parse_float_argument(
                command,
                prefix="VOLT ",
            )
            return None

        if command.startswith("CURR "):
            self.state.current = self._parse_float_argument(
                command,
                prefix="CURR ",
            )
            return None

        if command == "SYST:ERR?":
            if self.state.errors:
                return self.state.errors.pop(0)

            return '0,"No error"'

        raise ScpiCommandError(
            f"Undefined header: {command}"
        )

    @staticmethod
    def _parse_float_argument(
        command: str,
        *,
        prefix: str,
    ) -> float:
        """Parse a numeric argument from a setter command."""

        raw_value = command.removeprefix(prefix).strip()

        if not raw_value:
            raise ScpiCommandError(
                f"Missing value for {prefix.strip()}"
            )

        try:
            return float(raw_value)
        except ValueError as exc:
            raise ScpiCommandError(
                f"Invalid numeric value: {raw_value}"
            ) from exc

    async def __aenter__(
        self,
    ) -> ScpiInstrumentEmulator:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: object,
        exc_value: object,
        traceback: object,
    ) -> None:
        await self.stop()


async def main() -> None:
    """
    Run the emulator manually until interrupted.

    Start with:

        python -m can_lru.scpi_emulator
    """

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s "
            "%(levelname)s "
            "%(name)s: "
            "%(message)s"
        ),
    )

    emulator = ScpiInstrumentEmulator(
        host="127.0.0.1",
        port=5025,
    )

    await emulator.start()

    logger.info(
        "Try: printf '*IDN?\\n' | nc %s %d",
        emulator.host,
        emulator.port,
    )

    try:
        await asyncio.Event().wait()
    finally:
        await emulator.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass