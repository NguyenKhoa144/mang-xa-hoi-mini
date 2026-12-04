# Tiến độ — TV1 (Nguyễn Lâm Trọng Khoa, M1)

Máy chạy: **cloud** = máy Linux dựng thử (Docker 29.9, MongoDB 8.0.38); **M1** = MacBook của Khoa (macOS, bash 3.2).

| Test | Nội dung | Kết quả | Log (trong `test-log/`) |
|---|---|---|---|
| T0 | Môi trường: Docker, Compose, Git, Python >= 3.11, RAM Docker >= 8 GB | ĐẠT trên cloud · **M1: chưa chạy `check-env.sh`** | `T0_check-env_cloud.log` |
| T1 | Các node thấy nhau qua tên máy + cổng (12/12 cổng) | ĐẠT: M1 (3 node/1 máy); cloud (3 node/1 máy và 3 IP riêng như LAN) | `GD5_cluster_20261204_095354.log` (M1), `GD5_cluster_20261204_031701.log` (3 IP) |
| T1 | 3 máy thật trong LAN | **Chờ ráp 3 máy** | — |
| T2 | cfgRS, rsA, rsB: mỗi RS 1 PRIMARY + 2 SECONDARY | ĐẠT: cụm dev (cloud), cụm 3 node (M1, cloud) | `T2_rs-status_20261204_012655.log`, `GD5_cluster_20261204_095354.log` |
| T3 | sh.status: 2 shard, posts & comments đã shard, w:majority | ĐẠT: dev, lite (cloud); cụm 3 node (M1, cloud) | `T3_sh-status_20261204_012659.log`, `T3_lite_sh-status_20261204_012723.log`, `GD5_cluster_20261204_095354.log` |
| GĐ2 | Neo4j: constraint unique User.userId, đồ thị mẫu 6 node | ĐẠT (cloud) | `GD2_neo4j_20261204_015456.log` |
| GĐ3 | load_neo4j.py: 5.000 User + 25.000 FRIEND, chạy lại không đổi | ĐẠT (cloud; cả với cụm có xác thực) | `GD3_load_neo4j_20261204_015605.log`, `GD5_load_neo4j_tren_cum3node_20261204_020222.log` |
| GĐ5 | Xác thực keyFile + user; không đăng nhập bị từ chối; ghi/đọc qua cả 3 mongos | ĐẠT (M1, cloud) | `GD5_cluster_20261204_095354.log` |
| GĐ5 | Tắt node1 → node2 lên PRIMARY, vẫn ghi w:majority → bật lại, node1 lấy lại PRIMARY | ĐẠT: M1 (1 s), cloud (2 s) | `GD5_failover_20261204_100825.log` (M1), `GD5_failover_20261204_031716.log` |
| GĐ5 | Đổi IP 1 máy, chỉ `up.sh` lại, không khởi tạo lại | ĐẠT (cloud, mô phỏng) | `GD5_doi-IP_20261204_031758.log` |

> Số hiệu T4..T14 của kế hoạch v3 chưa đối chiếu (chưa có file PDF), nên các bước GĐ2–GĐ5 tạm ghi theo tên giai đoạn.

## 04/12/2026 — GĐ0 + GĐ1

**Môi trường chạy thử:** máy Linux x86_64 (Docker 29.9, Compose v5.7, MongoDB 8.0.38, mongosh 2.14), không phải máy M1.
Các lệnh và cấu hình giống hệt nhau trên macOS; cần chạy lại T0, T2, T3 trên M1 và lưu log mới.

**GĐ0 — xong**
- Tạo repo, khung thư mục `docker/ scripts/ seed/ app/ sync/ tests/ benchmark/ docs/`.
- `.env.example` (cổng mongos, URI, Neo4j, tên máy), `.gitignore` (chặn `.env`, keyfile, dữ liệu sinh ra).
- `docs/design.md`: chốt kiến trúc v3 (3 máy, shard key, w:majority, đánh đổi).
- `scripts/check-env.sh` (T0) — ĐẠT. `scripts/check-t1-network.sh` (T1) — viết sẵn, chờ 3 máy.

**GĐ1 — xong**
- `docker/compose.dev.yml`: 9 mongod (n1..n3 × cfg/rsa/rsb) + 3 mongos, `wiredTigerCacheSizeGB=0.25`, healthcheck, volume riêng.
- `docker/compose.lite.yml`: 3 mongod + 1 mongos (dự phòng).
- `scripts/init-cluster.sh`: rs.initiate cfgRS/rsA/rsB → addShard → `setDefaultRWConcern w:majority` → enableSharding `socialdb`
  → shardCollection `posts {authorId: hashed}`, `comments {postId: hashed}` → index (`users.username`, `users.userId` unique;
  `posts {authorId, createdAt}`; `comments {postId, createdAt}`). Chạy lại lần 2 không lỗi (idempotent). Thời gian khởi tạo ~43 giây.
