"""Terminal demo. Simulated only: nothing is sent, ordered or scheduled."""
import time
# from shuttle import answer, T, Store, ScanStore
from shuttle import answer, ScanStore

MIRA = "mira.sen@tamarind.example"
def show(tag, q, a):
    d = a["decision"] or {}
    print(f"{tag:<22}{q['at'][11:16]}  route={d.get('route')} gate={d.get('gate')} sheet={d.get('sheet')} marshal={d.get('marshal')}")

def run(s, qs):
    mine = sorted((q for q in qs if q["login"].lower() == MIRA), key=lambda q: q["at"])
    at = {q["at"][11:16]: q for q in mine}
    print("== Mira, same question over the morning (gate null = 'still checking, ask the transport desk')")
    for hm in ("08:43", "08:52", "08:53", "08:54", "09:00", "09:03"):
        if hm in at: show("Mira", at[hm], answer(at[hm], s))
    q = at["08:54"]; why = []; answer(q, s, why)
    print("\n== Evidence at 08:54 (records Chief ignored, and why)"); print(*why[:8], sep="\n")

    q = at["09:00"]; base = answer(q, s)
    print("\n== Duplicate replay: same marshal confirmation delivered again")
    row = next(r for r in s.rows["dispatch"].values() if r["id"] == base["decision"]["marshal"])
    print("changed:", s.put("dispatch", dict(row)), "| answer identical:", answer(q, s) == base)

    print("\n== Live update: transport posts sheet rev 99, gate 5, at 09:02 (marshal still says gate 7)")
    new = dict(next(r for r in s.rows["dispatch"].values() if r["id"] == base["decision"]["sheet"]),
               id="demo-sheet-99", revision=99, gate=5, at="2026-12-14T09:02+05:30")
    q3 = at["09:03"]; before = answer(q3, s)
    print("changed:", s.put("dispatch", new)); n = 2000; t0 = time.perf_counter()
    for _ in range(n): after = answer(q3, s)
    entry = (time.perf_counter() - t0) / n
    show("09:03 before", q3, before); show("09:03 after update", q3, after)
    b = ScanStore()
    for t, rows in s.rows.items():
        for r in rows.values(): b.put(t, r)
    t0 = time.perf_counter(); assert answer(q3, b) == after; scan = time.perf_counter() - t0
    print(f"time to re-answer after one update: entry {entry*1e3:.3f} ms | baseline (rescan) {scan*1e3:.1f} ms")
    trip = after["passage"]["trip"]
    print("records re-read: this rider's alias rows + mail sent to them, trip's dispatch rows",
          len(list(s.get("dispatch", "trip", ("TW", trip, '2026-12-14', "sheet")))) + len(list(s.get("dispatch", "trip", ("TW", trip, '2026-12-14', "marshal")))), "| everything else untouched")

    print("\n== 09:00 compare: another rider whose trip is R070")
    for x in qs:
        if x["at"][11:16] == "09:00":
            a = answer(x, s)
            if a["decision"] and a["decision"]["route"] == "R070":
                show("R070 rider", x, a); show("Mira R017", q, base); break
    else: print("(no R070 rider in this size)")
