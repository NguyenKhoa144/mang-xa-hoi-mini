# Thiết kế hệ thống — Mạng xã hội mini (CTH574T, Nhóm 06)

> Chốt theo kiến trúc **v3 (3 máy)**. Cần đối chiếu lại với mục 3 của `Pipeline_Mang_xa_hoi_mini_v3_3may.pdf` và sửa nếu có chỗ lệch.

## 3.1. Thành phần

| Thành phần | Công nghệ | Vai trò |
|---|---|---|
| CSDL nội dung | MongoDB 8.0 Sharded Cluster | users, posts, comments |
| CSDL đồ thị | Neo4j 5.26 Community (1 nút, đặt trên M1) | (:User)-[:FRIEND]-(:User), gợi ý bạn bè |
| Ứng dụng | FastAPI (Python 3.11) | API đọc và ghép kết quả theo userId |

## 3.2. Bố trí 3 máy

| Máy | Người | mongos | Config server | Shard rsA | Shard rsB | Khác |
|---|---|---|---|---|---|---|
| node1 (M1) | TV1 Khoa | 27017 | cfgRS:27019 | rsA:27018 | rsB:27020 | Neo4j 7474/7687 |
| node2 (M2) | TV2 Thuận | 27017 | cfgRS:27019 | rsA:27018 | rsB:27020 | |
| node3 (M3) | TV3 Đăng | 27017 | cfgRS:27019 | rsA:27018 | rsB:27020 | |

- Mỗi replica set (cfgRS, rsA, rsB) có 3 thành viên, mỗi máy giữ 1 thành viên → mất 1 máy vẫn còn đa số (2/3), vẫn bầu được PRIMARY.
- Mỗi máy có 1 mongos; ứng dụng liệt kê cả 3 mongos trong chuỗi kết nối.
- Cấu hình dùng **tên máy** (node1..node3), ánh xạ tên → IP trong `/etc/hosts`; đổi IP chỉ cần sửa hosts, không sửa code hay cấu hình RS.

## 3.3. Dữ liệu và phân mảnh

| Collection | Shard key | Lý do |
|---|---|---|
| `users` | không shard (nằm ở primary shard) | ít bản ghi, cần index unique `username`, `userId` |
| `posts` | `{ authorId: "hashed" }` | rải đều bài viết; truy vấn tường của 1 người là targeted |
| `comments` | `{ postId: "hashed" }` | bình luận của 1 bài nằm cùng 1 shard |
| `friendships` | không shard | nguồn gốc quan hệ bạn bè; index `low`, `high` |

- Khoá liên kết chung giữa MongoDB và Neo4j: `userId` (int, bắt đầu từ 1).
- Ghi với `writeConcern: { w: "majority" }` (đặt mặc định cho cụm bằng `setDefaultRWConcern`).
- Index: `users.username` (unique), `users.userId` (unique), `posts {authorId, createdAt:-1}`, `comments {postId, createdAt:1}`.

## 3.4. Môi trường phát triển (1 máy)

- `docker/compose.dev.yml`: đủ 9 mongod + 3 mongos trên 1 máy; mỗi container mang tên `nX-<vai trò>` để mô phỏng máy X.
- `wiredTigerCacheSizeGB=0.25` mỗi mongod (Mac M1, Docker 8 GB).
- `docker/node{1,2,3}/compose.yml`: cụm 3 máy; chạy thử được cả 3 trên 1 máy (các node nối nhau qua cổng host).
- `docker/compose.lite.yml`: dự phòng khi thiếu RAM — mỗi RS 1 thành viên, 1 mongos (không đạt T2, chỉ để code/thử chức năng).

## 3.5. Quyết định kỹ thuật và đánh đổi

- **MongoDB là nguồn gốc của cả hồ sơ lẫn quan hệ bạn bè** (collection `friendships`, không shard, `_id` = `"nhỏ-lớn"`). Neo4j là bản chiếu phục vụ truy vấn đồ thị, đồng bộ User qua Change Stream và dựng lại FRIEND bằng `sync/resync_friends.py`.
- **Neo4j chỉ 1 nút** (bản Community không có cluster): M1 hỏng thì tạm mất chức năng đồ thị (API trả 503), MongoDB vẫn ghi; dữ liệu không mất vì dựng lại được toàn bộ từ MongoDB (`sync.resync_users` + `sync.resync_friends`).
- **3 máy là mức tối thiểu**: chịu được hỏng đúng 1 máy; hỏng 2 máy thì mọi RS mất đa số, cụm chỉ còn đọc (nếu cho phép đọc secondary) hoặc ngừng.
- **Dev không bật xác thực** để dựng nhanh; cụm 3 máy (GĐ5) bật keyFile nội bộ + user `admin` (root) và `app` (readWrite socialdb), mật khẩu trong `docker/cluster.env`.
- **Thành viên ở node1 có priority 2** để PRIMARY nằm ở node1 khi đủ 3 máy (dễ quản trị); mất node1 thì node2/node3 tự bầu PRIMARY mới (đo được ~2 giây).
- **Thành viên RS quảng bá bằng tên `nodeX:cổng`**, tên ánh xạ sang IP qua `extra_hosts` → đổi IP không phải cấu hình lại replica set.
- Shard key hashed đổi lại khả năng truy vấn theo khoảng trên `authorId`/`postId` — chấp nhận được vì truy vấn chủ yếu là "bằng" theo một id.
