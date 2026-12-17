"""Đo HTTP feed với tài khoản đã có bạn bè và bài viết trên cụm cần đo."""

import argparse
import json
from math import ceil
from statistics import median
from time import perf_counter
from urllib.request import urlopen


def measure(url, user_id):
    samples = []
    for i in range(35):
        start = perf_counter()
        with urlopen(f"{url.rstrip('/')}/users/{user_id}/feed", timeout=10) as response:
            rows = json.load(response)
        elapsed_ms = (perf_counter() - start) * 1000
        if not rows:
            raise ValueError("Feed rỗng. Chọn user có bạn bè đã đăng bài.")
        if i >= 5:
            samples.append(elapsed_ms)
    p95 = sorted(samples)[ceil(0.95 * len(samples)) - 1]
    return {"runs": len(samples), "medianMs": round(median(samples), 3), "p95Ms": round(p95, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--user-id", required=True, type=int)
    args = parser.parse_args()
    print(json.dumps(measure(args.url, args.user_id)))


if __name__ == "__main__":
    main()
