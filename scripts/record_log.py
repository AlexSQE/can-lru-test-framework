"""Record decoded BMU traffic to a CSV log for offline analysis."""

import csv
import time
from pathlib import Path

import can
import cantools

from can_lru.emulator import BMUEmulator, DBC_PATH

DURATION_S = 3.0
LOG_PATH = Path(__file__).parent.parent / "logs" / "bmu_log.csv"

db = cantools.database.load_file(DBC_PATH)
emulator = BMUEmulator(channel="record")
listener = can.Bus(interface="virtual", channel="record")

emulator.start()
rows = []
deadline = time.monotonic() + DURATION_S
try:
    while time.monotonic() < deadline:
        msg = listener.recv(timeout=0.2)
        if msg is None:
            continue
        decoded = db.decode_message(msg.arbitration_id, msg.data)
        decoded["timestamp"] = msg.timestamp
        rows.append(decoded)
finally:
    emulator.stop()
    listener.shutdown()

with open(LOG_PATH, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"Recorded {len(rows)} frames -> {LOG_PATH}")