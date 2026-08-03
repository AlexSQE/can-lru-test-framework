"""Signal-level verification: values stay within DBC-defined limits."""

import pytest

from can_lru.bus_utils import recv_status


@pytest.mark.parametrize("signal_name", [
    "pack_voltage",
    "pack_current",
    "soc",
    "fault_code",
])
def test_signal_within_dbc_limits(emulator, listener, db, signal_name):
    """Each published signal respects min/max from the DBC."""
    signals, _ = recv_status(listener, db)
    assert signals is not None

    sig_def = db.get_message_by_name("BMU_Status").get_signal_by_name(signal_name)
    value = signals[signal_name]
    assert sig_def.minimum <= value <= sig_def.maximum, (
        f"{signal_name}={value} outside [{sig_def.minimum}, {sig_def.maximum}]"
    )


def test_updated_state_is_published(emulator, listener, db):
    """Changing device state is reflected in the next frames."""
    emulator.soc = 15.0
    # skip a couple of frames that may contain the old value
    recv_status(listener, db)
    recv_status(listener, db)
    signals, _ = recv_status(listener, db)
    assert signals is not None
    assert signals["soc"] == 15.0