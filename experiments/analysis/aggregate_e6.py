#!/usr/bin/env python3
"""Aggregate E6 (network delay x authority count).

Usage: aggregate_e6.py <e6-root>

Reads <root>/d<delay>/n<N>/rep<k>/{summary.json,p2p-connect-s.txt} and writes
<root>/aggregate_e6.md and <root>/aggregate_e6.csv: mean ± SD across repetitions of each
run's steady throughput, latency percentiles and block interval, plus the measured libp2p TCP
connect time (about 2x the configured one-way delay) as a check that netem was applied.
"""

import csv
import json
import statistics
import sys
from pathlib import Path


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return statistics.fmean(xs), (statistics.stdev(xs) if len(xs) > 1 else 0.0)


def run_metrics(run):
    s = json.loads((run / "summary.json").read_text())
    lat = s["latencyS"]
    connect = []
    f = run / "p2p-connect-s.txt"
    if f.exists():
        connect = [float(x) * 1000 for x in f.read_text().split() if x.strip()]
    return {
        "p2p_connect_ms": statistics.median(connect) if connect else None,
        "success_ratio": s["counts"]["dispatchSucceeded"] / s["counts"]["planned"],
        "throughput_tps": (s.get("throughput") or {}).get("steady", {}).get("tps"),
        "inclusion_p50_s": (lat["inclusion"] or {}).get("p50"),
        "inclusion_p95_s": (lat["inclusion"] or {}).get("p95"),
        "finality_p50_s": (lat["finality"] or {}).get("p50"),
        "finality_p95_s": (lat["finality"] or {}).get("p95"),
        "block_interval_mean_s": (s.get("blockIntervalS") or {}).get("mean"),
        "block_interval_sd_s": (s.get("blockIntervalS") or {}).get("sd"),
        "clock_drift_pct": (s.get("clock") or {}).get("driftPct"),
    }


COLS = [
    ("p2p_connect_ms", "p2p TCP connect (ms)", 1),
    ("success_ratio", "success", 3),
    ("throughput_tps", "throughput TPS", 1),
    ("inclusion_p50_s", "inclusion p50 (s)", 2),
    ("finality_p50_s", "finality p50 (s)", 2),
    ("finality_p95_s", "finality p95 (s)", 2),
    ("block_interval_mean_s", "block interval (s)", 3),
    ("block_interval_sd_s", "block interval SD (s)", 3),
]


def main(root):
    root = Path(root)
    rows = []
    for d in sorted(root.glob("d*"), key=lambda p: int(p.name[1:])):
        for n in sorted(d.glob("n*"), key=lambda p: int(p.name[1:])):
            runs = sorted(n.glob("rep*/summary.json"))
            if not runs:
                continue
            vals = [run_metrics(r.parent) for r in runs]
            row = {"delay_ms": int(d.name[1:]), "authorities": int(n.name[1:]), "reps": len(vals)}
            for k in vals[0]:
                row[f"{k}_mean"], row[f"{k}_sd"] = mean_sd([v[k] for v in vals])
            rows.append(row)
    if not rows:
        print(f"no runs under {root}")
        return

    lines = [
        "## E6: one-way p2p delay x authorities (50 tx/s, 120 s, off-chain records)",
        "",
        "| delay (ms) | N | reps | " + " | ".join(c[1] for c in COLS) + " |",
        "|" + "---|" * (len(COLS) + 3),
    ]
    for r in rows:
        cells = []
        for k, _, d in COLS:
            m, sd = r[f"{k}_mean"], r[f"{k}_sd"]
            cells.append("n/a" if m is None else f"{m:,.{d}f} ± {sd:,.{d}f}")
        lines.append(f"| {r['delay_ms']} | {r['authorities']} | {r['reps']} | " + " | ".join(cells) + " |")
    (root / "aggregate_e6.md").write_text("\n".join(lines) + "\n")
    cols = list(rows[0].keys())
    with open(root / "aggregate_e6.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
