# Neo4j nhân bản trên 3 máy

MongoDB **phân mảnh** (2 shard, mỗi shard 3 bản sao), Neo4j **nhân bản** (mỗi máy một bản đầy đủ). Mục tiêu: node1 sập thì bảng tin, gợi ý kết bạn và danh sách bạn vẫn truy vấn được trên node2/node3.

## Vì sao làm ở tầng ứng dụng

Neo4j Community không có cụm (Causal Cluster chỉ có ở bản Enterprise). Nhóm tự nhân bản dựa trên nguyên tắc đã có: **MongoDB là nguồn gốc** của hồ sơ (`users`) và quan hệ bạn bè (`friendships`), Neo4j chỉ là bản chiếu để truy vấn đồ thị.

| Thao tác | Cách làm (`app/graph_replicas.py`) |
|---|---|
| Ghi (kết bạn, đồng bộ hồ sơ) | Ghi MongoDB trước (w:majority), rồi chạy lệnh Cypher trên **mọi** bản Neo4j đang sống |
| Đọc (bạn bè, bảng tin, gợi ý) | Lấy bản **đã khớp** đầu tiên theo thứ tự node1 → node2 → node3 |
| Một bản lỗi | Bị bỏ qua 10 giây và đánh dấu *chưa khớp*; lệnh đọc chuyển ngay sang bản kế tiếp |
| Bản lỗi sống lại | Luồng nền trong app (`sync/replicas.py`) dựng lại bản đó từ MongoDB (thêm thiếu, xoá thừa) rồi mới cho nhận đọc |

Xem trạng thái: `GET /graph/replicas` (trường `readFrom` là bản đang phục vụ đọc).

## Bật trên cụm đang chạy (không init lại, không xoá dữ liệu)

1. Cả 3 máy lấy mã mới: `git pull`.
2. node2 và node3 (Windows) mở thêm cổng Neo4j trong PowerShell *Run as Administrator*:
   ```powershell
   New-NetFirewallRule -DisplayName "MXH Neo4j" -Direction Inbound -Protocol TCP -LocalPort 7474,7687 -Action Allow -Profile Private
   ```
3. node2: `bash scripts/cluster/up.sh 2` · node3: `bash scripts/cluster/up.sh 3`. Lệnh chỉ thêm container `nodeX-neo4j`, 4 container MongoDB giữ nguyên.
4. node1: dừng app (Ctrl+C) rồi chạy lại như cũ:
   ```bash
   MXH_SYNC=1 python scripts/cluster/python_env.py -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   App tự chép quan hệ bạn bè từ Neo4j node1 sang `friendships` nếu collection này còn trống (lần đầu), rồi dựng bản node2, node3.
5. Kiểm tra: `python scripts/cluster/python_env.py -m sync.replicas status`. Cả 3 bản phải có `"match": true`.

Chạy thử 3 node trên 1 máy (chế độ A): thêm 4 dòng `NODE2_NEO4J_*`, `NODE3_NEO4J_*` như `docker/cluster.env.example`. Tắt nhân bản: `NEO4J_REPLICAS=0` trong `docker/cluster.env`.

## Kiểm thử T15: Neo4j node1 sập

```bash
docker stop node1-neo4j          # node1
curl -s http://127.0.0.1:8000/users/1/friends
curl -s http://127.0.0.1:8000/graph/replicas      # readFrom: neo4j-2
docker start node1-neo4j         # khoảng 30–40 giây sau neo4j-1 khớp lại (fresh: true)
```

Kết quả chạy thử trên MongoDB + 3 Neo4j (bộ S-42, 1.000 User, 5.000 FRIEND): khi tắt Neo4j node1, lệnh đọc đầu tiên mất 0,17 s, các lệnh sau khoảng 11 ms từ neo4j-2. Kết bạn mới trong lúc node1 tắt vẫn thành công. Sau khi bật lại, neo4j-1 được dựng lại và cả 3 bản cùng có 5.001 cạnh.
