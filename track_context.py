import time
from collections import defaultdict
from bench import read
STATS = {}

def load(d):
    return {"blocks": read(f"{d}/blocks.jsonl"), "q": read(f"{d}/context_queries.jsonl")}

def _kind(b):
    k = b["kind"].lower()
    return "docs" if k.startswith("doc") else "board" if k.startswith("board") else k

def _solve(bucket, q):
    docs = board = None; guides = []
    for b in bucket:
        if not b["readable"]: continue
        if b["org"] != q["org"] or b["route"] != q["route"] or b["day"] != q["day"]: continue
        k = _kind(b)
        if k == "docs" and b["state"] == "approved" and (docs is None or b["rev"] > docs["rev"]): docs = b
        elif k == "board" and b["state"] == "confirmed" and (board is None or b["rev"] > board["rev"]): board = b
        elif k == "guide" and b["state"] == "approved" and b["topic"] is not None: guides.append(b)
    cites = [x for x in (docs, board) if x]
    if docs and board and docs["gate"] == board["gate"]:
        action, gate, why = "print", docs["gate"], "docs and board agree"
    else:
        action, gate = "hold", None
        why = ("docs missing" if not docs else "board confirmation missing" if not board else "docs and board disagree")
    packed = [b["id"] for b in cites]
    if action == "print":
        used = sum(b["cost"] for b in cites)
        cheapest = {}
        for g in guides:
            if g["gate"] == gate and (g["topic"] not in cheapest or g["cost"] < cheapest[g["topic"]]["cost"]):
                cheapest[g["topic"]] = g
        for g in sorted(cheapest.values(), key=lambda b: (b["cost"], b["id"])):   # most topics for the budget
            if used + g["cost"] <= q["budget"]:
                packed.append(g["id"]); used += g["cost"]
    return {"q": q["q"], "action": action, "gate": gate,
            "citations": sorted(b["id"] for b in cites), "packed": packed}, why

def run(data, impl, args):
    STATS.clear()
    if impl == "baseline":
        STATS["index_s"] = 0.0
        fn = lambda q: _solve(data["blocks"], q)
    else:
        t = time.perf_counter(); idx = defaultdict(list)
        for b in data["blocks"]:
            if b["readable"]: idx[(b["org"], b["route"], b["day"])].append(b)
        STATS["index_s"] = round(time.perf_counter() - t, 4)
        fn = lambda q: _solve(idx[(q["org"], q["route"], q["day"])], q)
    res, why = [], {}
    for q in data["q"]:
        o, w = fn(q); res.append(o); why[q["q"]] = w
    STATS["_why"] = why
    STATS["prints"] = sum(r["action"] == "print" for r in res)
    return res, (fn, data["q"])

def demo(data, results):
    cost = {b["id"]: b["cost"] for b in data["blocks"]}
    for want in ("print", "hold"):
        r = next(x for x in results if x["action"] == want)
        print(f"\n{want}: {r['q']} gate={r['gate']} reason={STATS['_why'][r['q']]}")
        print("  evidence:", r["citations"], "| packed:", r["packed"],
              "| units:", sum(cost[i] for i in r["packed"]), "/ 800")