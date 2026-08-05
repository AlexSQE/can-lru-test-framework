"""Shared pytest fixtures: emulator (DUT) and listener (test equipment)."""

import can
import cantools
import pytest

from can_lru.emulator import DBC_PATH, BMUEmulator

CHANNEL = "pytest-bus"


@pytest.fixture(scope="session")
def db():
    """DBC database, loaded once per test session."""
    return cantools.database.load_file(DBC_PATH)


@pytest.fixture
def emulator(listener):
    """Running BMU emulator; stopped automatically after the test."""
    emu = BMUEmulator(channel=CHANNEL)
    emu.start()

    try:
        yield emu
    finally:
        emu.stop()


@pytest.fixture
def listener():
    """Test-equipment node on the same virtual bus."""
    bus = can.Bus(interface="virtual", channel=CHANNEL)

    try:
        yield bus
    finally:
        bus.shutdown()
