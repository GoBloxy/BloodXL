"""Run the shared catalog benchmark under GNU time."""
import os
import re
import subprocess
import time
from pathlib import Path


def measure(cmd):
    events = Path("/sys/fs/cgroup/memory.events")
    def kills():
        return dict(line.split() for line in events.read_text().splitlines()).get("oom_kill") if events.exists() else None
    before = kills()
    start = time.perf_counter()
    proc = subprocess.run(["/usr/bin/time", "-v", "-o", "time.txt", *cmd],
                          capture_output=True, env=dict(os.environ, LC_ALL="C"))
    elapsed = time.perf_counter() - start
    stats = Path("time.txt").read_text()
    peak = int(re.search(r"Maximum resident set size .*: (\d+)", stats)[1])
    if proc.returncode == 137 and before != kills():
        proc.stderr += b"out of memory: SIGKILL with cgroup oom_kill increment"
    return proc.returncode, elapsed, peak / 1024, proc.stdout, proc.stderr


if __name__ == "__main__":
    from benchmark import main
    main(measure)
