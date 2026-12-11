"""Generates latency distribution and throughput charts from measured load-test JSON/CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS_ROOT = Path(__file__).resolve().parent / "results"
CHARTS_DIR = RESULTS_ROOT / "charts"


def _load_json(label: str) -> dict:
    return json.loads((RESULTS_ROOT / label / "results.json").read_text(encoding="utf-8"))


def _load_scenario_b_latencies(label: str) -> list[float]:
    path = RESULTS_ROOT / label / "requests.csv"
    with path.open("r", encoding="utf-8") as f:
        return [
            float(row["latency_ms"])
            for row in csv.DictReader(f)
            if row["scenario"] == "B_normal_load_500tx" and row["outcome"] == "success"
        ]


def main() -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    baseline = _load_json("baseline")["scenarios"]
    optimized = _load_json("optimized")["scenarios"]

    # Compare throughput across load scenarios A..E
    load_names = [
        "A_baseline_50tx",
        "B_normal_load_500tx",
        "C_high_concurrency_100sim",
        "D_duplicate_idempotency_50req",
        "E_inventory_contention",
    ]
    short_labels = ["A: Baseline\n(50 tx)", "B: Normal\n(500 tx)", "C: Burst\n(100 sim)", "D: Duplicates\n(50 req)", "E: Contention\n(50 req)"]

    base_map = {s["scenario"]: s for s in baseline}
    opt_map = {s["scenario"]: s for s in optimized}

    base_rps = [base_map[n]["requests_per_second"] for n in load_names]
    opt_rps = [opt_map[n]["requests_per_second"] for n in load_names]

    x = list(range(len(load_names)))
    width = 0.36

    fig, ax = plt.subplots(figsize=(10, 5.2))
    bars1 = ax.bar([i - width / 2 for i in x], base_rps, width, label="Baseline", color="#94a3b8")
    bars2 = ax.bar([i + width / 2 for i in x], opt_rps, width, label="Optimized", color="#2563eb")
    ax.set_ylabel("Throughput (Requests / Second)")
    ax.set_title("API Gateway End-to-End Throughput: Baseline vs. Optimized")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=9)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.bar_label(bars1, fmt="%.1f", padding=3, fontsize=8)
    ax.bar_label(bars2, fmt="%.1f", padding=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "throughput_comparison.png", dpi=150)
    plt.close(fig)

    # Latency percentiles comparison (avg, p95, p99) across A..E
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    base_p95 = [base_map[n]["p95_ms"] for n in load_names]
    opt_p95 = [opt_map[n]["p95_ms"] for n in load_names]
    base_avg = [base_map[n]["avg_ms"] for n in load_names]
    opt_avg = [opt_map[n]["avg_ms"] for n in load_names]

    w = 0.2
    ax.bar([i - 1.5 * w for i in x], base_avg, w, label="Baseline Avg (ms)", color="#cbd5e1")
    ax.bar([i - 0.5 * w for i in x], opt_avg, w, label="Optimized Avg (ms)", color="#60a5fa")
    ax.bar([i + 0.5 * w for i in x], base_p95, w, label="Baseline p95 (ms)", color="#64748b")
    ax.bar([i + 1.5 * w for i in x], opt_p95, w, label="Optimized p95 (ms)", color="#1d4ed8")
    ax.set_ylabel("Latency (ms)")
    ax.set_title("End-to-End Latency Comparison (Avg & p95): Baseline vs. Optimized")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=9)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "latency_percentiles.png", dpi=150)
    plt.close(fig)

    # Scenario B (500 tx) latency distribution histogram
    base_lat = _load_scenario_b_latencies("baseline")
    opt_lat = _load_scenario_b_latencies("optimized")

    fig, ax = plt.subplots(figsize=(9.5, 5.0))
    ax.hist(base_lat, bins=30, alpha=0.55, label=f"Baseline (n={len(base_lat)})", color="#64748b")
    ax.hist(opt_lat, bins=30, alpha=0.65, label=f"Optimized (n={len(opt_lat)})", color="#2563eb")
    ax.set_xlabel("Response Time (ms)")
    ax.set_ylabel("Transaction Count")
    ax.set_title("Scenario B (500 Checkout Transactions) Latency Distribution")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "latency_distribution.png", dpi=150)
    plt.close(fig)

    print("Charts written to", CHARTS_DIR)


if __name__ == "__main__":
    main()
