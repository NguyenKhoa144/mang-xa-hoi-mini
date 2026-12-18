# Chạy Nhịp Cầu với một ứng dụng FastAPI

Trang web và các API dùng chung một cổng, một bộ kết nối MongoDB và Neo4j, cùng một tài liệu Swagger. MongoDB và Neo4j vẫn phải chạy. Nếu đã có dữ liệu S-42, giữ nguyên các container, volume và cấu hình đang hoạt động. Không cần nạp lại dữ liệu.

## 1. Chuẩn bị

Mở Ubuntu/WSL tại thư mục gốc của dự án. Cần Python từ 3.11. Nếu đã có `.venv` thì bỏ qua lệnh đầu. Không chép nguyên thư mục `.venv` từ một thư mục khác.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-demo.txt
python -m pytest -q tests
```

Các ca HTTP tiny và TV2 yêu cầu môi trường riêng nên có thể hiển thị `skipped`. Tuyệt đối không bật `MXH_TV2_TEST=1` trên bộ dữ liệu đang dùng để làm báo cáo. Các ca TV2 có thao tác xóa dữ liệu đồ thị.

## 2. Chọn đúng một lệnh chạy

Dừng phiên Uvicorn cũ bằng Ctrl+C nếu nó đang giữ cổng 8000. Chỉ một tiến trình được đồng bộ hồ sơ cho mỗi cặp MongoDB và Neo4j. Nếu nhóm đã có worker `python -m sync.sync_service`, chọn một trong hai cách sau.

- Dừng worker cũ rồi chạy lệnh tích hợp tương ứng bên dưới.
- Giữ worker cũ và đổi `MXH_SYNC=1` thành `MXH_SYNC=0` ở lệnh chạy ứng dụng.

Không dùng `--reload` hoặc nhiều worker khi bật đồng bộ tích hợp. Máy chủ chỉ phục vụ nội bộ ở 127.0.0.1. Ứng dụng dùng ID để mô phỏng người dùng và chưa có xác thực.

### Lite hoặc dev trên một máy

Dùng `.env` ở gốc dự án đang trỏ đến đúng MongoDB và Neo4j. Với Lite, `MONGO_URI` chỉ trỏ tới mongos đang chạy. Đảm bảo đã nạp cùng một tập hồ sơ trên hai hệ trước lần đồng bộ đầu tiên.

```bash
MXH_SYNC=1 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Cụm ba máy

Đảm bảo ba nút đã kết nối theo [hướng dẫn triển khai](deploy-3-may.md). Chọn một máy chạy ứng dụng. Tệp `docker/cluster.env` của máy đó phải đúng địa chỉ, cổng, tên cơ sở dữ liệu và thông tin tài khoản của cụm. Bộ khởi chạy sử dụng cả ba mongos và Neo4j tại máy 1.

