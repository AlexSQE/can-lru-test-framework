"""DBC sanity tests: file parses, encode/decode roundtrip works."""

from pathlib import Path

import cantools
import pytest

DBC_PATH = Path(__file__).parent.parent / "dbc" / "bmu.dbc"


def test_dbc_loads():
    """DBC file parses without errors."""
    db = cantools.database.load_file(DBC_PATH)
    assert db.get_message_by_name("BMU_Status") is not None


def test_encode_decode_roundtrip():
    """Physical values survive a DBC encode/decode roundtrip."""
    db = cantools.database.load_file(DBC_PATH)
    msg = db.get_message_by_name("BMU_Status")

    values = {
        "pack_voltage": 400.0,
        "pack_current": -25.5,
        "soc": 80.0,
        "fault_code": 0,
        "heartbeat_counter": 42,
    }

    raw_bytes = msg.encode(values)
    decoded = msg.decode(raw_bytes)

    assert decoded["pack_voltage"] == pytest.approx(values["pack_voltage"])
    assert decoded["pack_current"] == pytest.approx(values["pack_current"])
    assert decoded["soc"] == pytest.approx(values["soc"])

    assert decoded["fault_code"] == values["fault_code"]
    assert decoded["heartbeat_counter"] == values["heartbeat_counter"]
