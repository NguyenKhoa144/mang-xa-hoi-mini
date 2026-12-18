# Backend TV2

Từ thư mục gốc repo, dùng Python 3.11 trở lên. Khởi tạo MongoDB và Neo4j theo README trước khi chạy ứng dụng. API và worker dùng chung `.env`. Khi ráp LAN, dùng URI chứa cả ba mongos với `authSource=admin&w=majority` và trỏ `NEO4J_URI` tới máy M1 theo [hướng dẫn node2](huong-dan-TV2-TV3.md).

```bash
python -m pip install -r requirements-demo.txt
MXH_SYNC=1 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở [Nhịp Cầu](http://127.0.0.1:8000/) và [Swagger](http://127.0.0.1:8000/docs). Lệnh trên đã chạy đồng bộ hồ sơ trong ứng dụng. Chỉ khi muốn chạy dịch vụ đồng bộ độc lập mới bỏ `MXH_SYNC=1` và chạy `python -m sync.sync_service` ở terminal khác. Xem [hướng dẫn vận hành](nhip-cau.md).

| Nhóm | Endpoint |
|---|---|
| Hồ sơ | `POST/GET/PATCH/DELETE /users/{user_id}` |
| Bài viết | `POST /posts`, `GET /users/{user_id}/posts` |
| Bình luận | `POST/GET /posts/{post_id}/comments` |
| Quan hệ | `PUT /users/{user_id}/friends/{other_id}`, `GET /users/{user_id}/friends` |
| Đồ thị | `GET /users/{user_id}/path/{other_id}`, `GET /graph/most-friends` |
| Đề xuất và bảng tin | `GET /users/{user_id}/suggestions`, `GET /users/{user_id}/feed` |

Tạo và sửa hồ sơ gửi JSON `{"username":"an"}`. ID hồ sơ là số nguyên dương do phía gọi cấp, giữ cố định trong vòng đời của người dùng và tránh dùng lại ID đã xoá. Bài viết và bình luận nhận `{"authorId":1,"content":"Xin chào"}` và trả ID dạng chuỗi. Với dữ liệu seed, lưu `createdAt` dạng BSON Date và dùng cùng giá trị, cùng kiểu `postId` cho bài viết và bình luận. Với bài cũ chỉ có `_id`, dùng giá trị đó làm ID bài và khoá bình luận.

Ba luồng kết hợp hai CSDL gồm kết bạn, gợi ý kết bạn và bảng tin. Bảng tin xét tối đa 500 bạn theo thứ tự `userId`, sắp bài mới trước. Khi Neo4j tạm ngừng, API đồ thị trả 503, API bài viết và bình luận vẫn dùng MongoDB. Khi hồ sơ cần truy vấn chưa có node Neo4j, ba luồng này trả 409. Khi xoá hồ sơ, bài viết và bình luận vẫn hiển thị dưới tên “Người dùng đã xoá”.

## Đồng bộ và phục hồi

Ở lần khởi tạo chưa có checkpoint, tiến trình tích hợp sẽ báo lỗi khi Neo4j có ID ngoài tập người dùng MongoDB để nhóm kiểm tra lại cấu hình trước khi dọn dữ liệu. Chế độ độc lập của TV2 có quy trình khôi phục riêng như sau.

Nếu đã nạp dữ liệu mẫu vào Neo4j, hãy nạp tập hồ sơ tương ứng vào MongoDB trước khi bật worker lần đầu. Worker đối chiếu hồ sơ ở lần đầu, xoá node mồ côi và theo dõi Change Stream trên `users`. MongoDB lưu checkpoint trong `sync_checkpoints` sau khi Neo4j đã ghi xong. Worker có thể xử lý lại một sự kiện sau khi bị dừng đột ngột. Giữ `userId` là số nguyên và bất biến trong cả dữ liệu seed.

Khi cần sửa lệch hoặc checkpoint đã nằm ngoài lịch sử oplog, dừng worker, xác nhận đang kết nối đúng hai CSDL, rồi chạy:

```bash
python -m sync.check_consistency
python -m sync.resync_users
python -m sync.sync_service
```

`check_consistency` thoát mã 1 khi `userId` hoặc `username` lệch. `resync_users` lấy MongoDB làm nguồn gốc và xoá node User cùng các cạnh của user vắng mặt trong MongoDB. Các quan hệ giữa những user vẫn tồn tại được giữ lại. Nếu mất dữ liệu Neo4j, khôi phục quan hệ từ bản sao lưu hoặc CSV của nhóm.

## Quan hệ bạn bè: MongoDB là nguồn gốc

`PUT /users/{user_id}/friends/{other_id}` ghi cặp bạn vào collection `friendships` của MongoDB (`_id` = `"nhỏ-lớn"`, `w:"majority"`, 3 bản sao) rồi mới tạo cạnh `FRIEND` trong Neo4j. Xoá hồ sơ thì xoá luôn các cặp bạn của người đó. Neo4j vì vậy chỉ là bản chiếu để truy vấn đồ thị: mất dữ liệu Neo4j thì dựng lại hoàn toàn từ MongoDB.

```bash
python -m sync.resync_users                                         # User
python -m sync.resync_friends                                       # FRIEND từ friendships
python -m sync.resync_friends --import-csv seed/out/S-42/friendships.csv   # lần đầu, đưa cặp bạn của bộ seed vào MongoDB
python -m sync.resync_friends --prune                               # xoá cạnh Neo4j không có trong MongoDB
```

`resync_friends` in số cạnh còn thiếu/thừa và thoát mã 1 nếu còn thiếu. Kiểm thử T10 trong `tests/test_tv2.py` xoá sạch Neo4j rồi dựng lại.

## Kiểm thử và đo bảng tin

Tắt ứng dụng đang bật đồng bộ và dịch vụ đồng bộ ngoài trước khi kiểm thử. Dùng cụm thử riêng có sẵn sharding và Neo4j trống. Test sẽ ghi và dọn dữ liệu mẫu, đồng thời thực sự dừng và khởi động lại worker.

```bash
python -m pip install pytest httpx
MXH_TV2_TEST=1 python -m pytest -q tests/test_tv2.py
python -m benchmark.feed --user-id 1
```

PowerShell đặt `$env:MXH_TV2_TEST = "1"` trước khi chạy pytest. Phép đo feed dùng 5 lượt làm nóng và 30 lượt đo HTTP, xuất median và p95. Kế hoạch v3 giao TV2 đo Q6 nhưng chưa ghi nội dung Q6. Dùng phép đo này như kết quả thử cho bảng tin trong lúc chờ nhóm đối chiếu Sổ tay §10.

Kết quả kiểm thử cục bộ nằm trong [nhật ký TV2](test-log/TV2_backend_local_20261206.md).
