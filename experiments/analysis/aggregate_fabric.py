#!/usr/bin/env python3
"""Aggregate the Fabric baseline sweep.

Usage: aggregate_fabric.py <fabric-root>

Writes <root>/aggregate_fabric.md and <root>/aggregate_fabric.csv. Values are mean ± sample SD
across repetitions. Commit latency is Fabric's finality (Raft ordering has no forks); endorse
and order are its phases before the client waits for the block.
"""

import csv
import json
import re
import statistics
import sys
from pathlib import Path

ORDER = ["appointment", "offchain", "onchain-1024", "onchain-4096", "onchain-16384", "onchain-65536"]


def get(d, path):
    for k in path.split("."):
        if d is None:
            return None
        d = d.get(k)
    return d


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return statistics.fmean(xs), (statistics.stdev(xs) if len(xs) > 1 else 0.0)


def metrics(run):
    s = json.loads((run / "summary.json").read_text())
    c = s["counts"]
    return {
        "success_ratio": c["dispatchSucceeded"] / c["planned"] if c["planned"] else None,
        "rpc_rejected": c["rpcRejected"],
        "invalid": c["dispatchFailed"],
        "throughput_tps": get(s, "throughput.steady.tps"),
        "commit_p50_s": get(s, "latencyS.finality.p50"),
        "commit_p95_s": get(s, "latencyS.finality.p95"),
        "endorse_p50_s": get(s, "latencyS.endorse.p50"),
        "order_p50_s": get(s, "latencyS.order.p50"),
        "block_txs_mean": get(s, "blocksDuringLoad.extrinsics.mean"),
        "block_txs_max": get(s, "blocksDuringLoad.extrinsics.max"),
        "block_size_mean_bytes": get(s, "blocksDuringLoad.sizeBytes.mean"),
        "block_interval_mean_s": get(s, "blockIntervalS.mean"),
        "tx_bytes": get(s, "txBytes.mean"),
        "clock_drift_pct": get(s, "clock.driftPct"),
        "monitor_errors": s.get("monitorErrors"),
    }


def group(dirs):
    rows = []
    for key, d in dirs:
        runs = sorted(d.glob("rep*/summary.json"))
        if not runs:
            continue
        vals = [metrics(r.parent) for r in runs]
        row = {"case": key, "reps": len(vals)}
        for k in vals[0]:
            row[f"{k}_mean"], row[f"{k}_sd"] = mean_sd([v[k] for v in vals])
        rows.append(row)
    return rows


def fmt(r, k, d=2):
    m, sd = r[f"{k}_mean"], r[f"{k}_sd"]
    return "n/a" if m is None else f"{m:,.{d}f} ± {sd:,.{d}f}"


def table(title, head, rows, cols):
    out = [f"## {title}", "", f"| {head} | reps | " + " | ".join(c[1] for c in cols) + " |", "|" + "---|" * (len(cols) + 2)]
    for r in rows:
        out.append(f"| {r['case']} | {r['reps']} | " + " | ".join(fmt(r, k, d) for k, _, d in cols) + " |")
    return out + [""]


RATE_COLS = [
    ("throughput_tps", "throughput TPS", 1),
    ("success_ratio", "success", 3),
    ("commit_p50_s", "commit p50 (s)", 2),
    ("commit_p95_s", "commit p95 (s)", 2),
    ("endorse_p50_s", "endorse p50 (s)", 3),
    ("order_p50_s", "order p50 (s)", 3),
    ("block_txs_mean", "txs / block", 0),
    ("block_size_mean_bytes", "block size (B)", 0),
    ("block_interval_mean_s", "block interval (s)", 2),
    ("rpc_rejected", "rejected", 0),
    ("invalid", "invalid", 0),
    ("monitor_errors", "monitor errors", 0),
]


def caliper(root):
    rounds = {}
    for f in sorted((root / "caliper").glob("rep*/summary.txt")):
        seen = set()  # Caliper prints its summary table more than once; keep one row per round
        for line in f.read_text().splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 8 or not cells[0].startswith("offchain") or cells[0] in seen:
                continue
            seen.add(cells[0])
            rounds.setdefault(cells[0], []).append([float(re.sub(r"[^0-9.]", "", c) or "nan") for c in cells[1:8]])
    if not rounds:
        return []
    names = ["succ", "fail", "send rate (TPS)", "max latency (s)", "min latency (s)", "avg latency (s)", "throughput (TPS)"]
    out = [
        "## Caliper 0.6.0 cross-check (AddRecordOffchain, fixed rate, 60 s, 8 workers)",
        "",
        "| round | reps | " + " | ".join(names) + " |",
        "|" + "---|" * (len(names) + 2),
    ]
    for label, reps in rounds.items():
        cols = list(zip(*reps))
        cells = [f"{statistics.fmean(c):,.2f} ± {(statistics.stdev(c) if len(c) > 1 else 0):,.2f}" for c in cols]
        out.append(f"| {label} | {len(reps)} | " + " | ".join(cells) + " |")
    return out + [""]


def main(root):
    root = Path(root)
    out, csv_rows = [], []
    for profile in ("matched", "default"):
        base = root / "rates" / profile
        if not base.exists():
            continue
        dirs = sorted(base.glob("rate*"), key=lambda p: float(p.name[4:]))
        rows = group([(p.name[4:], p) for p in dirs])
        out += table(f"Fabric rate sweep, {profile} profile (off-chain records, 120 s)", "offered TPS", rows, RATE_COLS)
        csv_rows += [{"part": f"rates-{profile}", **r} for r in rows]

    fixed = group([(m, root / "fixed" / m) for m in ORDER if (root / "fixed" / m).exists()])
    if fixed:
        out += table(
            "Fabric fixed rate (5 tx/s, 120 s, matched profile)",
            "mode",
            fixed,
            [
                ("success_ratio", "success", 3),
                ("commit_p50_s", "commit p50 (s)", 2),
                ("commit_p95_s", "commit p95 (s)", 2),
                ("tx_bytes", "proposal (B)", 0),
                ("block_size_mean_bytes", "block size (B)", 0),
            ],
        )
        csv_rows += [{"part": "fixed", **r} for r in fixed]

    cap = group([(m, root / "capacity" / m) for m in ORDER if (root / "capacity" / m).exists()])
    if cap:
        out += table(
            "Fabric capacity (overloaded for 60 s, matched profile)",
            "operation",
            cap,
            [
                ("throughput_tps", "sustained TPS", 1),
                ("block_txs_max", "max txs / block", 0),
                ("commit_p50_s", "commit p50 (s)", 2),
                ("rpc_rejected", "rejected", 0),
                ("invalid", "invalid", 0),
                ("monitor_errors", "monitor errors", 0),
            ],
        )
        csv_rows += [{"part": "capacity", **r} for r in cap]

    out += caliper(root)
    (root / "aggregate_fabric.md").write_text("\n".join(out) + "\n")
    if csv_rows:
        cols = sorted({k for r in csv_rows for k in r}, key=lambda k: (k not in ("part", "case", "reps"), k))
        with open(root / "aggregate_fabric.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(csv_rows)
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
