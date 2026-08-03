"""Analyse the recorded CAN log and build an HTML report with a plot."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # headless backend: works in CI without a display
import matplotlib.pyplot as plt
import pandas as pd

LOG_PATH = Path(__file__).parent.parent / "logs" / "bmu_log.csv"
REPORTS = Path(__file__).parent.parent / "reports"

df = pd.read_csv(LOG_PATH)
df["interval_ms"] = df["timestamp"].diff() * 1000

stats = pd.DataFrame({
    "mean": df[["pack_voltage", "pack_current", "soc", "interval_ms"]].mean(),
    "min": df[["pack_voltage", "pack_current", "soc", "interval_ms"]].min(),
    "max": df[["pack_voltage", "pack_current", "soc", "interval_ms"]].max(),
    "std": df[["pack_voltage", "pack_current", "soc", "interval_ms"]].std(),
}).round(3)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6))
elapsed = df["timestamp"] - df["timestamp"].iloc[0]
ax1.plot(elapsed, df["pack_voltage"])
ax1.set_ylabel("Pack voltage, V")
ax1.set_xlabel("Time, s")
ax1.set_title("BMU telemetry")
ax2.hist(df["interval_ms"].dropna(), bins=20)
ax2.set_xlabel("Heartbeat interval, ms")
ax2.set_ylabel("Frames")
fig.tight_layout()
fig.savefig(REPORTS / "telemetry.png", dpi=120)

html = f"""<html><head><title>BMU Log Report</title></head><body>
<h1>BMU CAN Log Report</h1>
<p>Frames analysed: {len(df)}</p>
<h2>Signal statistics</h2>
{stats.to_html()}
<h2>Plots</h2>
<img src="telemetry.png" width="800">
</body></html>"""
(REPORTS / "report.html").write_text(html)

print(f"Report -> {REPORTS / 'report.html'}")