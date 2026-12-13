import time
from collections import Counter, defaultdict
from bench import read
STATS = {}

def load(d):
    return {"dir": read(f"{d}/directory.jsonl"), "q": read(f"{d}/people_queries.jsonl")}

def _out(q, hits):
    n = len(hits)
    return {"q": q["q"], "action": "match" if n == 1 else ("ask" if n > 1 else "none"),
            "user": hits[0]["id"] if n == 1 else None}

def baseline(rows, q):                      # scans every directory row
    key, hits = q["name"].strip().lower(), []
    for r in rows:
        if (r["org"] == q["org"] and r["route"] == q["route"] and r["state"] == "member"
                and r["active"] is True and (q["role"] is None or r["role"] == q["role"])):
            if (r["id"] == q["caller"]) if key == "me" else (r["name"].strip().lower() == key):
                hits.append(r)
    return _out(q, hits), len(rows)

def build(rows):                            # active members only, keyed by org+route+name
    by_name, by_id = defaultdict(list), {}
    for r in rows:
        if r["state"] == "member" and r["active"] is True:
            by_name[(r["org"], r["route"], r["name"].strip().lower())].append(r)
            by_id[(r["org"], r["route"], r["id"])] = r
    return by_name, by_id

def entry(idx, q):
    by_name, by_id = idx
    key = q["name"].strip().lower()
    if key == "me":
        r = by_id.get((q["org"], q["route"], q["caller"]))
        cands = [r] if r else []
    else:
        cands = by_name.get((q["org"], q["route"], key), [])
    hits = [r for r in cands if q["role"] is None or r["role"] == q["role"]]
    return _out(q, hits), len(cands)

def run(data, impl, args):
    STATS.clear()
    if impl == "baseline":
        STATS["index_s"] = 0.0
        fn = lambda q: baseline(data["dir"], q)
    else:
        t = time.perf_counter(); idx = build(data["dir"]); STATS["index_s"] = round(time.perf_counter() - t, 4)
        fn = lambda q: entry(idx, q)
    res, seen = [], 0
    for q in data["q"]:
        o, n = fn(q); res.append(o); seen += n
    STATS["rows_inspected_per_lookup"] = round(seen / len(data["q"]), 2)
    return res, (fn, data["q"])

def demo(data, results):
    rows = data["dir"]
    print("\n(org, state, active) counts:")
    for k, v in sorted(Counter((r["org"], r["state"], r["active"]) for r in rows).items(), key=str):
        print("  ", k, v)
    qs = {q["q"]: q for q in data["q"]}
    m = next(r for r in results if r["action"] == "match")
    q = qs[m["q"]]
    print(f"\npreview: {q['name']!r} on {q['route']} -> match {m['user']}")
    target = next(r for r in rows if r["id"] == m["user"])
    target["active"] = False                # live change after the preview
    after = entry(build(rows), q)[0]
    target["active"] = True
    print(f"after deactivating {m['user']}: action={after['action']} user={after['user']} (re-resolved at send time)")