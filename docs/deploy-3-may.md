# Triển khai cụm 3 máy (GĐ5)

Mỗi máy có một thư mục riêng: `docker/node1/` (M1, Khoa), `docker/node2/` (M2, Thuận), `docker/node3/` (M3, Đăng).
Mỗi máy chạy 1 mongos, 1 thành viên cfgRS, 1 thành viên rsA, 1 thành viên rsB; node1 chạy thêm Neo4j.

| File | Dùng chung hay riêng | Nội dung |
|---|---|---|
| `docker/cluster.env` | **chung**, 3 máy giống hệt nhau | địa chỉ + cổng của cả 3 máy, mật khẩu |
| `docker/nodeX/.env` | riêng từng máy | RAM (WT_CACHE_GB), Neo4j heap, BIND_IP |
| `docker/secrets/keyfile` | **chung**, 3 máy giống hệt nhau | khoá xác thực nội bộ giữa các mongod |

Ba file trên đều không commit (đã có trong `.gitignore`).

## Bước 1 — Chạy thử cả 3 node trên 1 máy (trước khi tách máy)

Các node nói chuyện với nhau qua cổng của máy host (`host-gateway`), đúng như khi ở 3 máy khác nhau; mỗi node
dùng một dải cổng riêng để không đụng nhau: node1 27017–27020, node2 27117–27120, node3 27217–27220.

```bash
docker compose -f docker/compose.dev.yml stop        # tắt cụm dev nếu đang chạy (trùng cổng 27017)
cp docker/cluster.env.example docker/cluster.env     # mặc định là chế độ A (1 máy)
bash scripts/cluster/gen-keyfile.sh
bash scripts/cluster/up.sh 1 && bash scripts/cluster/up.sh 2 && bash scripts/cluster/up.sh 3
# Khi bật node thứ 3, up.sh tự gọi init.sh + nạp sẵn dữ liệu mẫu (150 user, ~450 bài viết, ~900 bình luận, ~650 bạn bè).
# Dùng SEED_DEMO=0 nếu muốn DB trống (ví dụ để chạy pytest tests/test_tv2.py), hoặc AUTO_INIT=0 để tắt tự khởi tạo.
bash scripts/cluster/test.sh          # T1, T2, T3 + xác thực + ghi/đọc qua từng mongos
bash scripts/cluster/failover.sh      # tắt node1 -> vẫn ghi được -> bật lại
```

Nạp lại dữ liệu mẫu bất kỳ lúc nào: `bash scripts/cluster/seed.sh --reset` (chạy không `--reset` sẽ tự bỏ qua nếu DB đã có user).

RAM: 3 node trên 1 máy ≈ cụm dev (12 container MongoDB + Neo4j), vừa với Docker 8 GB.

## Bước 2 — Tách ra 3 máy thật

1. **Cùng một mạng** (cùng wifi/LAN, hoặc cùng một mạng ảo như Tailscale/ZeroTier nếu ở xa nhau).
   Lấy IP mỗi máy: macOS `ipconfig getifaddr en0`, Windows `ipconfig`.
2. **node1** sửa `docker/cluster.env`: comment khối *Chế độ A*, bỏ comment khối *Chế độ B*, điền 3 IP; đổi mật khẩu.
3. **node1** chạy `bash scripts/cluster/gen-keyfile.sh`, rồi gửi cho node2, node3 **hai file**: `docker/cluster.env`
   và `docker/secrets/keyfile` (qua Zalo/AirDrop/USB; không đưa lên GitHub).
4. **Mỗi máy** (clone repo, chép 2 file vào đúng chỗ): `bash scripts/cluster/preflight.sh <số máy>` — sửa hết dòng FAIL;
   mã sha256 của `cluster.env` và `keyfile` in ra phải **giống nhau trên cả 3 máy**. Rồi `bash scripts/cluster/up.sh <số máy>`.
5. **Tường lửa**: cho phép Docker nhận kết nối đến các cổng 27017–27020 (và 7474, 7687 trên node1).
   macOS: System Settings → Network → Firewall → cho phép "Docker". Kiểm tra từ máy khác: `nc -zv <IP> 27018`.
6. **node1** chạy `bash scripts/cluster/init.sh` (tự khởi tạo cụm, schema Neo4j và nạp sẵn dữ liệu mẫu qua `scripts/cluster/seed.sh`; dùng `SEED_DEMO=0 bash scripts/cluster/init.sh` nếu muốn DB trống), sau đó `bash scripts/cluster/test.sh` (chạy được ở máy nào cũng được).
7. Kiểm thử chịu lỗi thật: trên node2 chạy `bash scripts/cluster/failover.sh --manual`, người ở node1 tắt/bật Docker theo lời nhắc.

Ứng dụng (TV2) kết nối bằng cả 3 mongos:
`mongodb://app:<mật khẩu>@<IP1>:27017,<IP2>:27017,<IP3>:27017/socialdb?authSource=admin&w=majority`.

## Khi IP thay đổi (đổi wifi, DHCP cấp lại)

Cấu hình replica set ghi **tên** `node1..node3`, không ghi IP, nên không phải khởi tạo lại cụm:

1. Sửa `NODE1_ADDR..NODE3_ADDR` trong `docker/cluster.env`, gửi lại file cho 2 máy kia.
2. Trên **từng máy**: `bash scripts/cluster/up.sh <số máy>` (compose tạo lại container với ánh xạ tên → IP mới; dữ liệu giữ nguyên trong volume).
3. `bash scripts/cluster/test.sh` để xác nhận. (Đã thử: đổi IP node3 rồi `up.sh` lại, không chạy `init.sh`, cụm vẫn đạt T1–T3 —
   `docs/test-log/GD5_doi-IP_*.log`.)

Mẹo tránh đổi IP: đặt IP tĩnh/DHCP reservation trên router, hoặc dùng Tailscale (IP 100.x cố định).

## Máy Windows

Chạy trong WSL2 (Ubuntu) + Docker Desktop dùng WSL 2 engine; clone repo trong `~` của WSL, không trong `/mnt/c`.
IP gửi cho node1 là IP Wi-Fi của Windows. Mở tường lửa cổng 27017–27020 cho mạng Private.
Các bước chi tiết: [huong-dan-TV2-TV3.md — Máy Windows](huong-dan-TV2-TV3.md#máy-windows-làm-1-lần-20-phút).

## Sự cố thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `init.sh` báo `node1 không tới được nodeX:port` | máy kia chưa `up.sh`, sai IP, tường lửa chặn, khác mạng; wifi chặn máy thấy nhau → dùng hotspot điện thoại |
| `$'\r': command not found` (Windows) | file bị CRLF: clone lại trong WSL, xem hướng dẫn Windows |
| mongod thoát ngay, log `permissions on keyfile are too open` / `Unable to acquire keyfile` | thiếu `docker/secrets/keyfile` hoặc 3 máy dùng keyfile khác nhau |
| `Authentication failed` | mật khẩu trong `cluster.env` khác giữa các máy |
| T2 chỉ còn 2 thành viên | một máy tắt/ngủ — cụm vẫn chạy (đa số 2/3), bật lại máy là tự bắt kịp |
| Cần làm lại từ đầu | trên cả 3 máy: `bash scripts/cluster/down.sh <n> --volumes` (**xoá dữ liệu**), rồi làm lại bước 4–6 |
