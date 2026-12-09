# Hướng dẫn cho Thuận (node2) và Đăng (node3) — ráp cụm 3 máy

Khoa (node1) chuẩn bị và gửi cho 2 bạn **2 file**: `cluster.env` và `keyfile`. Không đưa 2 file này lên GitHub.

## Trước buổi ráp (làm ở nhà, ~15 phút)

1. Cài Docker Desktop, cấp **>= 4 GB RAM** (Settings → Resources). Windows: dùng WSL2 (xem `docs/deploy-3-may.md`).
2. Clone repo và kéo sẵn image (đỡ chờ mạng lúc ráp):
   ```bash
   git clone https://github.com/NguyenKhoa144/mang-xa-hoi-mini.git && cd mang-xa-hoi-mini
   docker pull mongo:8.0
   ```
3. Thử chạy cả 3 node trên máy mình cho quen (giống Khoa đã làm):
   ```bash
   cp docker/cluster.env.example docker/cluster.env && bash scripts/cluster/gen-keyfile.sh
   bash scripts/cluster/up.sh 1 && bash scripts/cluster/up.sh 2 && bash scripts/cluster/up.sh 3
   bash scripts/cluster/init.sh && bash scripts/cluster/test.sh      # thấy "ĐẠT" là được
   for n in 1 2 3; do bash scripts/cluster/down.sh $n --volumes; done  # dọn sạch sau khi thử
   rm docker/cluster.env docker/secrets/keyfile                       # bỏ bản thử, dùng bản Khoa gửi
   ```

## Lúc ráp (cùng một wifi)

1. Gửi IP máy mình cho Khoa: macOS `ipconfig getifaddr en0`, Windows/WSL `ipconfig` (lấy IPv4 của Wi-Fi).
2. Nhận 2 file từ Khoa, chép vào repo: `docker/cluster.env` và `docker/secrets/keyfile`.
3. Thuận dùng số 2. Trên M3, Đăng chạy `bash scripts/cluster/preflight.sh 3`, so mã băm hai file với Khoa và xử lý các dòng FAIL. Thuận chạy lệnh tương ứng với số 2.
4. Đăng chạy `bash scripts/cluster/up.sh 3`, Thuận chạy `bash scripts/cluster/up.sh 2`. Báo Khoa khi node tương ứng đã lên.
5. Khoa chạy `init.sh` và `test.sh` trên node1. Xong thì cụm đã chạy; **không tắt Docker/không cho máy ngủ** cho tới khi xong buổi.
6. Thử chịu lỗi: Thuận chạy `bash scripts/cluster/failover.sh --manual`, Khoa tắt/bật Docker theo lời nhắc.
7. Xem lại log, ẩn IP riêng/chuỗi kết nối, thêm đúng file của máy mình và mở PR. Đăng ghi node3, Thuận ghi node2.

## Cho ứng dụng (TV2)

`mongodb://app:<mật khẩu app>@<IP1>:27017,<IP2>:27017,<IP3>:27017/socialdb?authSource=admin&w=majority`
Neo4j: `bolt://<IP1>:7687`. Mật khẩu nằm trong `cluster.env`.
