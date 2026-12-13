import subprocess, sys, os

py = sys.executable
os.makedirs("output/practice", exist_ok=True)
log = open("output/results.txt", "w", encoding="utf-8")
demo = open("output/demo.txt", "w", encoding="utf-8")

def run(cmd):
    return subprocess.run([py, *cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")

def say(s):
    print(s, flush=True); log.write(s + "\n"); log.flush()

for track in ("people", "memory", "context", "rush"):
    for size in ("1000", "10000"):
        for impl in (("entry",) if track == "rush" else ("baseline", "entry")):
            tag = "_baseline" if impl == "baseline" else ""
            out = f"output/practice/{track}_{size}{tag}.jsonl"
            cmd = ["practice.py", track, f"practice/data/{size}", "--out", out,
                   "--impl", impl, "--stats", "--sample", "300"]
            if track != "rush": cmd.append("--p95")
            if size == "1000" and impl == "entry": cmd.append("--demo")
            r = run(cmd)
            say(f"{track} {size} {impl}: " + r.stderr.strip().replace("\n", " | "))
            if r.stdout.strip():
                demo.write(f"===== {track} {size} =====\n{r.stdout}\n"); demo.flush()
            c = run(["practice/check.py", track, size, out])
            say("   check: " + (c.stdout.strip().splitlines() or ["(no output)"])[-1])

r = run(["practice.py", "rush", "practice/data/10000", "--out", "output/practice/changed.jsonl",
         "--workers", "20", "--stats"])
say("rush 10000 20 workers: " + r.stderr.strip().replace("\n", " | "))
c = run(["practice/check.py", "rush", "10000", "output/practice/changed.jsonl", "--workers", "20"])
say("   check: " + " | ".join(c.stdout.strip().splitlines()[-2:]))