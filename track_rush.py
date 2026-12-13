import heapq
from bench import read
STATS = {}

def load(d):
    jobs = {r["user"]: r for r in read(f"{d}/jobs.jsonl")}
    opens = {r["user"] for r in read(f"{d}/events.jsonl") if r["trigger"] == "open"}
    return {"jobs": jobs, "opens": opens}

def _sim(jobs, ou, nu, X, workers):
    mode = {u: "full" for u in ou}
    for i, u in enumerate(nu): mode[u] = "full" if i < X else "basic"
    openset = set(ou)
    heap = [(0, w) for w in range(workers)]; heapq.heapify(heap)
    ro, rn, io, inn = [], [], 0, 0
    rows, remaining, last, open_last = [], len(ou) + len(nu), 0, 0
    while remaining:
        t, w = heapq.heappop(heap)
        if ro and ro[0][0] <= t:       u = heapq.heappop(ro)[1]; retry = True
        elif io < len(ou):             u = ou[io]; io += 1; retry = False
        elif rn and rn[0][0] <= t:     u = heapq.heappop(rn)[1]; retry = True
        elif inn < len(nu):            u = nu[inn]; inn += 1; retry = False
        else:                          # nothing ready: wait for the next retry
            nxt = min(h[0][0] for h in (ro, rn) if h)
            heapq.heappush(heap, (max(t, nxt), w)); continue
        j = jobs[u]
        if not retry and j["fail_first"]:
            dur, gate = 400, None
            heapq.heappush(ro if u in openset else rn, (t + dur + 2000, u))
        else:
            dur, gate = (1200 if mode[u] == "full" else 250), j["gate"]
            remaining -= 1; last = max(last, t + dur)
            if u in openset: open_last = max(open_last, t + dur)
        rows.append({"user": u, "worker": w, "start_ms": t, "mode": mode[u], "gate": gate})
        heapq.heappush(heap, (t + dur, w))
    return rows, (last <= 300000 and open_last <= 120000), last

def run(data, impl, args):
    STATS.clear()
    jobs, opens, W = data["jobs"], data["opens"], args.workers
    key = lambda u: (not jobs[u]["fail_first"], u)
    ou = sorted((u for u in jobs if u in opens), key=key)
    nu = sorted((u for u in jobs if u not in opens), key=key)
    best, lo, hi = _sim(jobs, ou, nu, 0, W), 0, len(nu)
    if best[1]:
        while lo < hi:
            mid = (lo + hi + 1) // 2
            r = _sim(jobs, ou, nu, mid, W)
            if r[1]: lo, best = mid, r
            else: hi = mid - 1
    else:
        print("WARNING: infeasible even with all-basic for non-open users", flush=True)
    rows = sorted(best[0], key=lambda r: (r["start_ms"], r["worker"]))
    STATS.update(workers=W, full_deliveries=len(ou) + lo, full_share=round((len(ou) + lo) / len(jobs), 3),
                last_ms=best[2], feasible=best[1])
    return rows, None

def demo(data, results):
    jobs = data["jobs"]
    u = next(x for x in data["opens"] if jobs[x]["fail_first"])
    print(f"\ntimeline for {u} (opened the page, first attempt fails):")
    for r in results:
        if r["user"] == u:
            print("  ", r)
    import llm
    print("brief:", llm.brief(jobs[u]))
    print("model calls:", llm.STATS)