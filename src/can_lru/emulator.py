"""BMU emulator that represents an independent DUT on the CAN bus.

The emulator runs in a background thread and periodically publishes
BMU_Status frames, similar to a real embedded device.
"""

from __future__ import annotations

import threading
import time
import warnings
from pathlib import Path

import can
import cantools

# Path to the DBC file: three levels up from this file, then dbc/bmu.dbc
DBC_PATH = Path(__file__).parent.parent.parent / "dbc" / "bmu.dbc"


class BMUEmulator:
    """Emulates a BMU (Battery Management Unit) on a virtual CAN bus.

    Runs a background thread that periodically publishes BMU_Status
    frames, like a real device would. Public attributes such as
    pack_voltage and soc represent the device state and can be modified
    by tests to simulate operating conditions.

    Note: multiple state fields are not updated atomically as a group,
    so a frame may capture a partially updated state. A lock can be added
    if consistent multi-field updates become necessary.
    """

    def __init__(self, channel: str = "test", period_s: float = 0.1) -> None:
        if period_s <= 0:
            raise ValueError("period_s must be positive.")

        self._channel = channel
        # heartbeat period, 0.1 s = 100 ms
        self._period_s = period_s
        self._db = cantools.database.load_file(DBC_PATH)
        self._status_msg = self._db.get_message_by_name("BMU_Status")

        # bus and thread are created in start(), not here
        self._bus: can.BusABC | None = None
        self._thread: threading.Thread | None = None
        # thread-safe "stop" flag for the worker thread
        self._stop_event = threading.Event()
        self._heartbeat_counter = 0

        # "device state" — what the BMU publishes on the bus.
        # Public attributes: tests will modify them to simulate conditions.
        self.pack_voltage = 400.0
        self.pack_current = -25.5
        self.soc = 80.0
        self.fault_code = 0
        self.heartbeat_enabled = True  # tests set False to simulate silent DUT

    def start(self) -> None:
        """Connect to the bus and start the transmitter thread."""
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("Emulator is already running.")

        self._bus = can.Bus(interface="virtual", channel=self._channel)
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name="bmu-emulator",
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread, then disconnect from the bus."""
        self._stop_event.set()

        if self._thread is not None:
            self._thread.join(timeout=2.0)

            if self._thread.is_alive():
                warnings.warn(
                    "Emulator thread did not stop within timeout.",
                    RuntimeWarning,
                    stacklevel=2,
                )
            else:
                self._thread = None

        if self._bus is not None:
            self._bus.shutdown()
            self._bus = None

    def _run(self) -> None:
        """Thread body: send BMU_Status on an absolute time grid.

        Scheduling from absolute time avoids cumulative drift:
        send duration is absorbed by the sleep, not added to it.
        """
        next_send = time.monotonic()
        while not self._stop_event.is_set():
            if self.heartbeat_enabled:
                self._send_status()
            next_send += self._period_s
            delay = next_send - time.monotonic()
            if delay > 0:
                self._stop_event.wait(delay)

    def _send_status(self) -> None:
        # encode physical values into 8 raw bytes per the DBC
        data = self._status_msg.encode(
            {
                "pack_voltage": self.pack_voltage,
                "pack_current": self.pack_current,
                "soc": self.soc,
                "fault_code": self.fault_code,
                "heartbeat_counter": self._heartbeat_counter,
            }
        )
        msg = can.Message(
            arbitration_id=self._status_msg.frame_id,
            data=data,
            is_extended_id=False,
        )
        self._bus.send(msg)
        # counter wraps 0..255, like in real devices
        self._heartbeat_counter = (self._heartbeat_counter + 1) % 256
