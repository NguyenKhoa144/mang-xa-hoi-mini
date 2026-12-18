"""Kiểm tra máy chủ Nhịp Cầu đang chạy bằng GET, không sửa dữ liệu."""
import argparse
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen


def check(base, uid, require_sync):
    def read(path, *, raw=False):
        with urlopen(base.rstrip("/") + path, timeout=20) as response:
            return response.read() if raw else json.load(response)

    if "Nhịp Cầu" not in read("/", raw=True).decode("utf-8"):
        raise ValueError("Trang chủ chưa phải Nhịp Cầu")
    for path in ("/ui/main.js", "/ui/main.css", "/ui/river.svg", "/docs"):
        if not read(path, raw=True):
            raise ValueError(f"{path} không có nội dung")

    paths = read("/openapi.json")["paths"]
    for route, methods in {
        "/users/{user_id}": ("get", "post", "patch", "delete"),
        "/posts": ("post",),
        "/posts/{post_id}/comments": ("get", "post"),
        "/users/{user_id}/friends/{other_id}": ("put",),
        "/users/{user_id}/path/{other_id}": ("get",),
        "/graph/most-friends": ("get",),
    }.items():
        if not set(methods).issubset(paths.get(route, {})):
            raise ValueError(f"Thiếu phương thức tại {route}")
    print("PASS Trang chủ, tài nguyên, Swagger và các phương thức đọc/ghi")

    status = read("/sync/status")["status"]
    print(f"Đồng bộ trong FastAPI: {status}")
    if require_sync and status != "watching":
        raise ValueError("Chưa theo dõi Change Stream. Kiểm tra terminal rồi thử lại.")

    user = f"/users/{uid}"
    if read(user)["userId"] != uid:
        raise ValueError("ID trong hồ sơ trả về không khớp")
    feed = read(user + "/feed?limit=20")
    suggestions = read(user + "/suggestions?limit=20")
    for rows in (feed, suggestions, read(user + "/posts?limit=1"),
                 read(user + "/friends?limit=5"), read("/graph/most-friends?limit=5")):
        if not isinstance(rows, list):
            raise ValueError("API TV2 phải trả về danh sách")
    for name in ("feed", "suggestions"):
        if not isinstance(read(f"/{name}/{uid}?limit=5")["items"], list):
            raise ValueError(f"API {name} thiếu danh sách items")
    if feed:
        key = quote(str(feed[0]["postId"]), safe="")
        comments = read(f"/posts/{key}/comments?limit=5")
        if not isinstance(comments, list) or any(str(row["postId"]) != str(feed[0]["postId"]) for row in comments):
            raise ValueError("Bình luận không khớp mã bài viết")
        print(f"PASS Đọc bình luận của bài {key}")
    else:
        print("Bỏ qua kiểm tra bình luận vì bảng tin rỗng")
    print(f"PASS userId={uid} feed={len(feed)} suggestions={len(suggestions)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--uid", type=int, default=1)
    parser.add_argument("--require-sync", action="store_true")
    args = parser.parse_args()
    try:
        check(args.url, args.uid, args.require_sync)
    except HTTPError as exc:
        raise SystemExit(f"LỖI HTTP {exc.code} tại {exc.url}. Kiểm tra ID, dữ liệu và terminal FastAPI.")
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"LỖI {exc}")
