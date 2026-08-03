"""Shared pytest fixtures: emulator (DUT) and listener (test equipment)."""

import can
import cantools
import pytest

from can_lru.emulator import BMUEmulator, DBC_PATH

CHANNEL = "pytest-bus"


@pytest.fixture(scope="session")
def db():
    """DBC database, loaded once per test session."""
    return cantools.database.load_file(DBC_PATH)


@pytest.fixture
def emulator():
    """Running BMU emulator; stopped automatically after the test."""
    emu = BMUEmulator(channel=CHANNEL)
    emu.start()
    yield emu
    emu.stop()


@pytest.fixture
def listener():
    """Test-equipment node on the same virtual bus."""
    bus = can.Bus(interface="virtual", channel=CHANNEL)
    yield bus
    bus.shutdown()