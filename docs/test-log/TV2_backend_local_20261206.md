# Nhật ký TV2 tại máy Windows — 06/12/2026

Môi trường: Python 3.11, MongoDB 8.0, Neo4j 5.26.0, cụm riêng chạy `compose.lite.yml` với một mongos và hai shard.

| Bài | Kết quả |
|---|---|
| T7 | `explain()` báo `SINGLE_SHARD` khi lọc bài theo `authorId` và `SHARD_MERGE` khi lọc theo `content`. |
| T8 | Bốn truy vấn Cypher khớp đồ thị mẫu 6 node. Bảng tin đúng danh sách bạn bè và sắp mới trước. Gợi ý loại người đã là bạn. Sau khi xoá hồ sơ, bài viết và bình luận hiển thị “Người dùng đã xoá”. |
| T9 | Hồ sơ chờ đồng bộ trả HTTP 409. Dừng worker, tạo/sửa/xoá hồ sơ rồi khởi động lại. Neo4j bắt kịp từ checkpoint, quan hệ của người bị xoá được dọn và script đối chiếu báo chênh lệch bằng 0. |
| T14 | Dừng container Neo4j khoảng một lượt kiểm thử. Truy vấn bạn bè trả HTTP 503 sau 2,063 giây, API đăng bài vẫn trả 201 và sửa hồ sơ trả 200. Bật Neo4j lại, worker tự phục hồi, chênh lệch hồ sơ bằng 0 và quan hệ bạn bè còn nguyên. |

Đo thử bảng tin qua HTTP với 2 hồ sơ, 1 quan hệ bạn bè, 30 bài viết và giới hạn mặc định 20 bài. 5 lượt làm nóng, 30 lượt đo. Median **32,732 ms**, p95 **72,872 ms**. Đây là phép đo trên dữ liệu nhỏ tại một máy.

T1 và T11–T13 trên ba máy thật vẫn cần chạy khi nhóm ráp cụm LAN.
