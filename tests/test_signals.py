"""Signal-level verification: values stay within DBC-defined limits."""

import time

import pytest

from can_lru.bus_utils import recv_status


@pytest.mark.parametrize(
    "signal_name",
    [
        "pack_voltage",
        "pack_current",
        "soc",
        "fault_code",
        "heartbeat_counter",
    ],
)
def test_signal_within_dbc_limits(emulator, listener, db, signal_name):
    """Each published signal respects min/max from the DBC."""
    signals, _ = recv_status(listener, db)
    assert signals is not None

    sig_def = db.get_message_by_name("BMU_Status").get_signal_by_name(signal_name)
    value = signals[signal_name]
    assert sig_def.minimum is not None
    assert sig_def.maximum is not None
    assert sig_def.minimum <= value <= sig_def.maximum, (
        f"{signal_name}={value} outside [{sig_def.minimum}, {sig_def.maximum}]"
    )


def test_updated_state_is_published(emulator, listener, db):
    """Changing device state is reflected in a subsequent frame."""
    emulator.soc = 15.0

    deadline = time.monotonic() + 1.0

    while time.monotonic() < deadline:
        signals, _ = recv_status(listener, db, timeout=0.2)

        if signals is not None and signals["soc"] == 15.0:
            return

    pytest.fail("Updated SoC value was not published within timeout.")
