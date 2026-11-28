"""Aggregate resources.csv from sweep.sh: mean/peak CPU (% of one core) and memory per component during load,
plus storage growth per peer/node. Usage: aggregate.py <ROOT>"""
import csv, glob, os, statistics as st, sys
ROOT = sys.argv[1]; TRIM = 10_000  # ms trimmed at both ends of the load window

def comp(kind, name):
    if kind == "substrate": return "node"
    if name.startswith("peer"): return "peer"
    if name.startswith("orderer"): return "orderer"
    if name.startswith("dev-peer"): return "chaincode"
    return None  # load-generator containers are excluded on both platforms

def one(path):
    rows = list(csv.DictReader(open(path)))
    load = [r for r in rows if r["loadActive"] == "1"]
    if not load: return None
    t0, t1 = int(load[0]["epochMs"]) + TRIM, int(load[-1]["epochMs"]) - TRIM
    per = {}
    ledger = {}
    for r in load:
        t = int(r["epochMs"])
        if r["kind"] == "ledger":
            ledger.setdefault(r["name"], []).append((t, int(r["memBytes"]))); continue
        if not (t0 <= t <= t1): continue
        c = comp(r["kind"], r["name"])
        if c: per.setdefault((c, r["name"]), []).append((float(r["cpuPct"]), int(r["memBytes"])))
    out = {}
    for (c, n), v in per.items():
        cpu = [a for a, _ in v]; mem = [b for _, b in v]
        out.setdefault(c, []).append((st.mean(cpu), max(cpu), st.mean(mem) / 2**20, max(mem) / 2**20))
    res = {c: tuple(st.mean(x[i] for x in v) for i in range(4)) + (len(v),) for c, v in out.items()}
    res["_totalcpu"] = sum(res[c][0] * res[c][4] for c in res)
    res["_totalmem"] = sum(res[c][2] * res[c][4] for c in res if not c.startswith("_"))
    # storage growth over the load window, per peer / node
    d = os.path.dirname(path)
    if ledger:
        g = [v[-1][1] - v[0][1] for v in ledger.values() if len(v) > 1]
        res["_growMiB"] = st.mean(g) / 2**20 if g else float("nan")
    elif os.path.exists(os.path.join(d, "storage.csv")):
        s = [r for r in csv.DictReader(open(os.path.join(d, "storage.csv"))) if r["phase"] == "run"]
        res["_growMiB"] = (int(s[-1]["dbBytes"]) - int(s[0]["dbBytes"])) / 2**20 if len(s) > 1 else float("nan")
    return res

def ms(v):
    v = [x for x in v if x == x]
    return (st.mean(v), st.stdev(v) if len(v) > 1 else 0.0, len(v)) if v else (float("nan"), 0, 0)

for plat in ("substrate", "fabric"):
    for rd in sorted(glob.glob(f"{ROOT}/{plat}/rate*"), key=lambda p: int(p.split("rate")[-1])):
        reps = [r for r in (one(p) for p in sorted(glob.glob(f"{rd}/rep*/resources.csv"))) if r]
        if not reps: continue
        print(f"== {plat} {os.path.basename(rd)} reps={len(reps)}")
        comps = sorted({c for r in reps for c in r if not c.startswith("_")})
        for c in comps:
            m = [ms([r[c][i] for r in reps if c in r]) for i in range(4)]
            print(f"  {c:9s} x{reps[0][c][4]}: CPU mean {m[0][0]:6.1f}±{m[0][1]:.1f}%  peak {m[1][0]:6.1f}%  "
                  f"RSS mean {m[2][0]:7.1f}±{m[2][1]:.1f} MiB  peak {m[3][0]:7.1f} MiB")
        for k in ("_totalcpu", "_totalmem", "_growMiB"):
            m = ms([r.get(k, float("nan")) for r in reps]); print(f"  {k}: {m[0]:.1f} ± {m[1]:.1f} (n={m[2]})")
