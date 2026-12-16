"""Đối chiếu số liệu gộp với 9 tệp samples.csv lưu trên máy thực nghiệm."""
import csv
from pathlib import Path
from statistics import median
from math import ceil, isfinite

HERE = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def stats(values):
    ordered = sorted(values)
    return median(ordered), ordered[ceil(0.95 * len(ordered)) - 1]


def main():
    data = {key: [] for key in "ABC"}
    seen = set()
    runs = read(HERE / "tung_dot.csv")
    if len({r["run"] for r in runs}) != 9 or len(runs) != 9:
        raise ValueError("Cần 9 lượt chạy riêng biệt.")
    for run in runs:
        key = run["config"]
        seen.add((run["round"], key))
        source = Path("benchmark/results") / run["run"] / "samples.csv"
        records = [r for r in read(source) if r["phase"] == "measured"]
        if len(records) != 30 or any(r["status"] != "ok" for r in records):
            raise ValueError(f"Không đủ 30 mẫu hợp lệ trong {source}")
        values = [float(r["ms"]) for r in records]
        if not all(isfinite(v) and v >= 0 for v in values):
            raise ValueError(f"Thời gian không hợp lệ trong {source}")
        med, p95 = stats(values)
        if abs(med-float(run["median_ms"])) > 1e-9 or abs(p95-float(run["p95_ms"])) > 1e-9:
            raise ValueError(f"Số liệu từng đợt không khớp trong {source}")
        data[key].extend(values)
    if seen != {(i, k) for i in "123" for k in "ABC"}:
        raise ValueError("Thiếu đợt hoặc cấu hình.")
    totals = read(HERE / "tong_hop.csv")
    if sorted(r["config"] for r in totals) != list("ABC"):
        raise ValueError("Bảng gộp phải có đủ A, B, C.")
    for row in totals:
        key = row["config"]
        med, p95 = stats(data[key])
        if (int(row["n"]) != len(data[key]) or f"{med:.6f}" != row["median_ms"]
                or f"{p95:.6f}" != row["p95_ms"]):
            raise ValueError(f"Số liệu gộp của {key} không khớp.")
        print(f"PASS {key}  n={len(data[key])}  median={med:.6f} ms  p95={p95:.6f} ms")
    print("PASS 270 mẫu thuộc 3 đợt, 3 cấu hình.")


if __name__ == "__main__":
    main()