- T2 ĐẠT: cả 3 RS đều 1 PRIMARY + 2 SECONDARY, health=1.
- T3 ĐẠT: shards = [rsA, rsB]; posts và comments shard đúng khoá, mỗi collection 2 chunk chia đều 2 shard; users không shard.
- Thử nhanh (`test-log/smoke_insert_qua_mongos2_20261204.log`): ghi 200 bài qua mongos thứ 2 với w:majority → rsA 140, rsB 60
  (chỉ 20 authorId nên lệch, dữ liệu thật nhiều user sẽ đều hơn); `find({authorId:7})` → SINGLE_SHARD (truy vấn có định tuyến). Đã xoá dữ liệu thử.
- RAM khi rỗi: ~1,3 GB cho cả 12 container (cfg ~125–245 MB, shard ~120 MB, mongos ~21 MB) → dư nhiều so với 8 GB.

**Vấn đề gặp và cách xử lý**
- Docker Hub trả 429 (giới hạn lượt kéo) ở môi trường thử → kéo `mongo:8.0` từ mirror `mirror.gcr.io` rồi gắn tag. Trên M1 bình thường không gặp.
  Nếu gặp: `docker pull mirror.gcr.io/library/mongo:8.0 && docker tag mirror.gcr.io/library/mongo:8.0 mongo:8.0`.
- Thứ tự khởi động: mongos có thể khởi động trước khi cfgRS được initiate → đặt `depends_on` (healthy) + `restart: unless-stopped`,
  và `init-cluster.sh` chờ ping từng nút trước khi thao tác.

**Quyết định kỹ thuật**
- Cổng trong cụm: mongos 27017, rsA 27018, cfgRS 27019, rsB 27020 (giữ nguyên khi lên 3 máy). Ở dev, 3 mongos mở ra host ở 27017/27117/27217.
- Dev chưa bật xác thực/keyFile (dựng nhanh); bật ở GĐ5.
- Thiết kế viết theo tóm tắt v3 trong CLAUDE.md; **cần đối chiếu mục 3 của file PDF v3** và runbook_v3 rồi chỉnh nếu lệch (cổng, tên DB, index).

## 04/12/2026 — GĐ2, GĐ3, GĐ5

**GĐ2 — Neo4j (xong)**
- Neo4j 5.26.34 Community trong `compose.dev.yml` và `compose.lite.yml`, heap 512 MB + pagecache 512 MB, cổng 7474/7687.
- `scripts/neo4j/schema.cypher`: constraint `user_userId_unique` (User.userId unique).
- `scripts/init-neo4j.sh` nạp đồ thị mẫu 6 node (userId 900001..900006, 6 cạnh FRIEND) và tự kiểm tra:
  bạn của 1 = {2, 3}; gợi ý bạn cho 1 = {4, 5} mỗi người 1 bạn chung; đường ngắn nhất 1→6 dài 3 cạnh;
  chèn trùng userId bị constraint từ chối. Xong thì xoá đồ thị mẫu (`KEEP_SAMPLE=1` để giữ).

**GĐ3 — `seed/load_neo4j.py` (xong)**
- User đọc từ MongoDB `users` (nguồn gốc) hoặc CSV; FRIEND đọc từ CSV `userId1,userId2[,since]`.
- Nạp theo lô `UNWIND` (mặc định 5.000 dòng/lô) + `MERGE` → chạy lại được. Mỗi cặp bạn lưu đúng 1 cạnh (id nhỏ → lớn),
  bỏ cặp trùng, cặp đảo chiều, tự kết bạn; cạnh chỉ tạo khi cả 2 User đã có (không sinh node rỗng).
- Kiểm thử `tests/test_gd3_load_neo4j.sh`: 5.000 user, 25.052 dòng CSV (có 50 cặp đảo chiều, 2 tự kết bạn) →
  5.000 User, 25.000 FRIEND; lần 1 mất 2,1 s, lần 2 mất 0,7 s và số lượng không đổi; không có cặp 2 cạnh, không có cạnh tự nối.
- Định dạng CSV cần thống nhất với TV3 (bộ sinh dữ liệu); `--friend-cols` cho phép đổi tên cột.

**GĐ5 — cụm 3 máy (xong phần chạy thử trên 1 máy)**
- Theo yêu cầu của Khoa: 3 thư mục `docker/node1`, `docker/node2`, `docker/node3`, mỗi thư mục có `compose.yml` + `.env.example`;
  cấu hình chung ở `docker/cluster.env` (chế độ A: 3 node trên 1 máy; chế độ B: 3 máy LAN).
- Thành viên replica set quảng bá bằng tên `nodeX:cổng`; tên ánh xạ sang `host-gateway` (1 máy) hoặc IP LAN (3 máy) qua `extra_hosts`.
  Ở chế độ 1 máy, các node gọi nhau qua cổng của máy host — đi đúng đường như 3 máy thật, không dùng chung mạng Docker.
