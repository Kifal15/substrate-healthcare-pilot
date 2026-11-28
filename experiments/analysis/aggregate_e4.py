#!/usr/bin/env python3
"""Aggregate E4 (authority faults, excess load, sudo retest).

Usage: aggregate_e4.py <e4-root>

Faults, per run, from node 0's probe timeline and the event log:
  block rate      blocks produced per 6 s slot (1.0 = every slot filled), before and during
                  the fault
  finalized adv.  blocks finalized during the fault window (0 = finality stalled)
  max lag         largest best - finalized gap during the fault
  recovery        seconds from restarting the stopped authorities until the gap is <= 2 blocks
Overload, per run: RPC round-trip time of the loaded node vs the others (baseline and under
load), longest gap between new best blocks on node 0, max finality lag, and load-generator
outcomes. Values are mean ± SD across repetitions.
"""

import csv
import json
import statistics
import sys
from pathlib import Path

SLOT_S = 6.0


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def events(run):
    return {r["event"]: int(r["epochMs"]) for r in read_csv(run / "events.csv")}


def probe(run, node=None):
    rows = []
    for r in read_csv(run / "probe.csv"):
        if node is not None and int(r["node"]) != node:
            continue
        rows.append(r)
    return rows


def window(rows, start, end):
    return [r for r in rows if start <= int(r["epochMs"]) < end and r["rpcMs"] != "down" and r["finalized"]]


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return statistics.fmean(xs), (statistics.stdev(xs) if len(xs) > 1 else 0.0)


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    return s[min(len(s) - 1, int(p * (len(s) - 1)))]


def fault_metrics(run):
    ev = events(run)
    stop = next(v for k, v in ev.items() if k.startswith("fault_stop"))
    restart = next(v for k, v in ev.items() if k.startswith("fault_restart"))
    n0 = probe(run, 0)
    pre = window(n0, ev["load_start"], stop)
    during = window(n0, stop, restart)
    after = [r for r in n0 if int(r["epochMs"]) >= restart and r["rpcMs"] != "down" and r["finalized"]]

    def rate(ws):
        if len(ws) < 2:
            return None
        span = (int(ws[-1]["epochMs"]) - int(ws[0]["epochMs"])) / 1000
        return (int(ws[-1]["best"]) - int(ws[0]["best"])) / (span / SLOT_S)

    recovery = next(
        ((int(r["epochMs"]) - restart) / 1000 for r in after if int(r["best"]) - int(r["finalized"]) <= 2),
        None,
    )
    s = json.loads((run / "summary.json").read_text())
    return {
        "block_rate_pre": rate(pre),
        "block_rate_fault": rate(during),
        "finalized_during_fault": int(during[-1]["finalized"]) - int(during[0]["finalized"]) if len(during) > 1 else None,
        "max_lag_fault": max((int(r["best"]) - int(r["finalized"]) for r in during), default=None),
        "recovery_s": recovery,
        "success_ratio": s["counts"]["dispatchSucceeded"] / s["counts"]["planned"],
        "finality_p95_s": (s["latencyS"]["finality"] or {}).get("p95"),
        "finality_max_s": (s["latencyS"]["finality"] or {}).get("max"),
    }


def overload_metrics(run, n=3):
    ev = events(run)
    rows = probe(run)
    out = {}
    for label, nodes in (("loaded", [0]), ("others", list(range(1, n)))):
        base = [float(r["rpcMs"]) for r in rows if int(r["node"]) in nodes and r["rpcMs"] != "down"
                and int(r["epochMs"]) < ev["baseline_end"]]
        load = [r for r in rows if int(r["node"]) in nodes and ev["load_start"] <= int(r["epochMs"]) < ev["load_end"]]
        ms = [float(r["rpcMs"]) for r in load if r["rpcMs"] != "down"]
        out[f"rpc_{label}_baseline_p50_ms"] = pct(base, 0.5)
        out[f"rpc_{label}_load_p50_ms"] = pct(ms, 0.5)
        out[f"rpc_{label}_load_p95_ms"] = pct(ms, 0.95)
        out[f"rpc_{label}_timeouts"] = sum(1 for r in load if r["rpcMs"] == "down")
    n0 = window(probe(run, 0), ev["load_start"], ev["drain_done"])
    gaps, last_best, last_t = [], None, None
    for r in n0:
        b, t = int(r["best"]), int(r["epochMs"])
        if last_best is None or b > last_best:
            if last_t is not None:
                gaps.append((t - last_t) / 1000)
            last_best, last_t = b, t
    out["max_best_block_gap_s"] = max(gaps) if gaps else None
    out["max_finality_lag"] = max((int(r["best"]) - int(r["finalized"]) for r in n0), default=None)
    s = json.loads((run / "summary.json").read_text())
    c = s["counts"]
    out["rpc_rejected"] = c["rpcRejected"]
    out["success_ratio"] = c["dispatchSucceeded"] / c["planned"]
    out["throughput_tps"] = (s.get("throughput") or {}).get("steady", {}).get("tps")
    return out


