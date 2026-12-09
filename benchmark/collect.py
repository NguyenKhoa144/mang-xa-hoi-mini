"""Merge successful runs and render a standalone, labelled latency chart."""
import argparse
import csv
from html import escape
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs="+", type=Path, help="folders printed by measure.py")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows = []
    for folder in args.runs:
        with (folder/"bench.csv").open() as handle:
            rows.extend(dict(row, run=folder.name) for row in csv.DictReader(handle))
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"bench.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    peak = max(float(row["p95_ms"]) for row in rows) or 1
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{90+len(rows)*42}" font-family="sans-serif">',
           '<rect width="100%" height="100%" fill="white"/><text x="16" y="26" font-size="18">Độ trễ truy vấn (ms)</text>',
           '<text x="16" y="49" font-size="13">Thanh xanh nhạt: p95 · thanh xanh đậm: trung vị. Số bên phải: trung vị / p95 (ms).</text>']
    for i,row in enumerate(rows):
        y = 78 + i*42
        label = escape(" / ".join(row[k] for k in ("case","config","dataset")))
        med, high = float(row["median_ms"]), float(row["p95_ms"])
        svg.extend([f'<text x="16" y="{y}" font-size="13">{label}</text>',
                    f'<rect x="300" y="{y-13}" width="{430*high/peak:.2f}" height="15" fill="#83c4cc"/>',
                    f'<rect x="300" y="{y-6}" width="{430*med/peak:.2f}" height="8" fill="#13566b"/>',
                    f'<text x="750" y="{y}" font-size="13">{med:.3f} / {high:.3f}</text>'])
    (args.out/"latency.svg").write_text("\n".join(svg+["</svg>"]),encoding="utf-8")


if __name__ == "__main__":
    main()
