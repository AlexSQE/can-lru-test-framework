"""Bus helper utilities shared by tests and scripts."""

import time


def recv_status(listener, db, timeout=1.0):
    """Wait for the next BMU_Status frame on the bus.

    Returns (decoded_signals, timestamp) or (None, None) on timeout.
    Frames with other arbitration IDs are skipped.
    """
    status_id = db.get_message_by_name("BMU_Status").frame_id
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msg = listener.recv(timeout=0.2)
        if msg is not None and msg.arbitration_id == status_id:
            return db.decode_message(msg.arbitration_id, msg.data), msg.timestamp
    return None, None