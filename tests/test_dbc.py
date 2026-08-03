"""DBC sanity tests: file parses, encode/decode roundtrip works."""

import cantools
from pathlib import Path

DBC_PATH = Path(__file__).parent.parent / "dbc" / "bmu.dbc"


def test_dbc_loads():
    """DBC file parses without errors."""
    db = cantools.database.load_file(DBC_PATH)
    assert db.get_message_by_name("BMU_Status") is not None


def test_encode_decode_roundtrip():
    """Physical values -> raw bytes -> physical values, unchanged."""
    db = cantools.database.load_file(DBC_PATH)
    msg = db.get_message_by_name("BMU_Status")

    values = {
        "pack_voltage": 400.0,
        "pack_current": -25.5,
        "soc": 80.0,
        "fault_code": 0,
        "heartbeat_counter": 42,
    }

    raw_bytes = msg.encode(values)   # physical -> 8 bytes
    decoded = msg.decode(raw_bytes)  # 8 bytes -> physical

    assert decoded["soc"] == 80.0
    assert decoded["pack_voltage"] == 400.0
    assert decoded["heartbeat_counter"] == 42