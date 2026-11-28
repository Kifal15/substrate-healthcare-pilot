#!/usr/bin/env python3
"""Aggregate E5 (on-chain vs off-chain records).

Usage: aggregate_e5.py <e5-root>

Reads <root>/{fixed,capacity}/<mode>/rep<k>/{summary.json,blocks.csv,storage.csv},
<root>/erasure/erasure.json and <root>/crypto.json, and writes <root>/aggregate_e5.md and
<root>/aggregate_e5.csv. Values are mean ± sample SD across repetitions.

Storage per record:
  extrinsic bytes  encoded size of one record extrinsic, i.e. what each record adds to the
                   block body that every node keeps (exact)
  db growth        node 0 database size after shutdown minus size when load started, divided by
                   successful records (measured on disk; includes RocksDB overhead and the empty
                   blocks produced while draining)
Capacity: mean of the three fullest blocks' record counts, divided by the 6 s slot.
"""

import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

ORDER = ["transfer", "appointment", "offchain", "onchain-1024", "onchain-4096", "onchain-16384", "onchain-65536"]


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return statistics.fmean(xs), (statistics.stdev(xs) if len(xs) > 1 else 0.0)


def run_metrics(run):
    s = json.loads((run / "summary.json").read_text())
    blocks = read_csv(run / "blocks.csv")
    loaded = [b for b in blocks if int(b["ours"]) > 0]
    top = sorted((int(b["oursOk"]) for b in loaded), reverse=True)[:3]
    ok = s["counts"]["dispatchSucceeded"]

    growth = None
    storage = run / "storage.csv"
    if storage.exists():
        rows = read_csv(storage)
        start_ms = datetime.fromisoformat(s["startedAt"].replace("Z", "+00:00")).timestamp() * 1000
        before = [r for r in rows if r["phase"] == "run" and int(r["epochMs"]) <= start_ms]
        final = [r for r in rows if r["phase"] == "final"]
        if before and final and ok:
            growth = (int(final[-1]["dbBytes"]) - int(before[-1]["dbBytes"])) / ok

    lat = s["latencyS"]
    return {
        "success_ratio": ok / s["counts"]["planned"],
        "throughput_tps": (s.get("throughput") or {}).get("steady", {}).get("tps"),
        "inclusion_p50_s": (lat["inclusion"] or {}).get("p50"),
        "finality_p50_s": (lat["finality"] or {}).get("p50"),
        "finality_p95_s": (lat["finality"] or {}).get("p95"),
        "extrinsic_bytes": s["txBytes"]["mean"],
        "block_size_mean_bytes": (s["blocksDuringLoad"]["sizeBytes"] or {}).get("mean"),
        "db_growth_per_record_bytes": growth,
        "records_per_block_max": statistics.fmean(top) if top else None,
        "capacity_tps": statistics.fmean(top) / 6 if top else None,
        "clock_drift_pct": s.get("clock", {}).get("driftPct"),
    }


def aggregate(part_dir):
    rows = []
    for mode in ORDER:
        runs = sorted((part_dir / mode).glob("rep*/summary.json"))
        if not runs:
            continue
        vals = [run_metrics(r.parent) for r in runs]
        row = {"mode": mode, "reps": len(vals)}
        for k in vals[0]:
            row[f"{k}_mean"], row[f"{k}_sd"] = mean_sd([v[k] for v in vals])
        rows.append(row)
    return rows


def fmt(row, k, d=2):
    m, sd = row[f"{k}_mean"], row[f"{k}_sd"]
    return "n/a" if m is None else f"{m:,.{d}f} ± {sd:,.{d}f}"


