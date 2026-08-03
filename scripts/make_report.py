"""Analyse the recorded CAN log and build an HTML report with plots."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import cantools
import matplotlib.pyplot as plt
import pandas as pd

from can_lru.emulator import DBC_PATH


LOG_PATH = Path(__file__).parent.parent / "logs" / "bmu_log.csv"
REPORTS_DIR = Path(__file__).parent.parent / "reports"

REQUIRED_COLUMNS = {
    "timestamp",
    "arbitration_id",
    "pack_voltage",
    "pack_current",
    "soc",
}


if not LOG_PATH.exists():
    raise FileNotFoundError(f"CAN log not found: {LOG_PATH}")

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(LOG_PATH)

if df.empty:
    raise ValueError("CAN log is empty.")

missing_columns = REQUIRED_COLUMNS - set(df.columns)

if missing_columns:
    raise ValueError(
        f"Missing required columns: {sorted(missing_columns)}"
    )

df = df.sort_values("timestamp").reset_index(drop=True)

db = cantools.database.load_file(DBC_PATH)
bmu_status_id = db.get_message_by_name("BMU_Status").frame_id

# Heartbeat intervals must be calculated only between frames of the
# same message type. Mixed CAN traffic would corrupt the metric.
status_df = df[df["arbitration_id"] == bmu_status_id].copy()

if status_df.empty:
    raise ValueError("No BMU_Status frames found in the CAN log.")

if len(status_df) < 2:
    raise ValueError(
        "At least two BMU_Status frames are required "
        "to calculate heartbeat intervals."
    )

status_df["interval_ms"] = (
    status_df["timestamp"].diff() * 1000
)

signal_columns = [
    "pack_voltage",
    "pack_current",
    "soc",
]

stats = pd.DataFrame({
    "mean": status_df[signal_columns].mean(),
    "min": status_df[signal_columns].min(),
    "max": status_df[signal_columns].max(),
    "std": status_df[signal_columns].std(),
}).round(3)

interval_stats = (
    status_df["interval_ms"]
    .agg(["mean", "min", "max", "std"])
    .round(3)
)

stats.loc["heartbeat_interval_ms"] = interval_stats

elapsed = (
    status_df["timestamp"]
    - status_df["timestamp"].iloc[0]
)

fig, (ax1, ax2) = plt.subplots(
    2,
    1,
    figsize=(10, 6),
)

ax1.plot(elapsed, status_df["pack_voltage"])
ax1.set_title("BMU telemetry")
ax1.set_xlabel("Time, s")
ax1.set_ylabel("Pack voltage, V")
ax1.grid(True)

ax2.hist(
    status_df["interval_ms"].dropna(),
    bins=20,
)
ax2.set_xlabel("Heartbeat interval (BMU_Status), ms")
ax2.set_ylabel("Frames")
ax2.grid(True)

fig.tight_layout()

plot_path = REPORTS_DIR / "telemetry.png"
fig.savefig(plot_path, dpi=120)
plt.close(fig)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>BMU Log Report</title>
</head>
<body>
    <h1>BMU CAN Log Report</h1>

    <p>Total frames analysed: {len(df)}</p>
    <p>BMU_Status frames analysed: {len(status_df)}</p>

    <h2>Signal statistics</h2>
    {stats.to_html()}

    <h2>Plots</h2>
    <img src="telemetry.png"
         width="800"
         alt="BMU telemetry plots">
</body>
</html>
"""

report_path = REPORTS_DIR / "report.html"
report_path.write_text(html, encoding="utf-8")

print(f"Report -> {report_path}")