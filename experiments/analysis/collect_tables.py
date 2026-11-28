#!/usr/bin/env python3
"""Collect every experiment's aggregate table into one file for writing the manuscript.

Usage: collect_tables.py <results-dir>

Writes <results>/analysis/tables.md: environment, run inventory, E1-E6, the Fabric baseline
and the E2 model fit, each section taken verbatim from that experiment's own aggregate file.
"""

import json
import sys
from pathlib import Path

SECTIONS = [
    ("E1 (+ finer curve): throughput and latency, Substrate", "e1-record-offchain/aggregate.md"),
    ("E3: machine benchmark", "e3-benchmarks/*/machine.txt"),
    ("E4: authority faults, availability, sudo", "e4-faults/aggregate_e4.md"),
    ("E5 (+ E1b): on-chain vs off-chain, capacity per operation, erasure, crypto", "e5-storage/aggregate_e5.md"),
    ("E6: emulated network delay", "e6-network-delay/aggregate_e6.md"),
    ("Fabric 2.5.16 baseline", "fabric-baseline/aggregate_fabric.md"),
    ("E2: block model", "analysis/model_fit.md"),
]


def runs(root, pattern):
    return len(list(root.glob(pattern)))


def main(results):
    root = Path(results)
    env = next(root.glob("e3-benchmarks/*/environment.txt")).read_text().strip()
    inventory = [
        ("E1 Substrate rate sweep", runs(root, "e1-record-offchain/n*/rate*/rep*/summary.json")),
        ("E4 faults + overload", runs(root, "e4-faults/*/*/rep*/summary.json")),
        ("E5 + E1b fixed + capacity", runs(root, "e5-storage/*/*/rep*/summary.json")),
        ("E6 network delay", runs(root, "e6-network-delay/d*/n*/rep*/summary.json")),
        ("Fabric baseline", runs(root, "fabric-baseline/*/*/*/rep*/summary.json") + runs(root, "fabric-baseline/*/*/rep*/summary.json")),
        ("Fabric Caliper cross-check", runs(root, "fabric-baseline/caliper/rep*/summary.txt")),
    ]
    drift = []
    for f in root.glob("**/summary.json"):
        d = (json.loads(f.read_text()).get("clock") or {}).get("driftPct")
        if d is not None:
            drift.append(abs(d))

    out = [
        "# Consolidated results",
        "",
        "All values are mean ± sample SD across repetitions; each run used a fresh chain or network.",
        "",
        "## Environment",
        "",
        "```",
        env,
        "WSL2 Ubuntu 24.04 (20 vCPU, 23 GB), chrony (maxslewrate 500 ppm, makestep 0.5 -1)",
        "```",
        "",
        "## Run inventory",
        "",
        "| experiment | runs |",
        "|---|---|",
        *[f"| {name} | {n} |" for name, n in inventory],
        f"| **total** | **{sum(n for _, n in inventory)}** |",
        "",
        f"Worst per-run clock drift across {len(drift)} runs: {max(drift):.4f} %.",
        "",
    ]
    for title, pattern in SECTIONS:
        files = sorted(root.glob(pattern))
        if not files:
            continue
        out += [f"# {title}", ""]
        text = files[-1].read_text().strip()
        out += (["```", text, "```"] if files[-1].suffix == ".txt" else [text.replace("\n## ", "\n### ").replace("## ", "### ", 1)])
        out.append("")
    (root / "analysis" / "tables.md").write_text("\n".join(out) + "\n")
    print(f"wrote {root / 'analysis' / 'tables.md'} ({sum(n for _, n in inventory)} runs)")


if __name__ == "__main__":
    main(sys.argv[1])