def main(root):
    root = Path(root)
    out, csv_rows = [], []

    fixed = aggregate(root / "fixed")
    if fixed:
        out += [
            "## E5a: fixed rate (5 tx/s, 120 s)",
            "",
            "| mode | reps | success | throughput TPS | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | extrinsic (B) | block size (B) | DB growth / record (B) |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in fixed:
            out.append(
                f"| {r['mode']} | {r['reps']} | {fmt(r, 'success_ratio', 3)} | {fmt(r, 'throughput_tps')} | "
                f"{fmt(r, 'inclusion_p50_s')} | {fmt(r, 'finality_p50_s')} | {fmt(r, 'finality_p95_s')} | "
                f"{fmt(r, 'extrinsic_bytes', 0)} | {fmt(r, 'block_size_mean_bytes', 0)} | {fmt(r, 'db_growth_per_record_bytes', 0)} |"
            )
        out.append("")
        csv_rows += [{"part": "fixed", **r} for r in fixed]

    cap = aggregate(root / "capacity")
    if cap:
        out += [
            "## E5b / E1b: capacity per operation (overloaded for 60 s)",
            "",
            "| operation | reps | extrinsics / block (max) | capacity TPS | extrinsic (B) |",
            "|---|---|---|---|---|",
        ]
        for r in cap:
            out.append(
                f"| {r['mode']} | {r['reps']} | {fmt(r, 'records_per_block_max', 0)} | "
                f"{fmt(r, 'capacity_tps', 1)} | {fmt(r, 'extrinsic_bytes', 0)} |"
            )
        out.append("")
        csv_rows += [{"part": "capacity", **r} for r in cap]

    er = root / "erasure" / "erasure.json"
    if er.exists():
        e = json.loads(er.read_text())
        a = e["afterErasure"]
        yn = lambda b: "yes" if b else "no"
        out += [
            "## E5c: erasure",
            "",
            f"Record: {e['recordSizeBytes']['ciphertext']} B ciphertext, {e['recordSizeBytes']['wrappedKey']} B wrapped key.",
            f"Before erasure: doctor could read on-chain record: {yn(e['beforeErasure']['onchainReadable'])}, "
            f"off-chain record: {yn(e['beforeErasure']['offchainReadable'])}; "
            f"another X25519 key rejected: {yn(e['beforeErasure']['strangerKeyRejected'])}.",
            "",
            "| after erase_record | on-chain mode | off-chain mode |",
            "|---|---|---|",
            f"| record metadata in current state | {yn(a['stateStillPresent']['onchain']['record'])} | {yn(a['stateStillPresent']['offchain']['record'])} |",
            f"| ciphertext / locator in current state | {yn(a['stateStillPresent']['onchain']['ciphertext'])} | {yn(a['stateStillPresent']['offchain']['locator'])} |",
            f"| access grant in current state | {yn(a['stateStillPresent']['onchain']['grant'])} | {yn(a['stateStillPresent']['offchain']['grant'])} |",
            f"| ciphertext in finalized block body | {yn(a['blockHistory']['onchain']['ciphertextInBlockBody'])} | {yn(a['blockHistory']['offchain']['ciphertextInBlockBody'])} |",
            f"| wrapped key in finalized block body | {yn(a['blockHistory']['onchain']['wrappedKeyInBlockBody'])} | {yn(a['blockHistory']['offchain']['wrappedKeyInBlockBody'])} |",
            f"| plaintext recoverable by key holder from history | {yn(a['recoverableFromHistory']['onchain']['recovered'])} | {yn(a['recoverableFromHistory']['offchain']['recovered'])} |",
            "",
            f"Recovery failure reasons: on-chain: {a['recoverableFromHistory']['onchain'].get('reason', 'none')}; "
            f"off-chain: {a['recoverableFromHistory']['offchain'].get('reason', 'none')}.",
            "",
            f"Historical state at the storing block still readable (until pruned): {yn(a['historicalState']['ciphertextAtStoreBlock'])}.",
            "",
        ]

    cr = root / "crypto.json"
    if cr.exists():
        c = json.loads(cr.read_text())
        out += [
            f"## Client-side envelope encryption cost (Node {c['node']}, median of {c['iterations']}, single thread)",
            "",
            "| ciphertext (B) | encrypt + hash (µs) | wrap key (µs) | unwrap key (µs) | verify + decrypt (µs) |",
            "|---|---|---|---|---|",
        ]
        for r in c["results"]:
            out.append(
                f"| {r['ciphertextBytes']:,} | {r['encryptAndHash']['medianUs']:.1f} | {r['wrapKey']['medianUs']:.1f} | "
                f"{r['unwrapKey']['medianUs']:.1f} | {r['verifyAndDecrypt']['medianUs']:.1f} |"
            )
        out.append("")

    (root / "aggregate_e5.md").write_text("\n".join(out) + "\n")
    if csv_rows:
        cols = sorted({k for r in csv_rows for k in r}, key=lambda k: (k not in ("part", "mode", "reps"), k))
        with open(root / "aggregate_e5.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(csv_rows)
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
