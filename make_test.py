"""Run from the Mira folder: python make_test.py
Builds test copies of both sizes (no checks.jsonl, rows shuffled, one dispatch
row delivered twice) and verifies the answers do not change."""
import random, shutil, subprocess, sys
from pathlib import Path

random.seed(1)
Path("output").mkdir(exist_ok=True)


def run(folder, out):
    subprocess.run([sys.executable, "shuttle.py", str(folder), "--out", str(out)], check=True)
    return sorted(out.read_text(encoding="utf-8").splitlines())


for size in ("1000", "10000"):
    src = Path("data") / size / "shuttle"
    dst = Path("data") / "test" / size / "shuttle"
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("checks.jsonl"))
    for f in dst.glob("*.jsonl"):
        if f.name == "questions.jsonl":
            continue
        rows = f.read_text(encoding="utf-8").splitlines()
        if f.name == "dispatch.jsonl":
            rows.append(rows[0])
        random.shuffle(rows)
        f.write_text("\n".join(rows) + "\n", encoding="utf-8")
    same = run(src, Path(f"output/orig_{size}.jsonl")) == run(dst, Path(f"output/test_{size}.jsonl"))
    print(size, "PASS" if same else "FAIL: answers changed")