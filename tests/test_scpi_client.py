from __future__ import annotations

import pytest

from can_lru.async_services import (
    ScpiCommunicationError,
    ScpiTcpClient,
)
from can_lru.scpi_emulator import ScpiInstrumentEmulator


@pytest.mark.asyncio
async def test_scpi_client_write_then_query() -> None:
    async with ScpiInstrumentEmulator() as emulator:
        async with ScpiTcpClient(
            emulator.host,
            emulator.port,
        ) as client:
            await client.write("VOLT 13.5")

            response = await client.query("MEAS:VOLT?")

            assert float(response) == pytest.approx(13.5)


@pytest.mark.asyncio
async def test_query_rejects_non_query_command() -> None:
    async with ScpiInstrumentEmulator() as emulator:
        async with ScpiTcpClient(
            emulator.host,
            emulator.port,
        ) as client:
            with pytest.raises(ValueError):
                await client.query("VOLT 13.5")


@pytest.mark.asyncio
async def test_scpi_query_timeout() -> None:
    slow_instrument_delay = 0.2
    short_client_timeout = 0.05

    async with ScpiInstrumentEmulator() as emulator:
        emulator.state.response_delay = slow_instrument_delay

        client = ScpiTcpClient(
            emulator.host,
            emulator.port,
            response_timeout=short_client_timeout,
        )

        try:
            with pytest.raises(ScpiCommunicationError):
                await client.query("MEAS:VOLT?")
        finally:
            await client.close()


@pytest.mark.asyncio
async def test_write_rejects_query_command() -> None:
    async with ScpiInstrumentEmulator() as emulator:
        async with ScpiTcpClient(
            emulator.host,
            emulator.port,
        ) as client:
            with pytest.raises(ValueError):
                await client.write("MEAS:VOLT?")