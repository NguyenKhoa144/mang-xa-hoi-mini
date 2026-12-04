# Tiến độ — TV1 (Nguyễn Lâm Trọng Khoa, M1)

| Test | Nội dung | Trạng thái | Log |
|---|---|---|---|
| T0 | Môi trường: Docker, Compose, Git, Python >= 3.11, RAM Docker >= 8 GB | ĐẠT (môi trường dựng thử) · cần chạy lại trên M1 | `test-log/T0_check-env_cloud.log` |
| T1 | 3 máy phân giải tên, thông cổng | Chưa chạy (cần 3 máy), đã có `scripts/check-t1-network.sh` | |
| T2 | cfgRS, rsA, rsB: mỗi RS 1 PRIMARY + 2 SECONDARY | ĐẠT | `test-log/T2_rs-status_20261204_012655.log` |
| T3 | sh.status: 2 shard, posts & comments đã shard | ĐẠT (cả bản dev và lite) | `test-log/T3_sh-status_20261204_012659.log`, `test-log/T3_lite_sh-status_20261204_012723.log` |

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

**Việc tiếp theo:** GĐ2 (Neo4j trong compose, constraint `User.userId`, đồ thị mẫu 6 node).
