#!/usr/bin/env python3
"""Fair, reproducible Windows benchmark suite for BloodXL using Win32 PeakWorkingSetSize."""
import ctypes
from ctypes import wintypes
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


GetProcessMemoryInfo = ctypes.windll.psapi.GetProcessMemoryInfo
GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
GetProcessMemoryInfo.restype = wintypes.BOOL


def run_timed_win(cmd, timeout_s=300):
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    peak_ws = 0
    peak_commit = 0
    handle = int(proc._handle)
    pmc = PROCESS_MEMORY_COUNTERS_EX()
    pmc.cb = ctypes.sizeof(pmc)
    try:
        while proc.poll() is None:
            if GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                peak_ws = max(peak_ws, pmc.PeakWorkingSetSize)
                peak_commit = max(peak_commit, pmc.PeakPagefileUsage)
            if time.perf_counter() - t0 > timeout_s:
                proc.kill()
                return {"ok": False, "error": f"timeout after {timeout_s}s"}
            time.sleep(0.01)
        if GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            peak_ws = max(peak_ws, pmc.PeakWorkingSetSize)
            peak_commit = max(peak_commit, pmc.PeakPagefileUsage)
        out, err = proc.communicate()
        wall_s = time.perf_counter() - t0
        return {
            "ok": True,
            "exit_code": proc.returncode,
            "wall_s": round(wall_s, 4),
            "peak_rss_kb": peak_ws // 1024,
            "peak_rss_mib": round(peak_ws / (1024 * 1024), 2),
            "peak_commit_mib": round(peak_commit / (1024 * 1024), 2),
            "stdout_tail": out[-1000:],
            "stderr_tail": err[-1000:],
        }
    finally:
        if proc.poll() is None:
            proc.kill()


def add_throughput(entry, rows, combined_bytes):
    if entry.get("ok") and entry.get("wall_s", 0) > 0:
        entry["rows_per_sec"] = round(rows / entry["wall_s"])
        entry["mib_per_sec_combined"] = round((combined_bytes / (1024 * 1024)) / entry["wall_s"], 1)
    return entry


def main():
    bin_path = Path(sys.argv[1]).resolve()
    out_json = Path(sys.argv[2]).resolve()
    work_root = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / "bloodxl-bench-win"
    work_root.mkdir(parents=True, exist_ok=True)
    results = {
        "schema_version": 1,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {
            "os": "windows",
            "version": platform.version(),
            "arch": platform.machine(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "bloodxl_binary_bytes": bin_path.stat().st_size,
            "excel_sheet_row_limit": 1_048_576,
        },
        "workloads": {},
    }
    try:
        dir_1m = work_root / "fx-1m"
        gen_1m = run_timed_win([str(bin_path), "gen-fixture", "--rows", "1000000", "--out-dir", str(dir_1m), "--json"])
        l1 = dir_1m / "left.csv"
        r1 = dir_1m / "right.csv"
        b1 = l1.stat().st_size + r1.stat().st_size
        rep1 = work_root / "report-1m.jsonl"
        py_stream = work_root / "py_stream.py"
        py_stream.write_text(
            '''import csv, sys
with open(sys.argv[1], "r", newline="", encoding="utf-8") as fl, open(sys.argv[2], "r", newline="", encoding="utf-8") as fr:
    rl, rr = csv.reader(fl), csv.reader(fr)
    hl, hr = next(rl), next(rr)
    kx = hl.index(sys.argv[3])
    changed = added = removed = unchanged = 0
    lr = next(rl, None)
    rr_r = next(rr, None)
    while lr is not None or rr_r is not None:
        if lr is not None and (rr_r is None or lr[kx] < rr_r[kx]):
            removed += 1; lr = next(rl, None)
        elif rr_r is not None and (lr is None or rr_r[kx] < lr[kx]):
            added += 1; rr_r = next(rr, None)
        else:
            if lr == rr_r: unchanged += 1
            else: changed += 1
            lr = next(rl, None); rr_r = next(rr, None)
sys.exit(0 if changed == 0 and added == 0 and removed == 0 else 1)
''',
            encoding="utf-8",
        )
        results["workloads"]["1m"] = {
            "rows": 1_000_000,
            "left_bytes": l1.stat().st_size,
            "right_bytes": r1.stat().st_size,
            "combined_bytes": b1,
            "fixture_gen": gen_1m,
            "bloodxl": add_throughput(
                run_timed_win([str(bin_path), "diff", str(l1), str(r1), "--key", "sku", "--out", str(rep1), "--json"]),
                1_000_000, b1,
            ),
            "python_streaming": add_throughput(
                run_timed_win([sys.executable, str(py_stream), str(l1), str(r1), "sku"]),
                1_000_000, b1,
            ),
        }
        shutil.rmtree(dir_1m, ignore_errors=True)
        rep1.unlink(missing_ok=True)

        dir_10m = work_root / "fx-10m"
        gen_10m = run_timed_win([str(bin_path), "gen-fixture", "--rows", "10000000", "--out-dir", str(dir_10m), "--json"], timeout_s=600)
        l10 = dir_10m / "left.csv"
        r10 = dir_10m / "right.csv"
        b10 = l10.stat().st_size + r10.stat().st_size
        rep10 = work_root / "report-10m.jsonl"
        bx1 = add_throughput(
            run_timed_win([str(bin_path), "diff", str(l10), str(r10), "--key", "sku", "--out", str(rep10), "--json"], timeout_s=300),
            10_000_000, b10,
        )
        bx1["report_bytes"] = rep10.stat().st_size if rep10.exists() else 0
        results["workloads"]["10m"] = {
            "rows": 10_000_000,
            "left_bytes": l10.stat().st_size,
            "right_bytes": r10.stat().st_size,
            "combined_bytes": b10,
            "fixture_gen": gen_10m,
            "bloodxl": bx1,
        }
        shutil.rmtree(dir_10m, ignore_errors=True)
        rep10.unlink(missing_ok=True)
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    out_json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
