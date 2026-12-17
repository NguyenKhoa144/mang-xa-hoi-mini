# Hướng dẫn cho Thuận (node2) và Đăng (node3) — ráp cụm 3 máy

Khoa (node1) chuẩn bị và gửi cho 2 bạn **2 file**: `cluster.env` và `keyfile`. Không đưa 2 file này lên GitHub.

## Trước buổi ráp (làm ở nhà, ~15 phút)

1. Cài Docker Desktop, cấp **>= 4 GB RAM** (Settings → Resources). **Máy Windows: làm mục "Máy Windows" bên dưới trước.**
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

## Máy Windows (làm 1 lần, ~20 phút)

Các script là bash nên chạy trong **WSL2** (Ubuntu), không chạy trong PowerShell/CMD.

1. PowerShell (Run as Administrator): `wsl --install -d Ubuntu`, khởi động lại máy, mở "Ubuntu" và tạo user.
2. Docker Desktop → Settings → General: bật **Use the WSL 2 based engine**; Settings → Resources → WSL integration: bật cho **Ubuntu**.
   Kiểm tra trong Ubuntu: `docker version` thấy cả Client và Server.
3. **Clone trong thư mục nhà của WSL** (`cd ~`), KHÔNG clone vào `/mnt/c/...` (ổ C chậm, sai quyền file, dễ dính CRLF).
   Không clone bằng Git for Windows/GitHub Desktop rồi mở trong WSL.
4. Xuống dòng: repo có `.gitattributes` ép LF. Nếu vẫn gặp lỗi `$'\r': command not found`:
   `git config --global core.autocrlf input && git rm -rq --cached . && git reset --hard`.
5. Hai file Khoa gửi (`cluster.env`, `keyfile`) tải về Windows thì chép vào WSL bằng lệnh, ví dụ
   `cp /mnt/c/Users/<tên>/Downloads/cluster.env ~/mang-xa-hoi-mini/docker/` và
   `cp /mnt/c/Users/<tên>/Downloads/keyfile ~/mang-xa-hoi-mini/docker/secrets/`. Không cần chmod keyfile:
   container tự chép và đặt quyền 400. `preflight.sh` tự báo nếu `cluster.env` bị dính CRLF.
6. **IP để gửi Khoa là IP của Windows**, không phải của WSL: PowerShell `ipconfig` → "IPv4 Address" của Wi-Fi
   (không lấy dòng của "vEthernet (WSL)"). `preflight.sh` trong WSL tự đọc IP Windows để đối chiếu.
7. **Tường lửa**: lần đầu `up.sh`, Windows hỏi cho phép Docker → chọn **Private networks**. Nếu lỡ bấm Cancel, mở PowerShell (Admin):
   ```powershell
   New-NetFirewallRule -DisplayName "MXH MongoDB" -Direction Inbound -Protocol TCP -LocalPort 27017-27020 -Action Allow -Profile Private
   ```
   và đặt mạng Wi-Fi đang dùng là **Private** (Settings → Network → Wi-Fi → Network profile type).
8. Máy để chế độ **không ngủ** khi cắm sạc trong buổi ráp (Settings → System → Power).

## Mạng khi ráp

- Cả 3 máy **cùng một mạng**. Wifi trường/quán cà phê thường bật *client isolation* (các máy không thấy nhau):
  `preflight.sh` báo ping hoặc cổng tới máy kia không được → **dùng hotspot điện thoại** của một bạn cho cả 3 máy.
- Đổi mạng là đổi IP: sửa 3 dòng `NODEx_ADDR` trong `cluster.env`, gửi lại cho 2 máy kia, mỗi máy `up.sh <n>` (xem `docs/deploy-3-may.md`).

## Lúc ráp (cùng một wifi)

1. Gửi IP máy mình cho Khoa: macOS `ipconfig getifaddr en0`; Windows: PowerShell `ipconfig`, lấy IPv4 của Wi-Fi.
2. Nhận 2 file từ Khoa, chép vào repo: `docker/cluster.env` và `docker/secrets/keyfile`.
3. Thuận dùng số 2. Trên M3, Đăng chạy `bash scripts/cluster/preflight.sh 3`, so mã băm hai file với Khoa và xử lý các dòng FAIL. Thuận chạy lệnh tương ứng với số 2.
4. Đăng chạy `bash scripts/cluster/up.sh 3`, Thuận chạy `bash scripts/cluster/up.sh 2`. Báo Khoa khi node tương ứng đã lên.
5. Khoa chạy `init.sh` và `test.sh` trên node1. Xong thì cụm đã chạy; **không tắt Docker/không cho máy ngủ** cho tới khi xong buổi.
6. Thử chịu lỗi: Thuận chạy `bash scripts/cluster/failover.sh --manual`, Khoa tắt/bật Docker theo lời nhắc.
7. Xem lại log, ẩn IP riêng/chuỗi kết nối, thêm đúng file của máy mình và mở PR. Đăng ghi node3, Thuận ghi node2.

## Cho ứng dụng (TV2)

`mongodb://app:<mật khẩu app>@<IP1>:27017,<IP2>:27017,<IP3>:27017/socialdb?authSource=admin&w=majority`
Neo4j: `bolt://<IP1>:7687`. Mật khẩu nằm trong `cluster.env`.
