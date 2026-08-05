"""Record decoded BMU traffic to a CSV log for offline analysis.

Frames are written incrementally instead of being accumulated in memory.
This supports long recordings and reduces data loss if recording stops
unexpectedly.
"""

import csv
import time
from pathlib import Path

import can
import cantools

from can_lru.emulator import DBC_PATH, BMUEmulator

DURATION_S = 3.0
LOG_PATH = Path(__file__).parent.parent / "logs" / "bmu_log.csv"


def all_fieldnames(db):
    """Collect CSV columns from the DBC up front: for streaming we
    must know the header before the first row is written."""
    names = ["timestamp", "arbitration_id", "raw_data"]
    for message in db.messages:
        for signal in message.signals:
            if signal.name not in names:
                names.append(signal.name)
    return names


db = cantools.database.load_file(DBC_PATH)

emulator = BMUEmulator(channel="record")
listener = can.Bus(interface="virtual", channel="record")

LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
frames = 0
deadline = time.monotonic() + DURATION_S

with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=all_fieldnames(db), restval="")
    writer.writeheader()

    emulator.start()
    try:
        while time.monotonic() < deadline:
            msg = listener.recv(timeout=0.2)
            if msg is None:
                continue
            decoded = db.decode_message(msg.arbitration_id, msg.data)
            decoded["timestamp"] = msg.timestamp
            decoded["arbitration_id"] = msg.arbitration_id
            decoded["raw_data"] = msg.data.hex()
            writer.writerow(
                decoded
            )  # write each frame without accumulating rows in memory
            frames += 1
    finally:
        emulator.stop()
        listener.shutdown()

if frames == 0:
    print("No CAN frames were received.")
    raise SystemExit(1)

print(f"Recorded {frames} frames -> {LOG_PATH}")
