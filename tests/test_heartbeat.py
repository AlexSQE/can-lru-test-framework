"""Heartbeat verification: presence, period, counter behaviour."""

import time

import pytest

from can_lru.bus_utils import recv_status


TOLERANCE_S = 0.02          # per-interval jitter tolerance
MEAN_TOLERANCE_S = 0.01     # systematic drift tolerance
EXPECTED_PERIOD_S = 0.1
SAMPLE_COUNT = 20


def test_heartbeat_present(emulator, listener, db):
    """DUT publishes BMU_Status within the expected timeout."""
    signals, _ = recv_status(listener, db, timeout=0.5)

    assert signals is not None, "No BMU_Status received from DUT"


def test_heartbeat_period(emulator, listener, db):
    """Heartbeat has the correct average period with limited jitter."""
    timestamps = []

    while len(timestamps) < SAMPLE_COUNT:
        _, timestamp = recv_status(listener, db)

        assert timestamp is not None, (
            f"Heartbeat stopped after {len(timestamps)} received frames"
        )

        timestamps.append(timestamp)

    intervals = [
        current - previous
        for previous, current in zip(timestamps, timestamps[1:])
    ]

    average = sum(intervals) / len(intervals)
    rounded_intervals = [
        round(interval, 3)
        for interval in intervals
    ]

    assert abs(average - EXPECTED_PERIOD_S) <= MEAN_TOLERANCE_S, (
        f"Average period {average:.3f}s, "
        f"expected {EXPECTED_PERIOD_S:.3f}s "
        f"± {MEAN_TOLERANCE_S:.3f}s; "
        f"intervals={rounded_intervals}"
    )

    outliers = [
        interval
        for interval in intervals
        if abs(interval - EXPECTED_PERIOD_S) > TOLERANCE_S
    ]

    assert len(outliers) <= 1, (
        f"Too many heartbeat timing outliers: "
        f"{[round(interval, 3) for interval in outliers]}; "
        f"all intervals={rounded_intervals}"
    )


def test_heartbeat_counter_increments(emulator, listener, db):
    """Counter increases by 1 modulo 256 on consecutive frames."""
    first, _ = recv_status(listener, db)
    second, _ = recv_status(listener, db)

    assert first is not None and second is not None

    expected = (first["heartbeat_counter"] + 1) % 256

    assert second["heartbeat_counter"] == expected


def test_loss_of_heartbeat_detected(emulator, listener, db):
    """Negative case: silent DUT produces no new status frames."""
    emulator.heartbeat_enabled = False

    time.sleep(0.15)  # allow any in-progress transmission to complete

    while listener.recv(timeout=0.05) is not None:
        pass  # drain queued frames

    signals, _ = recv_status(listener, db, timeout=0.4)

    assert signals is None, (
        "DUT kept transmitting after heartbeat was disabled"
    )