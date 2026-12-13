"""Chief's gate answers. Python 3.9+, stdlib only, offline.
  python3 shuttle.py DATA_FOLDER > out.jsonl       answer every question
  python3 shuttle.py DATA_FOLDER --why QUESTION_ID  show evidence + a rejected record
  python3 shuttle.py DATA_FOLDER --demo             duplicate replay + live update on Mira
"""
import argparse, json, re, sys, time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

T0 = time.perf_counter()
DAY, SENDER = "2026-12-14", "tickets@tamarind.example"
PASS = re.compile(r"Pass (\d+) \| (?:Board (\w+)|(Cancel)) \| " + DAY + r"$")
T = lambda s: int(datetime.fromisoformat(s).timestamp())          # offsets honoured

# table -> index name -> key. Each index maps key -> {record id: row}, so a replay overwrites and an edit re-indexes.
IDX = {
    "staff":    {"k": lambda r: (r["org"], r["staff"])},
    "aliases":  {"email": lambda r: (r["org"], r["email"].lower()), "staff": lambda r: (r["org"], r["staff"])},
    "mail":     {"to": lambda r: (r["org"], r["to"].lower())},
    "dispatch": {"trip": lambda r: (r["org"], r["trip"], r["day"], r["kind"])},
    "notes":    {"owner": lambda r: (r["org"], r["owner"])},
}

class Store:
    def __init__(self):
        self.rows = {t: {} for t in IDX}
        self.ix = {t: {n: defaultdict(dict) for n in IDX[t]} for t in IDX}

    def put(self, table, row):
        """Idempotent. Returns False for an exact duplicate, True when something changed."""
        old = self.rows[table].get(row["id"])
        if old == row:
            return False
        for n, f in IDX[table].items():
            if old: self.ix[table][n][f(old)].pop(old["id"], None)
            self.ix[table][n][f(row)][row["id"]] = row
        self.rows[table][row["id"]] = row
        return True

    def get(self, table, name, key):
        return self.ix[table][name].get(key, {}).values()

class ScanStore(Store):
    """Baseline: same logic, no indexes. Every lookup rescans its whole table."""
    def put(self, table, row):
        old = self.rows[table].get(row["id"]); self.rows[table][row["id"]] = row
        return old != row
    def get(self, table, name, key):
        f = IDX[table][name]
        return [r for r in self.rows[table].values() if f(r) == key]

def load(folder, cls=Store):
    s = cls()
    for t in IDX:
        with (Path(folder) / (t + ".jsonl")).open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    s.put(t, json.loads(line))
    return s

def active(r, t):   # start inclusive, end exclusive
    return T(r["start"]) <= t and (r["end"] is None or t < T(r["end"]))

def owner_at(s, org, email, t):
    """Alias rows holding this address at time t. Exactly one row, or the address is unusable."""
    return [r for r in s.get("aliases", "email", (org, email.lower())) if active(r, t)]

