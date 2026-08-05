"""Bus helper utilities shared by tests and scripts."""

import time


def recv_status(listener, db, timeout=1.0):
    """Wait for the next BMU_Status frame on the bus.

    Returns (decoded_signals, timestamp) or (None, None) on timeout.
    Frames with other arbitration IDs are skipped.
    """
    status_message = db.get_message_by_name("BMU_Status")
    deadline = time.monotonic() + timeout

    while True:
        remaining = deadline - time.monotonic()

        if remaining <= 0:
            return None, None

        msg = listener.recv(timeout=min(0.2, remaining))

        if msg is None:
            continue

        if msg.arbitration_id != status_message.frame_id:
            continue

        decoded = status_message.decode(msg.data)

        return decoded, msg.timestamp
