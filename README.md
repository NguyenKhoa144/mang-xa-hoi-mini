# Mạng xã hội mini — MongoDB Sharded Cluster + Neo4j

Đồ án CSDL nâng cao (CTH574T), Nhóm 06. Thiết kế: [docs/design.md](docs/design.md) · Triển khai 3 máy: [docs/deploy-3-may.md](docs/deploy-3-may.md) · Hướng dẫn TV2, TV3 (có Windows/WSL2): [docs/huong-dan-TV2-TV3.md](docs/huong-dan-TV2-TV3.md) · Tiến độ: [docs/progress.md](docs/progress.md).

## Khởi chạy Nhịp Cầu

Giao diện, API đọc và ghi, truy vấn đồ thị và Swagger cùng chạy trong `app.main:app`. Từ thư mục gốc trong WSL, sau khi khởi động MongoDB và Neo4j, cấu hình `.env` và nạp dữ liệu tương ứng trên hai hệ, chạy trong môi trường ảo Python 3.11 trở lên.

```bash
python -m pip install -r requirements-demo.txt
MXH_SYNC=1 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở [Nhịp Cầu](http://127.0.0.1:8000/) hoặc [Swagger](http://127.0.0.1:8000/docs). Chỉ bật `MXH_SYNC=1` trên một tiến trình cho mỗi cặp CSDL. Nếu đã có dịch vụ đồng bộ riêng, bỏ tiền tố này. Các thao tác ghi thay đổi dữ liệu thật của cụm đang chọn. Ứng dụng thực hành chưa có xác thực, chỉ chạy trên máy cục bộ.

[Xem hướng dẫn chạy với cụm Lite hoặc ba máy và kiểm tra nhanh](docs/nhip-cau.md) · [Kiểm thử và đo độ trễ](docs/kiem-thu-lien-csdl.md)

## Cấu trúc

```
docker/
  compose.dev.yml        cụm dev 1 máy: 9 mongod + 3 mongos + Neo4j (1 mạng Docker)
  compose.lite.yml       dự phòng thiếu RAM: 3 mongod + 1 mongos + Neo4j
  node1/ node2/ node3/   compose.yml + .env.example cho từng máy của cụm 3 máy (GĐ5)
  cluster.env.example    địa chỉ, cổng, mật khẩu chung của cụm 3 máy
  secrets/               keyfile (không commit)
scripts/
  check-env.sh (T0) · check-t1-network.sh (T1) · init-cluster.sh · test-t2.sh · test-t3.sh · init-neo4j.sh
  neo4j/                 schema.cypher (constraint), sample_graph.cypher (đồ thị mẫu 6 node)
  cluster/               gen-keyfile, preflight, up, down, init, test, failover cho cụm 3 máy
seed/load_neo4j.py       nạp User + FRIEND vào Neo4j theo lô (UNWIND + MERGE, chạy lại được)
tests/                   kiểm thử GĐ3 + bộ sinh dữ liệu nhỏ để thử
app/main.py              ứng dụng FastAPI chung, API TV2, trang chủ và tài liệu
app/web/                 giao diện Nhịp Cầu
app/read_api.py          API TV3 dùng cho đối chiếu và benchmark
sync/sync_service.py     đồng bộ hồ sơ qua Change Stream
benchmark/do_abc.py      so sánh đọc bài viết trên máy đơn và hai kiểu định tuyến qua mongos
docs/                    design, deploy-3-may, progress, test-log/ (log cho báo cáo)
```

Yêu cầu: Docker Desktop (cấp >= 8 GB RAM cho cụm dev; node2/node3 của cụm 3 máy chỉ cần >= 4 GB), Git, Python >= 3.11 (`pip install -r requirements-demo.txt`).
macOS (bash 3.2) và Linux chạy trực tiếp; Windows chạy trong WSL2 (xem hướng dẫn TV2, TV3).

## A. Cụm phát triển trên 1 máy (dùng hằng ngày)

```bash
cp .env.example .env                 # KHÔNG commit .env
bash scripts/check-env.sh            # T0
docker compose -f docker/compose.dev.yml --env-file .env up -d
bash scripts/init-cluster.sh         # cfgRS, rsA, rsB, addShard, shardCollection, index (~1 phút)
bash scripts/test-t2.sh              # T2: mỗi RS 1 PRIMARY + 2 SECONDARY
bash scripts/test-t3.sh              # T3: 2 shard, posts & comments đã shard
bash scripts/init-neo4j.sh           # GĐ2: constraint User.userId + đồ thị mẫu 6 node
```

- MongoDB: `mongodb://localhost:27017,localhost:27117,localhost:27217/?w=majority` (3 mongos, chưa bật xác thực ở dev).
- Neo4j: http://localhost:7474 (bolt 7687), tài khoản trong `.env`.
- Shell nhanh: `docker compose -f docker/compose.dev.yml exec n1-mongos mongosh socialdb`.
- Mỗi mongod `wiredTigerCacheSizeGB=0.25`, Neo4j heap/pagecache 512 MB. Cụm rỗi dùng ≈ 1,3 GB RAM (chưa kể Neo4j).
- Thiếu RAM: `docker/compose.lite.yml` + `MODE=lite bash scripts/init-cluster.sh` (đạt T3, không đạt T2).

