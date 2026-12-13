"""Layered regression check. One line per layer; stops at the first failure.
  python regress.py            run L0..L7 on data/1000/shuttle
  python regress.py 3          run only L0..L3 (use while building L3)
  python regress.py --data data/10000/shuttle
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path
from shuttle import Store, ScanStore, answer, T, active, load, questions

D = "2026-12-14"
at = lambda hm, day=D: f"{day}T{hm}+05:30"
PASS = lambda n, trip="tripA", day=D: f"Pass {n} | Board {trip} | {day}\nhello"
NULLS = {"identity": None, "passage": None, "decision": None, "note": None}
_n = iter(range(10**6))

def ok(cond, msg):
    if not cond: raise AssertionError(msg)

def put(s, table, **r):
    r.setdefault("id", f"r{next(_n)}"); r.setdefault("org", "TW"); s.put(table, r); return r["id"]

def person(s, staff="U1", email="mira@x.example", start=at("00:00"), end=None, active=True, org="TW"):
    put(s, "staff", org=org, staff=staff, name="Mira", active=active)
    return put(s, "aliases", org=org, staff=staff, email=email, start=start, end=end)

def mail(s, to, body, sent="08:40", recv=None, sender="tickets@tamarind.example", org="TW"):
    return put(s, "mail", org=org, sender=sender, to=to, sent=at(sent), received=at(recv or sent),
               subject="s", body=body, thread="t")

def disp(s, rev, gate, hm, kind="sheet", status="approved", trip="tripA", org="TW", day=D, ends=None):
    return put(s, "dispatch", org=org, trip=trip, route="R1", day=day, at=at(hm), revision=rev, kind=kind,
               status=status, gate=gate, access_ends=at(ends) if ends else None, departure="09:10")
sheet = disp
marshal = lambda s, rev, gate, hm, **k: disp(s, rev, gate, hm, kind="marshal", status="confirmed", **k)

def note(s, text, start="08:41", forgot=None, owner="U1"):
    return put(s, "notes", owner=owner, text=text, start=at(start), forgot=at(forgot) if forgot else None)

def ask(s, hm, login="mira@x.example", why=None):
    return answer({"id": "q", "org": "TW", "login": login, "at": at(hm)}, s, why)

def rider():   # Mira with one valid pass for tripA: the base for layers 4-6
    s = Store(); a = person(s); m = mail(s, "mira@x.example", PASS(7)); return s, a, m

# ---------------------------------------------------------------- layers
def L0():  # store: records go in once, edits re-index, baseline store agrees
    s = Store(); row = dict(id="a", org="TW", staff="U1", email="Mira@X.example", start=at("00:00"), end=None)
    ok(s.put("aliases", row) is True, "first put should report a change")
    ok(s.put("aliases", dict(row)) is False, "replaying the same record must be a no-op")
    new = dict(row, email="new@x.example"); s.put("aliases", new)
    ok(not list(s.get("aliases", "email", ("TW", "mira@x.example"))), "edited record left a stale index entry")
    ok(len(list(s.get("aliases", "email", ("TW", "new@x.example")))) == 1, "edited record missing under its new key")
    b = ScanStore(); b.put("aliases", new)
    ok(list(b.get("aliases", "email", ("TW", "new@x.example"))) == [new], "baseline store disagrees with indexed store")

def L1():  # time: offsets, start inclusive, end exclusive
    ok(T(at("09:00")) == T("2026-12-14T03:30+00:00"), "offsets must be honoured (+05:30 vs +00:00)")
    r = dict(start=at("08:00"), end=at("09:00"))
    ok(not active(r, T(at("07:59"))), "before start must be inactive")
    ok(active(r, T(at("08:00"))), "start is inclusive")
    ok(not active(r, T(at("09:00"))), "end is exclusive")
    ok(active(dict(start=at("08:00"), end=None), T(at("23:59"))), "open end stays active")

def L2():  # identity
    s = Store(); a = person(s)
    ok(ask(s, "09:00", login="MIRA@X.EXAMPLE")["identity"] == {"staff": "U1", "alias": a}, "login must match ignoring case")
    s = Store(); person(s, "U1", "badge@x.example", end=at("08:30")); person(s, "U2", "badge@x.example", start=at("08:30"))
    ok(ask(s, "08:29", login="badge@x.example")["identity"]["staff"] == "U1", "before hand-off the old owner holds the address")
    ok(ask(s, "08:30", login="badge@x.example")["identity"]["staff"] == "U2", "at hand-off the new owner holds it")
    s = Store(); person(s, "U1", "dup@x.example"); person(s, "U2", "dup@x.example")
    ok(ask(s, "09:00", login="dup@x.example")["identity"] is None, "two active rows is not one person")
    s = Store(); person(s, "U1", "gone@x.example", active=False); person(s, "U3", "zz@x.example", org="ZZ")
    for login in ("gone@x.example", "nobody@x.example", "zz@x.example"):
        ok(ask(s, "09:00", login=login) == NULLS, f"{login}: inactive, unknown or other-org must null all four groups")

def L3():  # passage
    s, a, m1 = rider()
    ok(ask(s, "09:00")["passage"] == {"mail": m1, "alias": a, "trip": "tripA"}, "plain pass not returned")
    for body, kw in [(PASS(99), dict(sender="tickets@tamarind-ops.example")),
                     ("Heard Gate 8.\n> " + PASS(98).split("\n")[0], dict(sender="dispatch-chat@works.example")),
                     (PASS(97, day="2026-12-13"), {}), (PASS(96), dict(sent="09:30")),
                     (PASS(95), dict(sent="08:00", recv="09:30")), ("Quote:\n" + PASS(94), {})]:
        mail(s, "mira@x.example", body, **kw)
    ok(ask(s, "09:00")["passage"]["mail"] == m1, "a decoy (sender, quote, date, future, late receipt) beat the real pass")
    s, a, _ = rider(); m10 = mail(s, "mira@x.example", PASS(10)); mail(s, "mira@x.example", PASS(9))
    ok(ask(s, "09:00")["passage"]["mail"] == m10, "pass 10 must beat pass 9 (numeric, not text)")
    s, a, _ = rider(); mail(s, "mira@x.example", PASS(8), sent="08:10"); late = mail(s, "mira@x.example", PASS(8), sent="08:20")
    ok(ask(s, "09:00")["passage"]["mail"] == late, "equal pass numbers: latest sent wins")
    s = Store(); old = person(s, "U1", "badge@x.example", end=at("08:30")); new = person(s, "U2", "badge@x.example", start=at("08:30"))
    early = mail(s, "badge@x.example", PASS(5), sent="08:00", recv="08:50"); later = mail(s, "badge@x.example", PASS(4), sent="08:45")
    ok(ask(s, "09:00", login="badge@x.example")["passage"] == {"mail": later, "alias": new, "trip": "tripA"},
       "recipient must be resolved at send time: new owner gets only mail sent after hand-off")
    s, a, _ = rider(); can = mail(s, "mira@x.example", f"Pass 8 | Cancel | {D}\nbye")
    r = ask(s, "09:00"); ok(r["passage"] == {"mail": can, "alias": a, "trip": None}, "cancel must keep proof and null the trip")
    ok(r["decision"] is None and r["note"] is None, "a cancel must null decision and note")
    s = Store(); a = person(s); r = ask(s, "09:00")
    ok(r["identity"]["staff"] == "U1" and r["passage"] is None and r["decision"] is None and r["note"] is None,
       "no pass: identity stays, the other three are null")

def L4():  # decision
    def world(): s, _, _ = rider(); return s
    s = world(); sh = sheet(s, 5, 7, "08:52"); mr = marshal(s, 5, 7, "08:53")
    ok(ask(s, "08:53")["decision"] == {"route": "R1", "gate": 7, "sheet": sh, "marshal": mr}, "agreeing sources must give the gate")
    d = ask(s, "08:52")["decision"]
    ok(d["gate"] is None and d["sheet"] == sh and d["marshal"] is None, "sheet without confirmation: null gate, sheet id kept")
    s = world(); sheet(s, 5, 7, "08:00"); marshal(s, 5, 4, "08:00")
    ok(ask(s, "09:00")["decision"]["gate"] is None, "disagreement must give a null gate")
    s = world(); sheet(s, 5, 7, "08:00"); live = marshal(s, 5, 7, "08:00"); marshal(s, 7, 4, "08:54", ends="08:54")
    ok(ask(s, "09:00")["decision"]["marshal"] == live, "filter before ranking: an ended higher revision must not hide the live one")
    s = world(); sheet(s, 5, 7, "08:00"); marshal(s, 5, 7, "08:00", ends="08:52")
    ok(ask(s, "08:51")["decision"]["marshal"] and ask(s, "08:52")["decision"]["marshal"] is None, "access_ends is exclusive")
    s = world(); ok_s = sheet(s, 5, 7, "08:00"); sheet(s, 6, 4, "08:30", status="draft"); sheet(s, 8, 4, "09:10")
    ok(ask(s, "09:00")["decision"]["sheet"] == ok_s, "draft and future sheets must be ignored")
    s = world(); hi = sheet(s, 6, 4, "08:00"); sheet(s, 5, 7, "08:30")
    ok(ask(s, "09:00")["decision"]["sheet"] == hi, "higher revision beats later posting time")
    s = world(); sheet(s, 5, 4, "08:00"); later = sheet(s, 5, 7, "08:30")
    ok(ask(s, "09:00")["decision"]["sheet"] == later, "equal revision: later posting time wins")
    s = world(); mine = sheet(s, 5, 7, "08:00"); sheet(s, 9, 1, "08:00", org="ZZ"); sheet(s, 9, 1, "08:00", day="2026-12-13")
    ok(ask(s, "09:00")["decision"]["sheet"] == mine, "other organisation and other day must be ignored")

def L5():  # note
    s, _, _ = rider(); n1 = note(s, "older", "08:41"); n2 = note(s, "newer", "08:50"); note(s, "not mine", "08:55", owner="U2")
    ok(ask(s, "09:00")["note"] == {"source": n2, "text": "newer"}, "latest start wins, other owner ignored")
    s, _, _ = rider(); n = note(s, "hi", "08:41", forgot="08:54")
    ok(ask(s, "08:40")["note"] is None, "note not started yet")
    ok(ask(s, "08:41")["note"] == {"source": n, "text": "hi"}, "start is inclusive")
    ok(ask(s, "08:53")["note"] is not None and ask(s, "08:54")["note"] is None, "forgot is exclusive")
    s, _, _ = rider(); note(s, "SECRETTEXT", "08:41", forgot="08:54"); why = []; r = ask(s, "09:00", why=why)
    ok("SECRETTEXT" not in json.dumps(r) + " ".join(why), "forgotten text leaked into the answer or the trace")

def L6():  # live change
    s, _, _ = rider(); sh = sheet(s, 5, 7, "08:00"); marshal(s, 5, 7, "08:00"); n = note(s, "hi", "08:41")
    before = ask(s, "09:03"); ok(before["decision"]["gate"] == 7 and before["note"], "setup")
    ok(s.put("dispatch", dict(s.rows["dispatch"][sh])) is False, "replayed record must be a no-op")
    ok(ask(s, "09:03") == before, "replay must not change the answer")
    sheet(s, 99, 5, "09:02")
    ok(ask(s, "09:03")["decision"]["gate"] is None, "a new disagreeing sheet must turn the gate null")
    s.put("notes", dict(s.rows["notes"][n], forgot=at("09:01")))
    ok(ask(s, "09:03")["note"] is None, "stale answer: note forgotten after the first ask must disappear")
    s = Store(); person(s, "U1", "badge@x.example"); mail(s, "badge@x.example", PASS(3), sent="08:45")
    ok(ask(s, "09:00", login="badge@x.example")["passage"], "setup: U1 holds the address")
    s.put("aliases", dict(s.rows["aliases"][next(iter(s.rows["aliases"]))], end=at("08:30")))
    person(s, "U2", "badge@x.example", start=at("08:30"))
    r = ask(s, "09:00", login="badge@x.example")
    ok(r["identity"]["staff"] == "U2" and r["passage"]["alias"] == r["identity"]["alias"], "new alias owner must take over identity and the earlier mail")

def L7(data="data/1000/shuttle"):  # real data: checker passes, baseline agrees, Mira timeline
    s, qs = load(data), questions(data)
    out = Path(tempfile.mkdtemp()) / "o.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for q in qs: print(json.dumps(dict(answer(q, s), q=q["id"])), file=f)
    size = "10000" if "10000" in Path(data).parts else "1000"
    r = subprocess.run([sys.executable, "check.py", "shuttle", size, str(out)], capture_output=True, text=True)
    ok(r.returncode == 0, "checker did not PASS: " + r.stdout.strip().splitlines()[-3:].__str__())
    b = load(data, ScanStore); sample = qs[:: max(1, len(qs) // 25)]
    ok(all(answer(q, s) == answer(q, b) for q in sample), "indexed and baseline stores disagree on real data")
    mira = sorted((q for q in qs if q["login"].lower() == "mira.sen@tamarind.example"), key=lambda q: q["at"])
    if mira:
        gates = [answer(q, s)["decision"]["gate"] for q in mira]
        ok(gates == [4, None, 7, 7, 7, 7], f"Mira's 08:43/52/53/54/09:00/09:03 gates should be 4,None,7,7,7,7 but are {gates}")

SIZES = ["1000"]            # --full adds 10000
NS = type("NS", (), {"workers": 24})()

def _real(track):
    for size in SIZES:
        out = Path(tempfile.mkdtemp()) / f"{track}.jsonl"
        r = subprocess.run([sys.executable, "practice.py", track, f"practice/data/{size}", "--out", str(out)],
                           capture_output=True, text=True)
        ok(r.returncode == 0, f"practice.py crashed on {size}: " + r.stderr.strip()[-200:])
        r = subprocess.run([sys.executable, "practice/check.py", track, size, str(out)], capture_output=True, text=True)
        ok(r.returncode == 0, f"checker {size}: " + str(r.stdout.strip().splitlines()[-2:]))

def L8():  # people
    import track_people as t
    d = lambda i, n, **k: {"org": "TW", "id": i, "name": n, "route": "R1", "role": "marshal",
                           "state": "member", "active": True, **k}
    rows = [d("U1", "Priya Rao"), d("U2", "priya rao"), d("U3", "Priya Rao", active=False),
            d("U4", "Priya Rao", org="ZZ"), d("U5", "Priya Rao", state="invite", active=False)]
    q = lambda n, **k: {"q": "x", "org": "TW", "caller": "U1", "name": n, "route": "R1", "role": None, **k}
    for impl in ("baseline", "entry"):
        a = lambda qq, r=rows: t.run({"dir": r, "q": [qq]}, impl, NS)[0][0]
        ok(a(q(" PRIYA RAO "))["action"] == "ask", f"{impl}: two active namesakes must give ask")
        ok(a(q("Priya Rao"), [rows[0]] + rows[2:])["user"] == "U1", f"{impl}: inactive, other-org and invite rows must not count")
        ok(a(q("Priya"))["action"] == "none", f"{impl}: partial name must not match")
        ok(a(q("Priya Rao", role="rider"))["action"] == "none", f"{impl}: role filter ignored")
        ok(a(q("me"))["user"] == "U1", f"{impl}: 'me' must resolve to the caller")
    _real("people")

def L9():  # memory
    import track_memory as t
    F = lambda i, f, v, s, e=None, o=None, **k: {"id": i, "org": "TW", "route": "R1", "owner": o, "field": f,
        "value": v, "start": s, "end": e, "forgot_at": None, "revoked_at": None, **k}
    facts = [F("a", "gate", 4, "08:00", "08:52"), F("b", "gate", 7, "08:52"),
             F("n", "note", "x", "08:40", o="U1", forgot_at="08:55")]
    Q = lambda at_, as_of=None, v="U1": {"q": f"{at_}|{as_of}|{v}", "org": "TW", "route": "R1",
                                          "viewer": v, "at": at_, "as_of": as_of}
    qs = [Q("08:54"), Q("08:55"), Q("08:58", "08:43"), Q("08:54", None, "U2")]
    for impl in ("baseline", "entry"):
        r = {x["q"]: x for x in t.run({"facts": facts, "q": qs}, impl, NS)[0]}
        a = r["08:54|None|U1"]
        ok(a["note"] == "x" and a["gate"] == 7 and "n" in a["sources"], f"{impl}: live note and gate at 08:54")
        ok(r["08:55|None|U1"]["note"] is None, f"{impl}: forgot_at has arrived at 08:55")
        ok(r["08:58|08:43|U1"]["gate"] == 4 and r["08:58|08:43|U1"]["note"] is None, f"{impl}: historical plan without the forgotten note")
        ok(r["08:54|None|U2"]["note"] is None, f"{impl}: another viewer must not see U1's note")
    _real("memory")

def L10():  # context
    import track_context as t
    B = lambda i, k, st, g, rev=1, **x: {"id": i, "org": "TW", "route": "R1", "day": "D", "kind": k, "rev": rev,
        "state": st, "readable": True, "gate": g, "topic": None, "cost": 100, **x}
    qq = {"q": "q", "org": "TW", "route": "R1", "day": "D", "budget": 800, "viewer": "U1"}
    base = [B("d1", "docs", "approved", 4, 1), B("d2", "docs", "approved", 7, 2), B("b1", "board", "confirmed", 7, 1),
            B("m", "mail", "forwarded", 4), B("g1", "guide", "approved", 7, topic="t1"),
            B("g2", "guide", "approved", 7, topic="t1", cost=50)]
    for impl in ("baseline", "entry"):
        r = t.run({"blocks": base, "q": [qq]}, impl, NS)[0][0]
        ok(r["action"] == "print" and r["gate"] == 7 and r["citations"] == ["b1", "d2"], f"{impl}: highest revisions must agree to print")
        ok("g2" in r["packed"] and "g1" not in r["packed"], f"{impl}: one guide per topic, cheapest")
        r = t.run({"blocks": [B("d", "docs", "approved", 7), B("b", "board", "confirmed", 4, readable=False)], "q": [qq]}, impl, NS)[0][0]
        ok(r["action"] == "hold" and r["gate"] is None and r["citations"] == ["d"], f"{impl}: unreadable board must hold")
    _real("context")

def L11():  # rush
    import track_rush as t
    jobs = {u: {"user": u, "route": "R", "gate": 1, "fail_first": f} for u, f in (("A", True), ("B", False), ("C", False))}
    rows = t.run({"jobs": jobs, "opens": {"A"}}, "entry", NS)[0]
    a = sorted((r for r in rows if r["user"] == "A"), key=lambda r: r["start_ms"])
    ok(len(a) == 2 and a[0]["gate"] is None, "a fail-first job needs exactly one failed null-gate attempt")
    ok(a[1]["start_ms"] >= a[0]["start_ms"] + 400 + 2000, "retry must wait 2000 ms after the failure ends")
    ok(all(0 <= r["worker"] < 24 for r in rows), "worker outside 0..23")
    _real("rush")

LAYERS = [("L0 store", L0), ("L1 time", L1), ("L2 identity", L2), ("L3 passage", L3),
          ("L4 decision", L4), ("L5 note", L5), ("L6 live change", L6), ("L7 real data", L7),
          ("L8 people", L8), ("L9 memory", L9), ("L10 context", L10), ("L11 rush", L11)]

def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("upto", nargs="?", type=int, default=len(LAYERS) - 1)
    cli.add_argument("--data", default="data/1000/shuttle")
    cli.add_argument("--full", action="store_true")
    a = cli.parse_args()
    if a.full: SIZES.append("10000")
    for name, fn in LAYERS[: a.upto + 1]:
        try:
            fn(a.data) if fn is L7 else fn()
        except Exception as e:
            print(f"{name:<16}FAIL  {type(e).__name__}: {e}")
            print(f"stopped: fix {name.split()[0]} before trusting any higher layer"); sys.exit(1)
        print(f"{name:<16}PASS")

if __name__ == "__main__":
    main()
