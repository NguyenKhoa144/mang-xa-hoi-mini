"""Measure a reusable Python workload. Preserve every timed sample and failed run."""
import argparse
import csv
import importlib.util
import json
import math
from pathlib import Path
import platform
import statistics
import subprocess
import time
from datetime import datetime, timezone
from uuid import uuid4


def summary(samples):
    if not samples:
        raise ValueError("Chưa có mẫu")
    return statistics.median(samples), sorted(samples)[math.ceil(.95 * len(samples)) - 1]


def measure(operation, writer):
    samples = []
    for i in range(35):
        phase = "warmup" if i < 5 else "measured"
        start = time.perf_counter_ns()
        try:
            operation()
        except Exception as error:
            writer.writerow([phase, i + 1, "", type(error).__name__])
            raise
        elapsed = (time.perf_counter_ns() - start) / 1e6
        writer.writerow([phase, i + 1, elapsed, "ok"])
        if i >= 5:
            samples.append(elapsed)
    return summary(samples)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workload", required=True, type=Path)
    p.add_argument("--case", required=True)
    p.add_argument("--config", choices=["A", "B", "C"], required=True)
    p.add_argument("--dataset", required=True)
    p.add_argument("--note", default="")
    args = p.parse_args()
    spec = importlib.util.spec_from_file_location("tv3_workload", args.workload)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = Path(__file__).resolve().parents[1]
    folder = root / "benchmark/results" / uuid4().hex
    folder.mkdir(parents=True)
    print("Run:", folder, flush=True)
    rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
    status = subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=root, capture_output=True)
    meta = dict(tracked_changes=(bool(status.returncode) if rev.returncode == 0 else None), case=args.case, config=args.config, dataset=args.dataset,
                utc=datetime.now(timezone.utc).isoformat(), client=platform.node(),
                commit=rev.stdout.strip(), note=args.note)
    (folder/"context.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    with (folder/"samples.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["phase", "iteration", "ms", "status"])
        with module.open_case(args.case, args.config) as operation:
            median, p95 = measure(operation, writer)
    with (folder/"bench.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["case","config","dataset","n","median_ms","p95_ms"])
        writer.writerow([args.case,args.config,args.dataset,30,median,p95])
    print("median_ms", median, "p95_ms", p95)


if __name__ == "__main__":
    main()
