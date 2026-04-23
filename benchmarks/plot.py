"""
Reads statistics.json from each report-<scenario>-<config>/ directory and
produces 4 bar charts (throughput + latency × Scenario A + Scenario B).

Usage (from repo root, after run-all.sh):
    python benchmarks/plot.py
"""

import json
from pathlib import Path

import matplotlib.pyplot as plt

BENCH_DIR = Path(__file__).resolve().parent
CONFIGS = ["B", "BS", "BSK", "BSKO"]
LABELS = {"B": "B", "BS": "B+S", "BSK": "B+S+K", "BSKO": "B+S+K+O"}
SCENARIOS = {"a": "Scenario A — Search + Get", "b": "Scenario B — Apply Submit"}


def load_stats(scenario: str, config: str):
    path = BENCH_DIR / f"report-{scenario}-{config}" / "statistics.json"
    with path.open() as f:
        data = json.load(f)
    total = data["Total"]
    return {
        "throughput": total["throughput"],            # req/s
        "mean_latency": total["meanResTime"],         # ms
        "p95_latency": total["pct2ResTime"],          # ms (95th percentile)
        "error_pct": total["errorPct"],
    }


def bar_chart(values, labels, title, ylabel, outpath, color):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(labels, values, color=color, edgecolor="black")
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, v in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            v,
            f"{v:.1f}",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    ax.set_ylim(0, max(values) * 1.15 if max(values) > 0 else 1)
    plt.tight_layout()
    fig.savefig(outpath, dpi=140)
    plt.close(fig)
    print(f"wrote {outpath}")


def main():
    out_dir = BENCH_DIR.parent / "docs" / "benchmark-charts"
    out_dir.mkdir(parents=True, exist_ok=True)

    for scen_key, scen_title in SCENARIOS.items():
        stats = {cfg: load_stats(scen_key, cfg) for cfg in CONFIGS}
        labels = [LABELS[c] for c in CONFIGS]

        bar_chart(
            [stats[c]["throughput"] for c in CONFIGS],
            labels,
            f"{scen_title} — Throughput (100 threads, 60s)",
            "Requests / second",
            out_dir / f"scenario-{scen_key}-throughput.png",
            color="#1f77b4",
        )
        bar_chart(
            [stats[c]["mean_latency"] for c in CONFIGS],
            labels,
            f"{scen_title} — Average latency (100 threads, 60s)",
            "ms",
            out_dir / f"scenario-{scen_key}-latency.png",
            color="#d62728",
        )

        print(f"\n{scen_title}")
        print(f"{'Config':<10}{'Throughput':>14}{'Avg (ms)':>12}{'p95 (ms)':>12}{'Err %':>10}")
        for c in CONFIGS:
            s = stats[c]
            print(
                f"{LABELS[c]:<10}{s['throughput']:>14.2f}{s['mean_latency']:>12.1f}"
                f"{s['p95_latency']:>12.1f}{s['error_pct']:>10.2f}"
            )


if __name__ == "__main__":
    main()
