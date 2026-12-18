# Kiểm thử tích hợp và đo độ trễ

Chạy từ thư mục gốc trên Python 3.11 trở lên, Docker đang chạy. Dùng môi trường ảo.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-demo.txt
python -m pytest -q tests
python scripts/kiem_tra_tiny.py
```

Các bài kiểm thử HTTP trong test_tv3_api.py mặc định được bỏ qua khi chưa có TV3_API_SPEC. Lệnh cuối tự tạo hai container riêng, nạp tiny-42 và chạy lại hai bài này trên API cục bộ. Container tạm được dừng sau kiểm thử. Bước này kiểm tra logic tích hợp với MongoDB đơn và Neo4j, chưa kiểm tra phân mảnh.

## Cụm chính

Dựng cụm theo [hướng dẫn triển khai](deploy-3-may.md). Trình chạy python_env.py đọc cấu hình KEY=VALUE trong docker/cluster.env, dùng tài khoản ứng dụng qua ba mongos và Neo4j trên máy 1, cổng Bolt mặc định 7687. Nếu đang dùng cụm lite hoặc dev với cấu hình trong .env, bỏ phần scripts/cluster/python_env.py ở các lệnh dưới đây. Với lite, MONGO_URI chỉ trỏ tới mongos đang chạy.

Chỉ nạp trên cụm thí nghiệm mới, một lần từ một máy. Nếu đã có S-42, bắt đầu bằng xác minh. Khi cần tái tạo quan hệ từ bộ S-42 đang có, chạy seed/run.py --size S --seed 42 không kèm --load để sinh lại CSV trước khi nạp đồ thị.

```bash
python scripts/cluster/python_env.py seed/run.py --size S --seed 42 --load
python scripts/cluster/python_env.py seed/load_neo4j.py --friends-csv seed/out/S-42/friendships.csv
```

Xác minh trên cụm ổn định. Để kiểm tra phân bố, đặt TV3_MONITOR_URI của tài khoản giám sát được phép đọc thống kê trên chính cụm này nếu tài khoản ứng dụng thiếu quyền.

```bash
python scripts/cluster/python_env.py seed/verify_tv3.py --size S --seed 42
python scripts/cluster/python_env.py seed/verify_tv3.py --size S --seed 42 --distribution
python scripts/cluster/python_env.py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở http://127.0.0.1:8000/ để xem Nhịp Cầu. Nhập mã người dùng rồi chọn Xem để đổi bảng tin. Tên tác giả của bài và bình luận được tra từ hồ sơ MongoDB. Lệnh kiểm thử này để đồng bộ tích hợp ở trạng thái tắt. Khi cần thử tạo và sửa hồ sơ, xem [cách bật đồng bộ trên một máy](nhip-cau.md). Mục Bình luận đọc tối đa 20 bình luận đầu tiên từ MongoDB bằng postId. Mục Đã lưu chỉ lưu trên trình duyệt hiện tại theo từng mã người dùng. Không dùng tính năng này cho dữ liệu riêng tư trên máy dùng chung.

Mục Truy vấn ghi lại phản hồi của lượt xem hiện tại. Số mili giây trên giao diện là thời gian phản hồi phía trình duyệt. Dùng công cụ đo ở phần sau để so sánh hiệu năng. Swagger tại http://127.0.0.1:8000/docs vẫn dùng để thử API.

Trong terminal khác, chạy hai truy vấn dưới đây.

```bash
curl -fsS http://127.0.0.1:8000/feed/1
curl -fsS http://127.0.0.1:8000/suggestions/1
.venv/bin/python scripts/kiem_tra_api_s.py
```

| Đường dẫn | Cách ghép hai nguồn dữ liệu | Đáp án cho tiny-42 |
| --- | --- | --- |
| /feed/1 | Neo4j lấy bạn trực tiếp, MongoDB lọc theo authorId và xếp bài mới trước | postId 8, 7, 6, 5 |
| /suggestions/1 | Neo4j đếm bạn chung ở bậc hai và loại bạn trực tiếp, MongoDB bổ sung username | userId 4 và 5 |

Đáp án tiny chỉ dành cho 6 người dùng. Với bộ S, script trên đối chiếu thứ tự bài viết, tác giả, gợi ý, số bạn chung và tên cho người dùng 1, 42 và 1000 với bộ sinh S-42. Tắt API bằng Ctrl+C sau khi kiểm tra. Dùng chế độ --manual trong scripts/cluster/failover.sh từ máy 2 để kiểm thử riêng trên ba máy. Nếu máy 1 dừng cả Neo4j, chức năng dùng đồ thị có thể trả 503 dù MongoDB vẫn ghi được. Sau khôi phục, chạy lại hai truy vấn và kiểm đếm. Tài khoản không có trong MongoDB trả 404. Thiếu một số hồ sơ đối ứng trả 409.

## Độ trễ đọc bài viết

```bash
python scripts/cluster/python_env.py benchmark/do_abc.py
```

Lệnh cần Docker cục bộ để tạo MongoDB độc lập tạm thời cho A. Cụm B và C chỉ được đọc. Không chạy đồng thời với phép thử lỗi. Thư mục benchmark/results/abc-…/summary chứa bench.csv và latency.svg. Từng tệp A.log, B.log, C.log chỉ đến thư mục chứa samples.csv và thông tin môi trường của lượt đo.

| Cấu hình | Điều kiện truy vấn | Nơi thực hiện |
| --- | --- | --- |
| A | _id = 1 | Một mongod cục bộ |
| B | _id = 1 và authorId = 6 | mongos định tuyến tới một shard |
| C | _id = 1 | mongos hỏi cả hai shard |

So sánh trung vị và p95 tính bằng mili giây trên 30 lượt đo sau 5 lượt làm nóng. Ghi lại vị trí máy khách, cấu hình máy, loại mạng và phiên bản máy chủ. B thêm một điều kiện lọc. Chi phí mạng, bộ nhớ đệm và kế hoạch truy vấn đều có thể ảnh hưởng kết quả. Phép đo này chỉ phản ánh một truy vấn MongoDB.

## Độ trễ API ghép hai CSDL và ghi theo write concern

Khi API đang chạy trên cụm đã nạp S-42:

```bash
python scripts/cluster/python_env.py benchmark/do_tich_hop.py
```

Kết quả nằm trong `benchmark/results/tich-hop-…/summary.csv`. Kết quả đã đo trên cụm dev: [docs/ket-qua/dev-s42](ket-qua/dev-s42/README.md).