### Nạp đồ thị bạn bè vào Neo4j (GĐ3)

```bash
# Cụm dev mới. Nếu đã có S-42, xác minh trước khi nạp lại.
python seed/run.py --size S --seed 42 --load
python seed/load_neo4j.py --friends-csv seed/out/S-42/friendships.csv
python seed/verify_tv3.py --size S --seed 42
bash tests/test_gd3_load_neo4j.sh    # kiểm thử: nạp 2 lần, số node/cạnh không đổi
```

CSV bạn bè: cột `userId1,userId2[,since]` (đổi bằng `--friend-cols`). Cặp trùng/đảo chiều/tự kết bạn bị bỏ;
mỗi cặp lưu đúng 1 cạnh `FRIEND` (id nhỏ → id lớn), truy vấn dùng mẫu không chiều.

## B. Cụm 3 máy (GĐ5)

Xem chi tiết [docs/deploy-3-may.md](docs/deploy-3-may.md). Chạy thử cả 3 node trên 1 máy:

```bash
cp docker/cluster.env.example docker/cluster.env
bash scripts/cluster/gen-keyfile.sh
bash scripts/cluster/up.sh 1 && bash scripts/cluster/up.sh 2 && bash scripts/cluster/up.sh 3
bash scripts/cluster/test.sh && bash scripts/cluster/failover.sh
```

Khi bật đủ 3 node trên 1 máy, `up.sh` tự chạy `scripts/cluster/init.sh` (khởi tạo cụm + Neo4j schema + nạp sẵn 150 user, ~450 bài viết, ~900 bình luận, ~650 bạn bè qua `scripts/cluster/seed.sh` / `seed/seed_demo.py`). Các script chạy lại được và tự bỏ qua nếu DB đã có dữ liệu (`bash scripts/cluster/seed.sh --reset` để nạp mới, `SEED_DEMO=0` để giữ DB trống, `AUTO_INIT=0` để tắt tự khởi tạo khi `up.sh`).

Lên 3 máy thật: điền IP vào `docker/cluster.env`, chép `cluster.env` + `secrets/keyfile` sang 2 máy kia, mỗi máy `preflight.sh <n>` rồi `up.sh <n>`, node1 `init.sh`.

## Dừng / xoá

```bash
docker compose -f docker/compose.dev.yml stop       # dev: dừng, giữ dữ liệu
docker compose -f docker/compose.dev.yml down -v    # dev: XOÁ dữ liệu
bash scripts/cluster/down.sh <n>                    # cụm 3 máy: tắt máy n, giữ dữ liệu
bash scripts/cluster/down.sh <n> --volumes          # XOÁ dữ liệu máy n
```

Mọi script khởi tạo đều chạy lại được: bước nào đã làm thì bỏ qua.

## Quy ước

Nhánh `feat/infra-...`, `fix/...`, `docs/...`; commit `feat:`/`fix:`/`docs:`/`test:`/`chore:`; PR nhỏ có cách kiểm tra.
Không commit `.env`, `docker/cluster.env`, `docker/secrets/*`, mật khẩu, IP riêng, dữ liệu sinh ra.
Cypher của API đọc (bảng tin, gợi ý) nằm trong `app/read_api.py`; Cypher của API đầy đủ (TV2) nằm trong `app/cypher/queries.py`; `scripts/neo4j/` chỉ chứa lược đồ và đồ thị mẫu kiểm tra.

Chạy FastAPI đầy đủ (`app.main`), dịch vụ đồng bộ và pytest T7–T10 theo [hướng dẫn backend TV2](docs/backend-tv2.md).
