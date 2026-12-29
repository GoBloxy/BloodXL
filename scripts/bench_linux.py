#!/usr/bin/env python3
"""Fair, reproducible Linux benchmark suite for BloodXL."""
import csv
import json
import os
import platform
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def run_timed(cmd, timeout_s=300):
    """Run cmd under /usr/bin/time -v and return exact metrics."""
    time_file = tempfile.NamedTemporaryFile(delete=False, suffix=".time")
    time_path = time_file.name
    time_file.close()
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            ["/usr/bin/time", "-v", "-o", time_path, *cmd],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        elapsed_s = time.perf_counter() - t0
        time_text = Path(time_path).read_text(encoding="utf-8", errors="replace")
        rss_kb = 0
        user_s = 0.0
        sys_s = 0.0
        for line in time_text.splitlines():
            if "Maximum resident set size (kbytes):" in line:
                rss_kb = int(line.split(":")[-1].strip())
            elif "User time (seconds):" in line:
                user_s = float(line.split(":")[-1].strip())
            elif "System time (seconds):" in line:
                sys_s = float(line.split(":")[-1].strip())
        return {
            "ok": True,
            "exit_code": proc.returncode,
            "wall_s": round(elapsed_s, 4),
            "user_s": round(user_s, 3),
            "sys_s": round(sys_s, 3),
            "peak_rss_kb": rss_kb,
            "peak_rss_mib": round(rss_kb / 1024.0, 2),
            "stdout_tail": proc.stdout[-1000:],
            "stderr_tail": proc.stderr[-1000:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout after {timeout_s}s"}
    finally:
        Path(time_path).unlink(missing_ok=True)


def write_python_streaming_script(path: Path):
    path.write_text(
        '''import csv, sys
left_p, right_p, key_name = sys.argv[1], sys.argv[2], sys.argv[3]
with open(left_p, "r", newline="", encoding="utf-8") as fl, open(right_p, "r", newline="", encoding="utf-8") as fr:
    rl = csv.reader(fl)
    rr = csv.reader(fr)
    hl = next(rl)
    hr = next(rr)
    if hl != hr:
        sys.exit(2)
    kx = hl.index(key_name)
    lk = prev_l = prev_r = None
    lr = rr_row = None
    changed = added = removed = unchanged = 0
    def next_row(it, prev):
        try:
            row = next(it)
        except StopIteration:
            return None, prev
        k = row[kx]
        if prev is not None and k <= prev:
            sys.exit(2)
        return row, k
    lr, prev_l = next_row(rl, prev_l)
    rr_row, prev_r = next_row(rr, prev_r)
    while lr is not None or rr_row is not None:
        if lr is not None and (rr_row is None or lr[kx] < rr_row[kx]):
            removed += 1
            lr, prev_l = next_row(rl, prev_l)
        elif rr_row is not None and (lr is None or rr_row[kx] < lr[kx]):
            added += 1
            rr_row, prev_r = next_row(rr, prev_r)
        else:
            if lr == rr_row:
                unchanged += 1
            else:
                changed += 1
            lr, prev_l = next_row(rl, prev_l)
            rr_row, prev_r = next_row(rr, prev_r)
print(f"unchanged={unchanged} changed={changed} added={added} removed={removed}")
sys.exit(0 if changed == 0 and added == 0 and removed == 0 else 1)
''',
        encoding="utf-8",
    )


def write_python_dict_script(path: Path):
    path.write_text(
        '''import csv, sys
left_p, right_p, key_name = sys.argv[1], sys.argv[2], sys.argv[3]
with open(left_p, "r", newline="", encoding="utf-8") as fl:
    rl = csv.reader(fl)
    hl = next(rl)
    kx = hl.index(key_name)
    left_map = {row[kx]: row for row in rl}
with open(right_p, "r", newline="", encoding="utf-8") as fr:
    rr = csv.reader(fr)
    hr = next(rr)
    right_map = {row[kx]: row for row in rr}
changed = added = removed = unchanged = 0
for k, lv in left_map.items():
    rv = right_map.get(k)
    if rv is None:
        removed += 1
    elif lv == rv:
        unchanged += 1
    else:
        changed += 1
for k in right_map:
    if k not in left_map:
        added += 1
print(f"unchanged={unchanged} changed={changed} added={added} removed={removed}")
sys.exit(0 if changed == 0 and added == 0 and removed == 0 else 1)
''',
        encoding="utf-8",
    )


def host_info(bin_path: Path):
    cpu_model = platform.processor()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    mem_gb = 0.0
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem_gb = round(int(line.split()[1]) / (1024 * 1024), 1)
                break
    except OSError:
        pass
    glibc = "unknown"
    try:
        out = subprocess.check_output(["ldd", "--version"], text=True, stderr=subprocess.STDOUT)
        glibc = out.splitlines()[0].strip()
    except Exception:
        pass
    raw_size = bin_path.stat().st_size
    stripped_size = raw_size
    stripped_copy = bin_path.parent / (bin_path.name + ".tmp-strip")
    if shutil.which("strip"):
        try:
            shutil.copy2(bin_path, stripped_copy)
            subprocess.run(["strip", str(stripped_copy)], check=True)
            stripped_size = stripped_copy.stat().st_size
        finally:
            stripped_copy.unlink(missing_ok=True)
    return {
        "os": "linux",
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu_model": cpu_model,
        "cpu_count": os.cpu_count(),
        "ram_gib": mem_gb,
        "glibc": glibc,
        "python": platform.python_version(),
        "bloodxl_binary_bytes": raw_size,
        "bloodxl_stripped_bytes": stripped_size,
        "excel_sheet_row_limit": 1_048_576,
    }


def add_throughput(entry, rows, combined_bytes):
    if entry.get("ok") and entry.get("wall_s", 0) > 0:
        entry["rows_per_sec"] = round(rows / entry["wall_s"])
        entry["mib_per_sec_combined"] = round((combined_bytes / (1024 * 1024)) / entry["wall_s"], 1)
    return entry


def main():
    bin_path = Path(sys.argv[1]).resolve()
    out_json = Path(sys.argv[2]).resolve()
    work_root = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / "bloodxl-bench"
    work_root.mkdir(parents=True, exist_ok=True)
    py_stream = work_root / "py_stream.py"
    py_dict = work_root / "py_dict.py"
    write_python_streaming_script(py_stream)
    write_python_dict_script(py_dict)

    results = {
        "schema_version": 1,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": host_info(bin_path),
        "workloads": {},
    }

    try:
        # 1M-row workload (all comparators including Python in-memory dict)
        dir_1m = work_root / "fx-1m"
        gen_1m = run_timed([str(bin_path), "gen-fixture", "--rows", "1000000", "--out-dir", str(dir_1m), "--json"])
        l1 = dir_1m / "left.csv"
        r1 = dir_1m / "right.csv"
        bytes_1m = l1.stat().st_size + r1.stat().st_size
        rep_1m = work_root / "report-1m.jsonl"
        results["workloads"]["1m"] = {
            "rows": 1_000_000,
            "left_bytes": l1.stat().st_size,
            "right_bytes": r1.stat().st_size,
            "combined_bytes": bytes_1m,
            "fixture_gen": gen_1m,
            "bloodxl": add_throughput(
                run_timed([str(bin_path), "diff", str(l1), str(r1), "--key", "sku", "--out", str(rep_1m), "--json"]),
                1_000_000, bytes_1m,
            ),
            "python_streaming": add_throughput(
                run_timed([sys.executable, str(py_stream), str(l1), str(r1), "sku"]),
                1_000_000, bytes_1m,
            ),
            "python_dict": add_throughput(
                run_timed([sys.executable, str(py_dict), str(l1), str(r1), "sku"]),
                1_000_000, bytes_1m,
            ),
            "gnu_diff_bytes": add_throughput(
                run_timed(["diff", "-q", str(l1), str(r1)]),
                1_000_000, bytes_1m,
            ),
            "awk_line_cmp": add_throughput(
                run_timed([
                    "bash", "-c",
                    f'paste -d"|" "{l1}" "{r1}" | awk \'BEGIN{{c=0;FS="|"}} $1!=$2{{c++}} END{{exit (c>0?1:0)}}\'',
                ]),
                1_000_000, bytes_1m,
            ),
        }
        shutil.rmtree(dir_1m, ignore_errors=True)
        rep_1m.unlink(missing_ok=True)

        # 10M-row (~2.1 GB x 2) launch workload
        dir_10m = work_root / "fx-10m"
        gen_10m = run_timed([str(bin_path), "gen-fixture", "--rows", "10000000", "--out-dir", str(dir_10m), "--json"], timeout_s=600)
        l10 = dir_10m / "left.csv"
        r10 = dir_10m / "right.csv"
        bytes_10m = l10.stat().st_size + r10.stat().st_size
        rep_10m = work_root / "report-10m.jsonl"

        bx_run1 = add_throughput(
            run_timed([str(bin_path), "diff", str(l10), str(r10), "--key", "sku", "--out", str(rep_10m), "--json"], timeout_s=300),
            10_000_000, bytes_10m,
        )
        bx_run1["report_bytes"] = rep_10m.stat().st_size if rep_10m.exists() else 0
        bx_run2 = add_throughput(
            run_timed([str(bin_path), "diff", str(l10), str(r10), "--key", "sku", "--out", str(rep_10m), "--json"], timeout_s=300),
            10_000_000, bytes_10m,
        )
        bx_run2["report_bytes"] = rep_10m.stat().st_size if rep_10m.exists() else 0

        # Negative proof: duplicate key near EOF (row 99,999 of 100,000) must exit 2 and delete partial report.
        dir_dup = work_root / "fx-dup"
        subprocess.run([str(bin_path), "gen-fixture", "--rows", "100000", "--out-dir", str(dir_dup), "--duplicate-at", "99999"], check=True)
        rep_dup = work_root / "report-dup.jsonl"
        dup_check = run_timed([str(bin_path), "diff", str(dir_dup / "left.csv"), str(dir_dup / "right.csv"), "--key", "sku", "--out", str(rep_dup), "--json"])
        dup_check["partial_report_removed"] = not rep_dup.exists()
        shutil.rmtree(dir_dup, ignore_errors=True)

        results["workloads"]["10m"] = {
            "rows": 10_000_000,
            "left_bytes": l10.stat().st_size,
            "right_bytes": r10.stat().st_size,
            "combined_bytes": bytes_10m,
            "fixture_gen": gen_10m,
            "bloodxl": bx_run1,
            "bloodxl_warm_repeat": bx_run2,
            "python_streaming": add_throughput(
                run_timed([sys.executable, str(py_stream), str(l10), str(r10), "sku"], timeout_s=300),
                10_000_000, bytes_10m,
            ),
            "python_dict": {
                "ok": False,
                "skipped_reason": "Skipped on 10M rows to avoid OOM on CI runner (measured on 1M rows instead)",
            },
            "gnu_diff_bytes": add_throughput(
                run_timed(["diff", "-q", str(l10), str(r10)], timeout_s=300),
                10_000_000, bytes_10m,
            ),
            "duplicate_eof_check": dup_check,
        }
        shutil.rmtree(dir_10m, ignore_errors=True)
        rep_10m.unlink(missing_ok=True)
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    out_json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