def table(groups, metrics_fn, cols, title, key_label):
    lines = [f"## {title}", "", "| " + " | ".join([key_label, "reps"] + [c[1] for c in cols]) + " |",
             "|" + "---|" * (len(cols) + 2)]
    rows = []
    for key, runs in groups:
        vals = [metrics_fn(r) for r in runs]
        row = {"case": key, "reps": len(vals)}
        cells = []
        for k, _, d in cols:
            m, sd = mean_sd([v[k] for v in vals])
            row[f"{k}_mean"], row[f"{k}_sd"] = m, sd
            cells.append("n/a" if m is None else f"{m:,.{d}f} ± {sd:,.{d}f}")
        lines.append(f"| {key} | {len(vals)} | " + " | ".join(cells) + " |")
        rows.append(row)
    return lines + [""], rows


def main(root):
    root = Path(root)
    out, csv_rows = [], []

    sudo = root / "sudo" / "sudo_delete.json"
    if sudo.exists():
        s = json.loads(sudo.read_text())
        yn = lambda b: "yes" if b else "no"
        out += [
            "## E4c: sudo state deletion",
            "",
            f"- Same call from a non-root account rejected: {s['privilege']['nonRootCallRejectedWith'] or 'NOT rejected'}",
            f"- Ciphertext in state after killStorage: {yn(s['afterKillStorage']['ciphertextInState'])}; "
            f"record metadata still in state: {yn(s['afterKillStorage']['recordMetaInState'])}",
            f"- All {s['history']['blocksCompared']} finalized block hashes up to the storing block unchanged: "
            f"{yn(s['history']['allBlockHashesUnchanged'])}",
            f"- Storing block body still contains the ciphertext: {yn(s['history']['storingBlockStillContainsCiphertext'])}",
            f"- Deletion recorded on-chain as sudo(killStorage) in block {s['audit']['deletionBlock']}, "
            f"signed by the sudo key: {yn(s['audit']['signerIsSudoKey'])}; Sudid result: {s['audit']['sudidResult']}",
            "",
        ]

    fault_groups = []
    for d in sorted((root / "faults").glob("n*-f*"), key=lambda p: (int(p.name[1:].split("-")[0]), p.name)):
        runs = [r.parent for r in sorted(d.glob("rep*/summary.json"))]
        if runs:
            n, f = d.name[1:].split("-f")
            tolerated = "yes" if int(f) < int(n) / 3 else "no"
            fault_groups.append((f"N={n} f={f} (f < N/3: {tolerated})", runs))
    if fault_groups:
        lines, rows = table(
            fault_groups,
            fault_metrics,
            [
                ("block_rate_pre", "blocks/slot before", 2),
                ("block_rate_fault", "blocks/slot during fault", 2),
                ("finalized_during_fault", "blocks finalized during fault", 1),
                ("max_lag_fault", "max finality lag (blocks)", 1),
                ("recovery_s", "recovery after restart (s)", 1),
                ("success_ratio", "tx success", 3),
                ("finality_max_s", "worst tx finality (s)", 1),
            ],
            "E4b: authority faults (60 s outage under 10 tx/s)",
            "case",
        )
        out += lines
        csv_rows += [{"part": "faults", **r} for r in rows]

    over_groups = []
    for target in ("single", "all"):
        runs = [r.parent for r in sorted((root / "overload" / target).glob("rep*/summary.json"))]
        if runs:
            over_groups.append((f"{target} endpoint{'s' if target == 'all' else ''}", runs))
    if over_groups:
        lines, rows = table(
            over_groups,
            overload_metrics,
            [
                ("rpc_loaded_baseline_p50_ms", "loaded node RPC p50, idle (ms)", 1),
                ("rpc_loaded_load_p50_ms", "loaded node RPC p50 (ms)", 1),
                ("rpc_loaded_load_p95_ms", "loaded node RPC p95 (ms)", 1),
                ("rpc_others_load_p95_ms", "other nodes RPC p95 (ms)", 1),
                ("rpc_loaded_timeouts", "loaded node RPC timeouts", 1),
                ("max_best_block_gap_s", "longest gap between blocks (s)", 1),
                ("max_finality_lag", "max finality lag (blocks)", 1),
                ("throughput_tps", "throughput (TPS)", 1),
                ("rpc_rejected", "tx rejected by RPC", 0),
            ],
            "E4a: availability at ~2x capacity (400 tx/s for 60 s, 3 authorities)",
            "load sent to",
        )
        out += lines
        csv_rows += [{"part": "overload", **r} for r in rows]

    (root / "aggregate_e4.md").write_text("\n".join(out) + "\n")
    if csv_rows:
        cols = sorted({k for r in csv_rows for k in r}, key=lambda k: (k not in ("part", "case", "reps"), k))
        with open(root / "aggregate_e4.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(csv_rows)
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
