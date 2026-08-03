from __future__ import annotations

import asyncio

import pytest

from can_lru.scpi_emulator import ScpiInstrumentEmulator



@pytest.mark.asyncio
async def test_invalid_setter_does_not_desynchronize_responses() -> None:
    async with ScpiInstrumentEmulator() as emulator:
        reader, writer = await asyncio.open_connection(
            emulator.host,
            emulator.port,
        )

        try:
            writer.write(b"BAD COMMAND\n")
            writer.write(b"MEAS:VOLT?\n")
            await writer.drain()

            response = await asyncio.wait_for(
                reader.readline(),
                timeout=1.0,
            )

            assert response.decode().strip() == "12.000000"

            writer.write(b"SYST:ERR?\n")
            await writer.drain()

            error = await asyncio.wait_for(
                reader.readline(),
                timeout=1.0,
            )

            assert "-113" in error.decode()

        finally:
            writer.close()
            await writer.wait_closed()