"""End-to-end tests for concurrent CAN and SCPI communication."""

from __future__ import annotations

import pytest

from can_lru.async_services import run_concurrent_communication
from can_lru.scpi_emulator import ScpiInstrumentEmulator


@pytest.mark.asyncio
async def test_can_and_scpi_communication_run_concurrently(
    emulator,
    listener,
) -> None:
    """
    Verify that asyncio coordinates two I/O channels at the same time:

    1. CAN heartbeat reception from the BMU emulator.
    2. SCPI-over-TCP polling of the simulated instrument.

    The existing ``emulator`` fixture starts the BMU transmitter, while
    ``listener`` provides the test-equipment CAN node.
    """

    async with ScpiInstrumentEmulator() as scpi_emulator:
        result = await run_concurrent_communication(
            listener,
            scpi_host=scpi_emulator.host,
            scpi_port=scpi_emulator.port,
            duration=0.5,
            scpi_command="MEAS:VOLT?",
            scpi_interval=0.1,
            can_receive_timeout=0.05,
        )

    # The BMU emulator sends one CAN frame every 100 ms.
    assert result.can_message_count >= 3

    # The SCPI instrument is polled every 100 ms.
    assert result.instrument_sample_count >= 3

    # Verify that real CAN payloads were collected.
    assert all(
        sample.arbitration_id >= 0
        for sample in result.can_messages
    )
    assert all(
        len(sample.data) > 0
        for sample in result.can_messages
    )

    # The default voltage in ScpiInstrumentState is 12.0 V.
    assert all(
        sample.command == "MEAS:VOLT?"
        for sample in result.instrument_samples
    )
    assert all(
        float(sample.response) == pytest.approx(12.0)
        for sample in result.instrument_samples
    )


@pytest.mark.asyncio
async def test_scpi_measurement_reflects_emulator_state(
    emulator,
    listener,
) -> None:
    """Verify that async polling returns the configured instrument value."""

    async with ScpiInstrumentEmulator() as scpi_emulator:
        scpi_emulator.state.voltage = 13.75

        result = await run_concurrent_communication(
            listener,
            scpi_host=scpi_emulator.host,
            scpi_port=scpi_emulator.port,
            duration=0.35,
            scpi_command="MEAS:VOLT?",
            scpi_interval=0.1,
            can_receive_timeout=0.05,
        )

    assert result.can_message_count >= 2
    assert result.instrument_sample_count >= 2

    measured_voltages = [
        float(sample.response)
        for sample in result.instrument_samples
    ]

    assert measured_voltages
    assert all(
        voltage == pytest.approx(13.75)
        for voltage in measured_voltages
    )