- Bật xác thực: keyFile nội bộ (`scripts/cluster/gen-keyfile.sh`), user `admin` tạo bằng localhost exception, user `app` (readWrite socialdb).
- `scripts/cluster/init.sh` (~65 s, chạy lại được) · `test.sh` · `failover.sh` (có `--manual` cho 3 máy thật).
- Kết quả: T1 12/12 cổng thông; T2 cả 3 RS 1 PRIMARY + 2 SECONDARY; T3 2 shard, đúng shard key, w:majority;
  truy cập không đăng nhập bị từ chối (Unauthorized); ghi + đọc bằng user `app` qua cả 3 mongos.
- Chịu lỗi: tắt toàn bộ node1 (đang giữ PRIMARY cả 3 RS) → sau ~2 s node2 thành PRIMARY cả 3 RS; ghi 100 bài w:majority qua
  mongos node2/node3 thành công; bật node1 lại → node1 bắt kịp, lấy lại PRIMARY (priority 2), đọc đủ 100 bài.
- `load_neo4j.py` chạy được với cụm có xác thực (2.000 user, 8.000 cặp) — `test-log/GD5_load_neo4j_tren_cum3node_*.log`.
- Hướng dẫn triển khai, đổi IP và xử lý sự cố: `docs/deploy-3-may.md`.

**Vấn đề gặp và cách xử lý**
- `cypher-shell ... | tee | grep -q` với `pipefail` báo sai (grep thoát sớm → tee nhận SIGPIPE) → chụp output vào biến rồi mới grep.
- Mongo bắt keyFile quyền 400 và thuộc user mongodb; file mount từ Mac khó chỉnh quyền → container chép keyFile vào `/tmp`, đặt quyền rồi mới chạy mongod.

- Chạy trên Mac của Khoa: `init.sh` dừng ở "node1-cfg không phản hồi". Nguyên nhân: macOS dùng bash 3.2, với `set -u` mảng rỗng
  `"${auth[@]}"` bị báo "unbound variable" (lỗi bị giấu vì lệnh ping đẩy stderr vào /dev/null). Sửa trong `scripts/cluster/lib.sh` bằng
  `${auth[@]+"${auth[@]}"}`; chạy lại toàn bộ up/init/test/failover bằng bash 3.2.57 → đều ĐẠT (2 log GD5 mới nhất).

**Chuẩn bị ráp 3 máy (04/12, sau khi chạy đạt trên M1)**
- Clone mới từ GitHub, làm đúng README phần A → T0, T2, T3, GĐ2, GĐ3 đều ĐẠT (người ngoài dựng lại được).
- Log Khoa chạy trên M1 (macOS): `GD5_cluster_20261204_095354.log`, `GD5_failover_20261204_100825.log` — ĐẠT, failover 1 s.
- `scripts/cluster/preflight.sh <n>`: kiểm tra Docker/RAM, IP máy khớp cluster.env, cổng trống, thấy 2 máy kia; in sha256 của
  cluster.env và keyfile để 3 máy đối chiếu.
- Mô phỏng chế độ B (3 máy LAN) bằng 3 IP riêng 10.99.0.1–3, cùng cổng 27017–27020 như máy thật: init, test (T1–T3), failover ĐẠT
  (`GD5_cluster_20261204_031701.log`, `GD5_failover_20261204_031716.log`).
- Thử đổi IP node3 (10.99.0.3 → 10.99.0.4): sửa cluster.env, `up.sh` lại, không chạy lại init → cụm vẫn ĐẠT (`GD5_doi-IP_*.log`).
- Hướng dẫn cho TV2, TV3: `docs/huong-dan-TV2-TV3.md`.

**Rà soát trước khi gửi nhóm (04/12 chiều)**
- Clone sạch từ GitHub: không có `.env`, `cluster.env`, keyfile hay mật khẩu thật trong repo; IP trong log chỉ là IP mô phỏng 10.99.0.x.
- `shellcheck -S warning` sạch toàn bộ script; `ruff check` sạch phần Python.
- Chạy lại toàn bộ bằng bash 3.2.57 (giống macOS): dev (T2, T3), Neo4j, GĐ3, cụm 3 node (init, test, failover, preflight) — đều ĐẠT.
- Thêm `.gitattributes` ép LF (tránh lỗi `$'\r'` khi clone trên Windows); `preflight.sh` đọc IP Windows khi chạy trong WSL2,
  báo `cluster.env` dính CRLF, băm keyfile/cluster.env sau khi bỏ khoảng trắng (chép qua Zalo/Windows vẫn so được).
- Bổ sung hướng dẫn Windows/WSL2, tường lửa, hotspot trong `docs/huong-dan-TV2-TV3.md`.
- Lịch sử commit đúng tiền tố `feat:/fix:/docs:/test:/chore:`. Các commit đầu đẩy thẳng `main` vì lúc đó repo còn trống;
  từ lần rà soát này đi theo nhánh + PR như quy ước.

**Việc còn lại**
- Ráp 3 máy thật (chế độ B), chạy `scripts/cluster/test.sh` và `failover.sh --manual`, lưu log.
- Đối chiếu PDF v3: cổng, tên DB, số hiệu T4..T14; thống nhất định dạng CSV bạn bè với TV3.
- Chạy `bash scripts/check-env.sh` trên M1 để có log T0 của máy thật.
