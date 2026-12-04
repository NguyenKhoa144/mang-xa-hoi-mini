# Mạng xã hội mini — MongoDB Sharded Cluster + Neo4j

Đồ án CSDL nâng cao (CTH574T), Nhóm 06. Thiết kế: [docs/design.md](docs/design.md). Tiến độ: [docs/progress.md](docs/progress.md).

## Cấu trúc

```
docker/     compose.dev.yml (9 mongod + 3 mongos), compose.lite.yml (dự phòng thiếu RAM)
scripts/    check-env.sh (T0), check-t1-network.sh (T1, 3 máy), init-cluster.sh, test-t2.sh, test-t3.sh
seed/ app/ sync/ tests/ benchmark/   (các giai đoạn sau)
docs/       design.md, progress.md, test-log/ (log kiểm thử cho báo cáo)
```

## Dựng cụm phát triển trên 1 máy (macOS / Linux)

Yêu cầu: Docker Desktop (cấp >= 8 GB RAM), Git, Python >= 3.11.

```bash
cp .env.example .env                 # chỉnh nếu cần; KHÔNG commit .env
bash scripts/check-env.sh            # T0
docker compose -f docker/compose.dev.yml --env-file .env up -d
bash scripts/init-cluster.sh         # khởi tạo cfgRS, rsA, rsB, addShard, shardCollection, index (~1 phút)
bash scripts/test-t2.sh              # T2: mỗi RS 1 PRIMARY + 2 SECONDARY
bash scripts/test-t3.sh              # T3: 2 shard, posts & comments đã shard
```

Kết nối từ máy host: `mongodb://localhost:27017,localhost:27117,localhost:27217/?w=majority` (3 mongos).
Mở shell nhanh: `docker compose -f docker/compose.dev.yml exec n1-mongos mongosh socialdb`.

Cụm chạy rỗi dùng khoảng 1,3 GB RAM (mỗi mongod `wiredTigerCacheSizeGB=0.25`, đặt bằng `WT_CACHE_GB` trong `.env`).

### Nếu thiếu RAM: bản lite

```bash
docker compose -f docker/compose.lite.yml --env-file .env up -d
MODE=lite bash scripts/init-cluster.sh
MODE=lite bash scripts/test-t3.sh    # lite đạt T3 nhưng không đạt T2 (mỗi RS chỉ 1 thành viên)
```

### Dừng / xoá

```bash
docker compose -f docker/compose.dev.yml stop        # dừng, giữ dữ liệu
docker compose -f docker/compose.dev.yml down        # xoá container, GIỮ volume dữ liệu
docker compose -f docker/compose.dev.yml down -v     # XOÁ LUÔN dữ liệu (cẩn thận)
```

`init-cluster.sh` chạy lại được nhiều lần: bước nào đã làm thì bỏ qua.

## Triển khai 3 máy thật

Sẽ bổ sung ở GĐ5 (`docker/compose.node{1,2,3}.yml`). Trước đó có thể chạy `scripts/check-t1-network.sh` trên từng máy
sau khi thêm `node1..node3` vào `/etc/hosts` để kiểm tra T1.

## Quy ước

Nhánh `feat/infra-...`, `fix/...`, `docs/...`; commit `feat:`/`fix:`/`docs:`/`test:`/`chore:`. Không commit `.env`, mật khẩu, IP riêng, dữ liệu sinh ra.
