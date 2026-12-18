# Nhật ký kiểm thử Nhịp Cầu trên một máy

**Nhóm 06 · CTH574T · 19/12/2026**

Giao diện và API cùng chạy trên `app.main:app`. Nhóm kiểm tra khả năng đọc dữ liệu S-42 trên cụm Lite, sau đó chuyển sang hai container riêng để thử ghi, xóa và khôi phục dữ liệu. Các phép thử dưới đây đều chạy trên một máy Windows 11 dùng Ubuntu qua WSL 2, Python 3.14.4, FastAPI 0.168.3 và pytest 9.2.0.

## 1. Đọc dữ liệu trên cụm Lite

MongoDB 8.0 sử dụng hai shard. Neo4j 5.26 Community lưu đồ thị bạn bè. Ứng dụng chạy ở cổng 8001.

| Phép kiểm tra | Kết quả quan sát |
|---|---|
| T4 · Quy mô và cấu trúc | 1.000 người dùng, 10.000 bài viết, 20.000 bình luận, 5.000 cặp bạn bè. Kiểm tra cấu trúc hồ sơ đạt. |
| T5 · Phân bố bài viết | rsA có 5.128 bài, rsB có 4.872 bài. |
| T5 · Phân bố bình luận | rsA có 10.113 bình luận, rsB có 9.887 bình luận. |
| T6 · Đối chiếu ID | MongoDB và Neo4j cùng có 1.000 người dùng. Số ID chênh lệch bằng 0. |
| Giao diện và API | Trang chủ và Swagger truy cập được. ID 1 nhận 20 bài, 20 gợi ý và đọc được bình luận của bài 10000. |
| Đường đi ngắn nhất | Ba lần gọi lại `GET /users/1/path/4` đều trả HTTP 200 và đường đi 1 → 3 → 4, dài 2 bước. |

Lần đầu khởi tạo đồng bộ, Neo4j báo hết thời gian chờ khi tạo ràng buộc. Nhóm tăng giới hạn cho từng truy vấn trong bước khởi tạo và đối chiếu theo lô từ 3 lên 60 giây. Sau khi khởi động lại, `GET /sync/status` trả về `watching`. Trạng thái này cho biết tiến trình đang theo dõi thay đổi. Việc đối chiếu dữ liệu được thực hiện riêng.

Giao diện từng báo Neo4j tạm thời không khả dụng khi tìm đường đi. Ba lần gọi lại API và lần thử lại trên giao diện đều thành công. Chưa xác định được nguyên nhân của lần lỗi này.

## 2. Kiểm thử T8, T9 và T10

Nhóm dùng MongoDB 8.0 với replica set một nút `rsTest` tại cổng 27027, cơ sở dữ liệu `mxh_test`, và Neo4j 5.26 Community tại cổng Bolt 7688. Trước khi thử, các collection nghiệp vụ, checkpoint và đồ thị đều trống.

Mỗi dòng dưới đây là một lượt chạy pytest riêng trong [tests/test_tv2.py](../../tests/test_tv2.py). Thời gian tính cho toàn bộ lượt chạy, bao gồm chuẩn bị và dọn dữ liệu. Không dùng các giá trị này để suy ra độ trễ của một truy vấn hoặc thời gian phục hồi riêng lẻ.

| Ca | Nội dung và kết quả | Thời gian pytest |
|---|---|---:|
| T8 · Đạt | Truy vấn đồ thị mẫu, kiểm tra bảng tin và gợi ý, kết bạn, đăng bài, bình luận và xử lý tác giả đã xóa. | 10,43 giây |
| T9 · Đạt | Dừng tiến trình đồng bộ, sửa, xóa và tạo hồ sơ. Sau khi khởi động lại, tiến trình tiếp tục từ checkpoint và đối chiếu hồ sơ không còn chênh lệch. | 4,77 giây |
| T10 · Đạt | Xóa các nút User của đồ thị thử nghiệm cùng các cạnh liên quan. Dựng lại hồ sơ rồi khôi phục đủ hai quan hệ FRIEND từ MongoDB. | 4,87 giây |

T9 điều khiển tiến trình đồng bộ độc lập. T10 kiểm tra quy trình dựng lại đồ thị từ dữ liệu nguồn. Chỉ chạy các ca này trên môi trường thử nghiệm trống vì T10 có thao tác xóa dữ liệu. Hướng dẫn nằm trong [tài liệu backend](../backend-tv2.md).

## 3. Kiểm tra trực tiếp qua giao diện

Nhóm chạy ứng dụng ở cổng 8002 với `MXH_SYNC=1` trên cặp cơ sở dữ liệu thử nghiệm. Nhóm tạo ba hồ sơ và thiết lập hai cặp bạn bè 1–2 và 2–3. ID 2 và ID 3 mỗi người đăng một bài. Nhóm quan sát cùng bảng tin của ID 1 trước và sau khi thêm quan hệ 1–3.

| Quan sát từ ID 1 | Trước khi kết bạn với ID 3 | Sau khi kết bạn với ID 3 |
|---|---|---|
| Danh sách bạn | ID 2 | ID 2 và ID 3 |
| Bài xuất hiện trên bảng tin | Bài của ID 2 | Bài của ID 2 và ID 3 |
| Gợi ý kết bạn | ID 3, có một bạn chung là ID 2 | Danh sách rỗng |
| Đường đi đến ID 3 | 1 → 2 → 3, dài 2 bước | 1 → 3, dài 1 bước |

| Thao tác khác | Kết quả |
|---|---|
| Bình luận | Bình luận tiếng Việt của ID 1 hiển thị dưới bài của ID 2 sau khi tải lại trang. |
| Đổi tên | API trả tên mới của ID 1. Truy vấn Cypher trực tiếp trên Neo4j trả cùng tên và vẫn đếm được hai bạn. |
| Lưu bài | Bài của ID 3 vẫn xuất hiện trong mục Đã lưu sau khi tải lại. Dữ liệu được lưu theo ID trong localStorage của trình duyệt. |
| Xóa hồ sơ tạm | ID 4 kết bạn với ID 1. Sau khi xóa ID 4, API trả 204 cho DELETE và 404 cho GET hồ sơ đó. Truy vấn xếp hạng chỉ còn ID 1, 2, 3 với hai bạn mỗi người. |

## 4. Phạm vi còn lại

Kết quả trên xác nhận các trường hợp đã thử tại một máy. Việc kết nối ba máy vật lý, kiểm tra khi một máy gặp sự cố và đo hiệu năng qua mạng cần có nhật ký riêng. Bộ ba hồ sơ thử giao diện và bộ S-42 dùng cho [phép đo Lite](../ket-qua/lite-s42/README.md) là hai tập dữ liệu khác nhau.
