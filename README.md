# CAN LRU Test Framework

![CI](https://github.com/AlexSQE/can-lru-test-framework/actions/workflows/ci.yml/badge.svg)

Pytest-based verification framework for a simulated CAN Line Replaceable Unit (LRU).
The example Device Under Test (DUT) is a Battery Management Unit (BMU)
emulated on a virtual CAN bus.

The architecture is hardware-in-the-loop (HIL) ready: tests interact with
the DUT only through the CAN bus, so switching from the emulator to real
hardware requires only a bus configuration change. The project mirrors,
at small scale, the architecture of a manufacturing test station: a DUT
on a bus, a test executive, and a data pipeline from raw traffic to a
verification report.

**Stack:** Python 3.12, python-can, cantools (DBC), pytest, pandas, matplotlib

---

## Architecture

```text
pytest tests  <──── virtual CAN bus ────>  BMU emulator (thread)
     │                                          │
     └── CSV log ──> pandas analysis ──> HTML report + plots
```

- CAN messages are defined in [`dbc/bmu.dbc`](dbc/bmu.dbc)
- The emulator publishes `BMU_Status` every 100 ms
- Device state (voltage, current, SoC, fault code) can be modified by tests
- Fault injection is supported through a silent-DUT mode

---

## What is Verified

- Heartbeat timing: mean period 100 ms ± 10 ms, jitter within ±20 ms
- Heartbeat counter continuity
- DBC-defined signal limits through parameterized tests
- Telemetry reflects changes to the emulated device state
- Loss of heartbeat detection through negative testing

Tests run against a DUT emulator with fault injection. The same test
suite is designed to run against real hardware through a physical CAN
interface with minimal configuration changes.

---

## Test Design Notes

- Pytest yield fixtures manage the full DUT lifecycle, including setup and teardown
- Signal limits are read from the DBC instead of being duplicated in tests
- Negative scenarios use fault injection rather than mocking the CAN bus
- Bus helpers use monotonic deadlines to prevent indefinite waits
- The emulator schedules transmissions on an absolute time grid to prevent cumulative timing drift
- A thread-safe event provides responsive and controlled shutdown

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e .
pytest -v
```

---

## Log Analysis Demo

```bash
python scripts/record_log.py
python scripts/make_report.py
```

The analysis pipeline:

- records decoded CAN traffic incrementally to CSV
- computes per-signal statistics with pandas
- calculates heartbeat intervals per CAN ID, making the analysis robust to mixed CAN traffic
- generates telemetry and interval-distribution plots
- produces an HTML report

The analysis helped identify cumulative heartbeat timing drift caused by
naive sleep-based scheduling. The emulator was updated to schedule
transmissions on an absolute time grid, preventing message transmission
time from being added to every heartbeat period.

![Sample report](docs/report_screenshot.png)

---

## Roadmap

- Request/response command handling (UDS-style)
- Support SocketCAN (`vcan`) on Linux
- CAN error-frame simulation
- Jitter budget analysis for aerospace-style timing requirements