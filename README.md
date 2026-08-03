# CAN LRU Test Framework

![CI](https://github.com/AlexSQE/can-lru-test-framework/actions/workflows/ci.yml/badge.svg)

Pytest-based verification framework for a simulated CAN Line Replaceable Unit (LRU).

The example Device Under Test (DUT) is a Battery Management Unit (BMU)
emulated on a virtual CAN bus.

The project demonstrates a small manufacturing test architecture with:

- a DUT communicating over CAN;
- a Python test executive;
- concurrent CAN and instrument communication coordinated with `asyncio`;
- a simulated SCPI-over-TCP instrument;
- automated test execution and reporting;
- a data pipeline from raw CAN traffic to analysis, plots, and an HTML report.

The architecture is hardware-in-the-loop (HIL) ready. Test logic interacts
with the DUT through the CAN communication layer, so switching from the
simulated CAN bus to real hardware requires only a bus configuration change.

**Stack:** Python 3.12, asyncio, python-can, cantools (DBC), Pytest,
pytest-asyncio, pandas, matplotlib

---

## Architecture

```text
                              ┌─────────────────────────┐
                              │  Python test executive  │
                              │  Pytest + asyncio       │
                              └────────────┬────────────┘
                                           │
                       asyncio.TaskGroup coordinates
                         concurrent communication
                                           │
                 ┌─────────────────────────┴─────────────────────────┐
                 │                                                   │
                 ▼                                                   ▼
      CAN message collection                              SCPI instrument polling
      asyncio.to_thread()                                 native asyncio TCP streams
                 │                                                   │
                 ▼                                                   ▼
       Virtual CAN bus / DUT                              SCPI-over-TCP emulator
       BMU emulator (thread)                              asyncio TCP server
                 │
                 ▼
       CSV log → pandas analysis → HTML report + plots
```

The CAN receive API provided by `python-can` is synchronous and blocking.
The framework uses `asyncio.to_thread()` so CAN reception does not block
the event loop.

SCPI communication uses native asynchronous TCP streams through
`asyncio.open_connection()` and `asyncio.start_server()`.

Features:

- CAN messages are defined in `dbc/bmu.dbc`
- The BMU emulator publishes `BMU_Status` every 100 ms
- Device state includes voltage, current, state of charge, and fault code
- Fault injection is supported through a silent-DUT mode
- The SCPI emulator supports identification, voltage, current,
  temperature, output state, reset, and error queue commands

---

## Async Communication Services

The async communication layer coordinates two independent I/O channels
during the same test window:

1. CAN message reception from the simulated DUT
2. Periodic polling of a simulated SCPI instrument

The services execute concurrently through `asyncio.TaskGroup`.

Key design points:

- blocking CAN reads are executed with `asyncio.to_thread()`;
- SCPI communication uses native asyncio TCP streams;
- SCPI requests are serialized with `asyncio.Lock`;
- polling uses a monotonic schedule to reduce timing drift;
- if one communication service fails, `TaskGroup` automatically
  cancels the remaining tasks.

---

## What Is Verified

### CAN and DUT behavior

- Heartbeat timing (100 ms ± 10 ms)
- Heartbeat jitter
- Heartbeat counter continuity
- DBC-defined signal limits
- Telemetry reflects changes to DUT state
- Loss of heartbeat detection

### Async communication

- CAN reception and SCPI polling run concurrently
- SCPI polling returns the configured instrument state
- `query()` rejects commands that do not end with `?`
- `write()` rejects query commands
- Invalid setter commands do not desynchronize subsequent responses
- Slow instrument responses produce a controlled timeout

The same CAN test logic is designed to work with real hardware by replacing
the simulated CAN bus with a physical CAN interface.

---

## Test Design Notes

- Pytest fixtures manage DUT setup and teardown
- Signal limits are read directly from the DBC
- Negative scenarios use fault injection instead of mocked CAN traffic
- Bus helpers use monotonic deadlines
- The BMU emulator schedules transmissions on an absolute time grid to
  prevent cumulative timing drift
- Blocking CAN communication is isolated with `asyncio.to_thread()`
- `asyncio.TaskGroup` coordinates concurrent communication services
- `asyncio.Lock` protects the SCPI command-response sequence

---

## Project Structure

```text
can-lru-test-framework/
├── dbc/
├── docs/
├── reports/
├── scripts/
├── src/
│   └── can_lru/
│       ├── async_services.py
│       ├── emulator.py
│       ├── scpi_emulator.py
│       └── ...
├── tests/
│   ├── test_async_services.py
│   ├── test_scpi_client.py
│   ├── test_scpi_emulator.py
│   └── ...
├── pyproject.toml
└── README.md
```

---

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e ".[test]"

pytest -v
```

Generate an HTML report:

```bash
mkdir -p reports

pytest \
    -v \
    --html=reports/test_report.html \
    --self-contained-html
```

---

## Run the SCPI Emulator

Start the emulator:

```bash
python -m can_lru.scpi_emulator
```

Example request:

```bash
printf "MEAS:VOLT?\n" | nc 127.0.0.1 5025
```

Example response:

```text
12.000000
```

Supported commands:

```text
*IDN?
MEAS:VOLT?
MEAS:CURR?
MEAS:TEMP?
OUTP?
OUTP ON
OUTP OFF
VOLT <value>
CURR <value>
SYST:ERR?
*RST
```

---

## Log Analysis Demo

```bash
python scripts/record_log.py
python scripts/make_report.py
```

The analysis pipeline:

- records decoded CAN traffic to CSV;
- computes signal statistics with pandas;
- calculates heartbeat intervals;
- generates telemetry and timing plots;
- produces an HTML engineering report.

The analysis helped identify cumulative heartbeat timing drift caused by
naive sleep-based scheduling. The emulator was updated to use an absolute
time grid, preventing message transmission time from being added to every
heartbeat period.

![Sample report](docs/report_screenshot.png)

---

## Roadmap

- CAN request/response services (UDS-style)
- SocketCAN (`vcan`) support on Linux
- Physical CAN adapter examples
- Integration with real SCPI instruments
- CAN error-frame simulation
- Jitter-budget analysis for aerospace-style timing requirements