def answer(q, s, why=None):
    note = lambda m: why is not None and why.append(m)
    org, t = q["org"], T(q["at"])
    out = {"identity": None, "passage": None, "decision": None, "note": None}

    # 1 identity
    rows = owner_at(s, org, q["login"], t)
    staff = next(iter(s.get("staff", "k", (org, rows[0]["staff"]))), None) if len(rows) == 1 else None
    if not staff or not staff["active"]:
        note(f"login {q['login']}: {len(rows)} active alias row(s) -> no identity")
        return out
    me = staff["staff"]
    out["identity"] = {"staff": me, "alias": rows[0]["id"]}

    # 2 passage: only mail sent to an address this person held *when it was sent*
    best = None
    for email in sorted({a["email"].lower() for a in s.get("aliases", "staff", (org, me))}):
        for m in s.get("mail", "to", (org, email)):
            if m["sender"].lower() != SENDER:
                note(f"rejected {m['id']}: sender {m['sender']}") if T(m["sent"]) <= t else 0
                continue
            ts, tr = T(m["sent"]), T(m["received"])
            if ts > t or tr > t:
                continue
            hit = PASS.match(m["body"].split("\n")[0])
            if not hit:
                note(f"rejected {m['id']}: first line is not a pass for {DAY}")
                continue
            own = owner_at(s, org, m["to"], ts)
            if len(own) != 1 or own[0]["staff"] != me:
                note(f"rejected {m['id']}: address not uniquely mine at send time")
                continue
            key = (int(hit.group(1)), ts)
            if best is None or key > best[0]:
                best = (key, m, own[0], hit.group(2))
    if not best:
        return out
    _, m, alias, trip = best
    out["passage"] = {"mail": m["id"], "alias": alias["id"], "trip": trip}
    if not trip:
        return out

    # 3 decision: sheet and marshal ranked independently, gate only if they agree
    def pick(kind, status):
        c = []
        for r in s.get("dispatch", "trip", (org, trip, DAY, kind)):
            bad = (f"status {r['status']}" if r["status"] != status else "posted after the question" if T(r["at"]) > t
                   else "access ended" if r["access_ends"] is not None and t >= T(r["access_ends"]) else None)
            note(f"rejected {r['id']} {kind} rev {r['revision']} gate {r['gate']}: {bad}") if bad else c.append(r)
        return max(c, key=lambda r: (r["revision"], T(r["at"])), default=None)
    sheet, marsh = pick("sheet", "approved"), pick("marshal", "confirmed")
    agree = sheet and marsh and sheet["gate"] == marsh["gate"]
    out["decision"] = {"route": sheet["route"] if sheet else None, "gate": sheet["gate"] if agree else None,
                       "sheet": sheet["id"] if sheet else None, "marshal": marsh["id"] if marsh else None}

    # 4 note: newest note that has started and is not yet forgotten
    mine = list(s.get("notes", "owner", (org, me)))
    ok = [n for n in mine if T(n["start"]) <= t and (n["forgot"] is None or t < T(n["forgot"]))]
    for n in mine:
        if n not in ok: note(f"withheld note {n['id']}: not started or forgotten (text kept out)")
    n = max(ok, key=lambda n: (T(n["start"]), n["id"]), default=None)
    out["note"] = {"source": n["id"], "text": n["text"]} if n else None
    return out

def peak_mib():
    try:
        if sys.platform == "win32":
            import ctypes, ctypes.wintypes as w
            names = ("PeakWorkingSetSize WorkingSetSize QuotaPeakPagedPoolUsage QuotaPagedPoolUsage "
                     "QuotaPeakNonPagedPoolUsage QuotaNonPagedPoolUsage PagefileUsage PeakPagefileUsage").split()
            class C(ctypes.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD)] + [(n, ctypes.c_size_t) for n in names]
            c = C(); c.cb = ctypes.sizeof(c)
            k, p = ctypes.windll.kernel32, ctypes.windll.psapi
            k.GetCurrentProcess.restype = ctypes.c_void_p
            p.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(C), w.DWORD]
            p.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
            return c.PeakWorkingSetSize / 2**20
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / (2**20 if sys.platform == "darwin" else 1024)
    except Exception:
        return float("nan")

def questions(folder):
    with (Path(folder) / "questions.jsonl").open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--why"); cli.add_argument("--demo", action="store_true")
    cli.add_argument("--baseline", action="store_true", help="no indexes: rescan tables for every lookup")
    cli.add_argument("--limit", type=int, help="answer only the first N questions (baseline sampling)")
    cli.add_argument("--out", type=Path, help="write JSON Lines here as UTF-8 (avoids PowerShell's UTF-16 redirect)")
    cli.add_argument("--stats", action="store_true", help="print total seconds and peak MiB to stderr")
    a = cli.parse_args()
    s, qs = load(a.folder, ScanStore if a.baseline else Store), questions(a.folder)
    if a.limit: qs = qs[:a.limit]
    if a.why:
        q = next(x for x in qs if x["id"] == a.why); why = []
        print(json.dumps(q), json.dumps(answer(q, s, why), indent=1), *why[:12], sep="\n")
    elif a.demo:
        import demo; demo.run(s, qs)
    else:
        if a.out: a.out.parent.mkdir(parents=True, exist_ok=True)
        f = a.out.open("w", encoding="utf-8", newline="\n") if a.out else sys.stdout
        for q in qs:
            print(json.dumps(dict(answer(q, s), q=q["id"]), allow_nan=False), file=f)
        if a.out: f.close()
    if a.stats:
        print(f"{'baseline' if a.baseline else 'entry'} questions={len(qs)} seconds={time.perf_counter()-T0:.2f} peak_mib={peak_mib():.1f}", file=sys.stderr)

if __name__ == "__main__":
    main()