```bash
MXH_SYNC=1 python scripts/cluster/python_env.py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở trình duyệt ngay trên máy chạy ứng dụng. Hai máy còn lại có thể chỉ chạy các dịch vụ cơ sở dữ liệu đã phân công. Không đưa bất kỳ tệp `.env`, `docker/cluster.env` hay keyfile nào vào Git.

## 3. Kiểm tra nhanh

| Địa chỉ trên máy chạy FastAPI | Nội dung |
|---|---|
| <http://127.0.0.1:8000/> | Giao diện Nhịp Cầu |
| <http://127.0.0.1:8000/docs> | Các nhóm API và nút thử truy vấn |
| <http://127.0.0.1:8000/sync/status> | Trạng thái luồng đồng bộ tích hợp |

Chọn **Truy vấn** để xem trạng thái. `watching` cho biết worker đang theo dõi thay đổi trên MongoDB. Trạng thái này chưa xác nhận mọi bản ghi trùng khớp. `starting` là đang khởi tạo, `retrying` là đang kết nối lại và `error` là đã dừng do lỗi. `disabled` chỉ cho biết worker trong tiến trình này đang tắt, không phản ánh worker ở một terminal hay máy khác.

Nếu cần kiểm tra bằng lệnh, giữ máy chủ chạy và mở terminal thứ hai tại cùng thư mục. Lệnh thứ hai sau đây chỉ gửi GET và kiểm tra các phương thức ghi trong OpenAPI. Nó không thay đổi dữ liệu.

```bash
source .venv/bin/activate
python scripts/kiem_tra_fastapi.py --uid 1 --require-sync
```

Nếu worker chạy riêng, bỏ `--require-sync`. Thay `1` bằng một ID có sẵn nếu dùng dữ liệu khác. Với bộ S-42 nguyên bản, chạy thêm `python scripts/kiem_tra_api_s.py` trước khi thử ghi. Script đối chiếu 20 bài và 20 gợi ý cho từng ID 1, 42 và 1000.

## 4. Thử chức năng

| Thao tác | Kết quả cần quan sát |
|---|---|
| Chọn ID và bấm **Xem** | Đổi người đang thao tác. Bảng tin lấy bài của bạn bè, không bao gồm bài của chính người đang xem. |
| **Đăng bài** | Bài mới xuất hiện ở **Cá nhân**. Bạn bè của tác giả có thể thấy bài trong bảng tin. |
| **Bình luận** rồi **Gửi** | Bình luận gắn đúng mã bài, kể cả bài tạo mới có ID chuỗi. Danh sách mặc định tải 20 bình luận đầu tiên. |
| Bấm dấu lưu và chọn **Đã lưu** | Trình duyệt lưu bản sao theo từng ID, kể cả bài đã lưu từ bản cũ. |
| **Kết nối** | Xem tối đa 100 ID bạn bè, tìm đường đi, xem 5 người có nhiều bạn nhất và thêm bạn. Có thể chọn nút thêm bạn ở từng gợi ý. |
| **Tạo hồ sơ**, **Cá nhân** | Tạo bằng ID mới, sửa tên hoặc xóa sau khi nhập lại đúng ID. Đợi hồ sơ đồng bộ rồi tải lại trước khi kết bạn. |
| **Truy vấn** | Xem tối đa 15 yêu cầu gần nhất của lượt xem, mã HTTP, thời gian và JSON phản hồi. |

Thử ghi trên dữ liệu thí nghiệm riêng. Đăng bài, bình luận, kết bạn và chỉnh hồ sơ đều thay đổi dữ liệu thật của cụm đã chọn. Khi xóa hồ sơ, bài và bình luận vẫn còn. Không dùng lại ID đã xóa. Nếu cần giữ nguyên bộ S-42, chỉ thử đọc trên bộ này.

## 5. Tương thích và xử lý lỗi

- `app.main:app` là điểm chạy chung. `app.minisocial:app` trỏ đến cùng đối tượng, bao gồm cả API ghi. Không khởi động cả hai.
- Giao diện sử dụng `/users/{user_id}/feed` và `/users/{user_id}/suggestions`, nhận danh sách và trường `mutualFriends`. Các lệnh kiểm thử TV3 và benchmark vẫn dùng `/feed/{uid}`, `/suggestions/{uid}` với `items` và `mutual`.
- Chỉ có một GET và một POST cho `/posts/{post_id}/comments`. GET mặc định trả danh sách theo TV2. Nếu mã cũ đọc `items`, thêm `?format=items` vào GET.
- Nếu chỉ thấy Swagger, mở đường dẫn gốc `/`. Nếu giao diện cũ còn trong bộ nhớ đệm, dùng Ctrl+F5. Nếu cổng bận, dừng phiên Uvicorn cũ của dự án.
- Nếu gặp HTTP 409 sau khi thêm hồ sơ, kiểm tra trạng thái đồng bộ và tải lại. Nếu gặp HTTP 503, kiểm tra Docker, địa chỉ, tài khoản và kết nối đến các CSDL. Khi Neo4j chưa hoạt động, có thể thử đọc bài trên mục **Cá nhân**.
- Nếu lần đầu đối chiếu thấy hồ sơ chỉ có bên Neo4j, luồng tích hợp sẽ dừng thay vì tự xóa các nút dư. Kiểm tra đúng cặp CSDL và [quy trình đồng bộ](backend-tv2.md) trước khi quyết định xử lý. Không dùng lệnh khôi phục hoặc nạp lại seed chỉ để sửa lỗi mở giao diện.
- Dùng Ctrl+C trong terminal Uvicorn để dừng cả máy chủ và luồng tích hợp. Không cần xóa volume Docker.
