#!/usr/bin/env python3
"""Aggregate E1 repetitions into one row per (authorities, offered rate).

Usage: aggregate.py <sweep-root>

Reads <root>/n<N>/rate<R>/rep<k>/{summary.json,blocks.csv,txs.csv} and writes
<root>/aggregate.csv and <root>/aggregate.md. Each metric is reported as the mean and sample
standard deviation across repetitions of the per-run value (for latency, the per-run median or p95).

Headline throughput is the steady-state rate: successful transactions in the interior loaded
blocks (excluding the first and last, which only partly overlap the submission window) divided
by the on-chain time those blocks cover. With a disciplined clock, block intervals are regular
(SD < 1 ms) and this is exact. The least-squares slope of cumulative successful transactions
against block timestamp is reported alongside as a cross-check (throughput_slope_tps).
Backlog is submitted-but-not-yet-included transactions, evaluated at each loaded block.
"""

import csv
import json
import statistics
import sys
from pathlib import Path


def get(d, path):
    for key in path.split("."):
        if d is None:
            return None
        d = d.get(key)
    return d


METRICS = [
    ("achieved_submit_tps", "achievedSubmitRateTps"),
    ("throughput_tps", "throughput.steady.tps"),
    ("throughput_slope_tps", None),  # computed: regression slope
    ("success_ratio", None),  # computed
    ("inclusion_p50_s", "latencyS.inclusion.p50"),
    ("inclusion_p95_s", "latencyS.inclusion.p95"),
    ("finality_p50_s", "latencyS.finality.p50"),
    ("finality_p95_s", "latencyS.finality.p95"),
    ("block_interval_mean_s", "blockIntervalS.mean"),
    ("block_size_mean_bytes", "blocksDuringLoad.sizeBytes.mean"),
    ("block_extrinsics_mean", "blocksDuringLoad.extrinsics.mean"),
    ("block_fullness_mean", "blocksDuringLoad.normalFullness.mean"),
    ("clock_drift_pct", "clock.driftPct"),
]


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def slope(xs, ys):
    if len(xs) < 2:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else None


def block_metrics(run_dir):
    """Regression throughput and backlog from the per-block and per-tx CSVs."""
    blocks = read_csv(run_dir / "blocks.csv")
    loaded = [i for i, b in enumerate(blocks) if int(b["ours"]) > 0]
    if not loaded:
        return {"throughput_slope_tps": None, "backlog_max": None, "backlog_end": None}
    span = blocks[loaded[0] : loaded[-1] + 1]
    ts = [int(b["timestampMs"]) / 1000 for b in span]
    cum, total = [], 0
    for b in span:
        total += int(b["oursOk"])
        cum.append(total)

    submits = sorted(float(t["tSubmit"]) for t in read_csv(run_dir / "txs.csv") if t["tSubmit"])
    backlog, j, included = [], 0, 0
    for b in span:
        t = int(b["timestampMs"])
        while j < len(submits) and submits[j] <= t:
            j += 1
        included += int(b["ours"])
        backlog.append(j - included)
    last_submit = submits[-1] if submits else None
    end = [bl for b, bl in zip(span, backlog) if int(b["timestampMs"]) <= last_submit]
    return {
        "throughput_slope_tps": slope(ts, cum),
        "backlog_max": max(backlog),
        "backlog_end": end[-1] if end else None,
    }


def run_values(summary, run_dir):
    out = {}
    for name, path in METRICS:
        if path is not None:
            out[name] = get(summary, path)
    c = summary["counts"]
    out["success_ratio"] = c["dispatchSucceeded"] / c["planned"] if c["planned"] else None
    out["rpc_rejected"] = c["rpcRejected"]
    out["not_finalized"] = c["acceptedNotFinalized"]
    out.update(block_metrics(run_dir))
    return out


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return statistics.fmean(xs), (statistics.stdev(xs) if len(xs) > 1 else 0.0)


def main(root):
    root = Path(root)
    groups = {}
    for f in sorted(root.glob("n*/rate*/rep*/summary.json")):
        n = int(f.parts[-4][1:])
        rate = float(f.parts[-3][4:])
        groups.setdefault((n, rate), []).append(run_values(json.loads(f.read_text()), f.parent))

    if not groups:
        print(f"no summary.json files under {root}")
        return

    names = [m[0] for m in METRICS] + ["rpc_rejected", "not_finalized", "backlog_max", "backlog_end"]
    rows = []
    for (n, rate), runs in sorted(groups.items()):
        row = {"authorities": n, "offered_tps": rate, "reps": len(runs)}
        for name in names:
            m, sd = mean_sd([r[name] for r in runs])
            row[f"{name}_mean"] = m
            row[f"{name}_sd"] = sd
        rows.append(row)

    cols = ["authorities", "offered_tps", "reps"] + [f"{n}_{s}" for n in names for s in ("mean", "sd")]
    with open(root / "aggregate.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    def fmt(row, name, digits=2):
        m, sd = row[f"{name}_mean"], row[f"{name}_sd"]
        return "n/a" if m is None else f"{m:.{digits}f} ± {sd:.{digits}f}"

    lines = [
        "| N | offered TPS | reps | throughput TPS | success | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | block size (B) | fullness | max backlog |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['authorities']} | {r['offered_tps']:g} | {r['reps']} | {fmt(r, 'throughput_tps', 1)} | "
            f"{fmt(r, 'success_ratio', 3)} | {fmt(r, 'inclusion_p50_s')} | {fmt(r, 'finality_p50_s')} | "
            f"{fmt(r, 'finality_p95_s')} | {fmt(r, 'block_size_mean_bytes', 0)} | {fmt(r, 'block_fullness_mean', 4)} | "
            f"{fmt(r, 'backlog_max', 0)} |"
        )
    (root / "aggregate.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
