# CAN LRU Test Framework

![CI](https://github.com/AlexSQE/can-lru-test-framework/actions/workflows/ci.yml/badge.svg)

Pytest-based verification framework for a simulated CAN LRU — a Battery
Management Unit emulated on a virtual CAN bus. Demonstrates a
hardware-in-the-loop-ready architecture: tests interact with the DUT only
through the bus, so switching from the emulator to real hardware is a
one-line bus configuration change.

**Stack:** Python 3.12, python-can, cantools (DBC), pytest, pandas, matplotlib

## Architecture

    pytest tests  <──── virtual CAN bus ────>  BMU emulator (thread)
         │                                          │
         └── CSV log ──> pandas analysis ──> HTML report + plots

- The CAN interface is defined in [`dbc/bmu.dbc`](dbc/bmu.dbc)
- The emulator publishes `BMU_Status` (voltage, current, SoC, fault code,
  heartbeat counter) every 100 ms and supports fault injection
  (silent-DUT mode) for negative testing

## What is verified

- Heartbeat presence, period (100 ms ± 50 ms) and counter continuity
- All signals stay within DBC-defined physical limits (parametrized)
- Published telemetry reflects device state changes
- Negative case: loss of heartbeat is detected

## Quickstart

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e .
    pytest -v

## Log analysis demo

    python scripts/record_log.py     # record 3 s of bus traffic
    python scripts/make_report.py    # pandas stats + plots -> reports/report.html
    
    ![Sample report](docs/report_screenshot.png)

## Roadmap

- Request/response command handling (UDS-style)
- Run against SocketCAN (vcan) on Linux
- Jitter budget analysis per aerospace-style timing requirements