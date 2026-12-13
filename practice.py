import argparse, importlib, sys, time
from bench import peak_mib, p95_ms

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("track", choices=["people", "memory", "context", "rush"])
    ap.add_argument("datadir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--impl", choices=["entry", "baseline"], default="entry")
    ap.add_argument("--workers", type=int, default=24)      # rush only
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--p95", action="store_true")
    ap.add_argument("--sample", type=int, default=1000)     # queries used for p95
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()

    t = importlib.import_module("track_" + a.track)
    t0 = time.perf_counter()
    data = t.load(a.datadir)
    load_s = time.perf_counter() - t0
    results, probe = t.run(data, a.impl, a)
    import json
    with open(a.out, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total, peak = time.perf_counter() - t0, peak_mib()
    if a.stats:
        info = {k: v for k, v in t.STATS.items() if not k.startswith("_")}
        print(f"track={a.track} impl={a.impl} load={load_s:.3f}s total={total:.3f}s "
              f"peak={peak:.1f}MiB {info}", file=sys.stderr)
    if a.p95 and probe:
        fn, items = probe
        items = items[:a.sample]
        print(f"warm_p95={p95_ms(fn, items):.4f}ms ({len(items)} queries x 5 passes)", file=sys.stderr)
    if a.demo:
        t.demo(data, results)

if __name__ == "__main__":
    main()