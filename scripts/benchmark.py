"""Measure the same two catalog files in fresh processes on both platforms."""
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from importlib.metadata import distribution, version
from pathlib import Path

HERE = Path(__file__).resolve().parent


def commands(binary):
    if os.name == "nt":
        git = Path(shutil.which("git")).parents[1]
        os.environ["PATH"] = str(git / "usr/bin") + os.pathsep + os.environ["PATH"]
    # Measure the native CLI itself, not its Python launcher.
    duck = max((Path(f.locate()) for f in distribution("duckdb-cli").files
                if f.name in ("duckdb", "duckdb.exe")), key=lambda p: p.stat().st_size)
    return {
        "bloodxl": [binary, "diff", "left.csv", "right.csv", "--key", "sku",
                    "--out", "report.jsonl", "--json"],
        "python": [sys.executable, HERE / "rivals.py", "python"],
        "pandas": [sys.executable, HERE / "rivals.py", "pandas"],
        "node": [subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip(), "--max-old-space-size=6144", HERE / "map.cjs"],
        "duckdb": [duck, "-batch", ":memory:", "-c", (HERE / "join.sql").read_text()],
        "diff": [shutil.which("diff"), "-u", "left.csv", "right.csv"],
        "awk": [shutil.which("awk"), "-f", HERE / "merge.awk", "left.csv"],
    }


def fixture(binary, n):
    subprocess.run([binary, "gen-fixture", "--rows", str(n), "--out-dir", ".", "--json"],
                   check=True)
    change = 8_400_003 if n >= 8_400_003 else n * 84 // 100
    old, new = f"{n:08}", f"{n+1:08}"
    with open("right.csv", "r+b") as f:
        f.seek(-212, 2)
        assert f.read(9) == (old + ",").encode()
        f.seek(-212, 2)
        f.write(new.encode())
    return change, [f"added {new}", f"changed {change:08}", f"removed {old}"]


def verify(name, out, expected, change, n):
    if name == "bloodxl":
        lines = Path("report.jsonl").read_text().splitlines()
        *events, trailer = map(json.loads, lines)
        assert trailer["complete"] and trailer["sorted_verified"]
        assert trailer["counts"] == json.loads(out)["counts"] == dict(
            left_total=n, right_total=n, unchanged=n-2, added=1, removed=1, changed=1, diff_total=3)
        assert events[0]["changes"] == [dict(column=4, name="price", old="19.99", new="199.99")]
        assert events[0]["left_row"] == events[0]["right_row"] == change
        assert events[0]["left_byte_offset"] == events[0]["right_byte_offset"] == 62 + (change-1)*212
        found = [e["kind"] + " " + e["key"] for e in events]
    elif name == "diff":
        edits = [line[:9] for line in out.decode().splitlines()
                 if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
        assert sorted(edits) == sorted([f"-{change:08}", f"+{change:08}", f"-{n:08}", f"+{n+1:08}"])
        return
    else:
        found = (Path("join.txt").read_text() if name == "duckdb" else out.decode()).splitlines()
    assert sorted(found) == expected, (name, found[:10], expected)


def workload(measure, cmds, n):
    change, expected = fixture(cmds["bloodxl"][0], n)
    paths = [Path("left.csv"), Path("right.csv")]
    total = sum(p.stat().st_size for p in paths)
    hashes = {}
    for path in paths:
        with path.open("rb") as f:
            hashes[path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    results = {}
    sample = None
    for name, cmd in cmds.items():
        trials = []
        print(n, name, flush=True)
        for _ in range(3 if n == 1_000_000 else 1):
            Path("report.jsonl").unlink(missing_ok=True)
            Path("join.txt").unlink(missing_ok=True)
            rc, seconds, rss, out, err = measure(cmd)
            assert rss > 0
            trial = dict(wall_s=seconds, peak_rss_mib=rss, exit_code=rc)
            trials.append(trial)
            if rc != int(name in ("bloodxl", "diff")):
                reason = err.decode(errors="replace")
                if name == "bloodxl" or not any(s in reason.lower() for s in
                        ("memoryerror", "out of memory", "cannot allocate memory",
                         "memory exhausted", "bad_alloc", "unable to allocate")):
                    raise RuntimeError((name, rc, reason[-2000:], out[:500]))
                trial["oom"] = reason[:1500]
                break
            verify(name, out, expected, change, n)
            if name == "bloodxl":
                sample = dict(exit_code=rc, stdout=json.loads(out),
                              jsonl=Path("report.jsonl").read_text().splitlines())
        ok = "oom" not in trials[-1]
        wall = statistics.median(t["wall_s"] for t in trials)
        peak = statistics.median(t["peak_rss_mib"] for t in trials)
        result = dict(status="ok" if ok else "oom", correctness_verified=ok, trials=trials,
                      wall_ms=wall*1000, wall_s=wall, peak_rss_mib=peak,
                      binary_size_kib=Path(cmd[0]).stat().st_size/1024,
                      rows_per_sec=round(n/wall) if ok else None,
                      throughput_mb_s=total/1e6/wall if ok else None)
        results[name] = result
        base = results["bloodxl"]
        result.update(speedup_x=wall/base["wall_s"] if ok else None,
                      rss_ratio_x=peak/base["peak_rss_mib"])
        print(json.dumps(result), flush=True)
    return dict(rows=n, combined_bytes=total, sha256=hashes, expected=expected, tools=results), sample


def main(measure):
    binary, target = map(lambda x: Path(x).resolve(), sys.argv[1:3])
    cmds = commands(binary)
    data = dict(commit=os.getenv("GITHUB_SHA"), run_id=os.getenv("GITHUB_RUN_ID"),
                system=platform.system(), cpu_count=os.cpu_count(), python=platform.python_version(),
                pandas=version("pandas"), duckdb=version("duckdb-cli"),
                node=subprocess.check_output([cmds["node"][0], "-v"], text=True).strip(),
                binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                workloads={}, semantics={
                    "bloodxl": "keyed per-cell JSONL with row, line, byte offsets and summary",
                    "python": "csv.reader + dict, keyed whole row",
                    "pandas": "read_csv + outer merge, keyed whole row",
                    "duckdb": "CLI full outer join, keyed whole row, 3 GB buffer budget",
                    "node": "stream + Map, raw lines keyed on unquoted first field",
                    "awk": "sorted raw line merge keyed on unquoted first field",
                    "diff": "GNU diff -u, line-only, no key or column semantics"})
    for n in (list(map(int, sys.argv[3:])) or [1_000_000, 10_000_000]):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as work:
            try:
                os.chdir(work)
                key = f"{n//1_000_000}m" if n % 1_000_000 == 0 else str(n)
                data["workloads"][key], data["sample_test_case"] = workload(measure, cmds, n)
            finally:
                os.chdir(previous)
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
