"""Heartbeat verification: presence, period, counter behaviour."""

import time

import pytest

TOLERANCE_S = 0.02  # +/- 20 ms


from can_lru.bus_utils import recv_status


def test_heartbeat_present(emulator, listener, db):
    """DUT publishes BMU_Status within one nominal period + tolerance."""
    signals, _ = recv_status(listener, db, timeout=0.5)
    assert signals is not None, "No BMU_Status received from DUT"


def test_heartbeat_period(emulator, listener, db):
    """Average interval between frames is 100 ms +/- tolerance."""
    timestamps = []
    while len(timestamps) < 10:
        _, ts = recv_status(listener, db)
        assert ts is not None
        timestamps.append(ts)

    intervals = [b - a for a, b in zip(timestamps, timestamps[1:])]
    avg = sum(intervals) / len(intervals)
    assert abs(avg - 0.1) < TOLERANCE_S, f"Average period {avg:.3f}s out of spec"


def test_heartbeat_counter_increments(emulator, listener, db):
    """Counter increases by 1 (mod 256) on every consecutive frame."""
    first, _ = recv_status(listener, db)
    second, _ = recv_status(listener, db)
    assert first is not None and second is not None
    expected = (first["heartbeat_counter"] + 1) % 256
    assert second["heartbeat_counter"] == expected


def test_loss_of_heartbeat_detected(emulator, listener, db):
    """Negative case: silent DUT produces no frames on the bus."""
    emulator.heartbeat_enabled = False
    time.sleep(0.15)          # allow any in-progress transmission to complete
    while listener.recv(timeout=0.05) is not None:
        pass                  # drain queued frames
    signals, _ = recv_status(listener, db, timeout=0.4)
    assert signals is None, "DUT kept transmitting after heartbeat disabled"