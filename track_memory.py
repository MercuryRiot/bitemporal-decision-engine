import time
from collections import defaultdict
from bench import read
STATS = {}

def load(d):
    return {"facts": read(f"{d}/facts.jsonl"), "q": read(f"{d}/memory_queries.jsonl")}

def _supp(f, at):                           # forgot/revoked has arrived, that minute included
    return any(f[k] is not None and f[k] <= at for k in ("forgot_at", "revoked_at"))

def _pick(cands, q, at, plan):
    best = {}
    for f in cands:
        if f["org"] != q["org"] or f["route"] != q["route"]: continue
        if f["owner"] is not None and f["owner"] != q["viewer"]: continue
        if f["field"] not in ("gate", "note"): continue
        if f["start"] is not None and f["start"] > plan: continue
        if f["end"] is not None and plan >= f["end"]: continue
        if _supp(f, at): continue
        cur = best.get(f["field"])
        if cur is None or (f["start"] or "") > (cur["start"] or ""): best[f["field"]] = f
    g, n = best.get("gate"), best.get("note")
    return {"q": q["q"], "gate": g["value"] if g else None, "note": n["value"] if n else None,
            "sources": [x["id"] for x in (g, n) if x]}

class Entry:
    def __init__(self, facts):
        self.idx, self.by_id = defaultdict(list), {f["id"]: f for f in facts}
        for f in facts: self.idx[(f["org"], f["route"])].append(f)
        self.cache, self.hits, self.stale, self.example = {}, 0, 0, None

    def answer(self, q):
        at = q["at"]; plan = q["as_of"] or at
        key = (q["org"], q["route"], q["viewer"], plan)
        c = self.cache.get(key)
        if c and at >= c[0]:                # only reuse when the stream moved forward
            bad = [i for i in c[1]["sources"] if _supp(self.by_id[i], at)]
            if not bad:
                self.hits += 1
                out = dict(c[1]); out["q"] = q["q"]; out["sources"] = list(c[1]["sources"]); return out
            self.stale += 1
            if self.example is None:        # IDs and times only, never the suppressed text
                f = self.by_id[bad[0]]
                self.example = {"q": q["q"], "fact": bad[0], "at": at,
                                "forgot_at": f["forgot_at"], "revoked_at": f["revoked_at"]}
        out = _pick(self.idx[(q["org"], q["route"])], q, at, plan)
        self.cache[key] = (at, out)
        return dict(out)

def run(data, impl, args):
    STATS.clear()
    qs = sorted(data["q"], key=lambda q: q["at"])       # stream order; sort is stable
    if impl == "baseline":
        STATS["index_s"] = 0.0
        fn = lambda q: _pick(data["facts"], q, q["at"], q["as_of"] or q["at"])
    else:
        t = time.perf_counter(); e = Entry(data["facts"]); STATS["index_s"] = round(time.perf_counter() - t, 4)
        fn = e.answer
        STATS["_entry"] = e
    res = [fn(q) for q in qs]
    if impl == "entry":
        e = STATS["_entry"]
        STATS.update(cache_hits=e.hits, rechecks_that_dropped_a_source=e.stale)
    return res, (fn, qs)

def demo(data, results):
    e = STATS.get("_entry")
    if not e: return print("run with --impl entry for the cache demo")
    print("\ncached answer rechecked when a forget/revoke arrives:")
    print("  ", e.example, "(text of the suppressed note is never printed)")