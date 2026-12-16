# Độ trễ đọc một bài viết trên MongoDB Lite

**CTH574T · Nhóm 06 · Đại học Cần Thơ**

Ba cấu hình cùng đọc bài viết số 1. Cấu hình A trả kết quả nhanh nhất. Khi đi qua `mongos`, trung vị của B và C lần lượt bằng 2,01 và 1,97 lần trung vị của A trong thí nghiệm này.

![Độ trễ truy vấn MongoDB trên một máy](Bieu_do_S42_270_mau.png)

| Cấu hình | Bộ lọc | Định tuyến | Số mẫu | Trung vị (ms) | P95 (ms) |
| --- | --- | --- | ---: | ---: | ---: |
| A | `_id = 1` | MongoDB độc lập | 90 | 0,380975 | 0,428296 |
| B | `_id = 1, authorId = 6` | rsB | 90 | 0,767248 | 0,874252 |
| C | `_id = 1` | rsA và rsB | 90 | 0,748849 | 0,853433 |

## Phương pháp

Cụm Lite chạy trên một máy bằng Docker Desktop và WSL2. Bộ S-42 có 1.000 người dùng, 10.000 bài viết và 20.000 bình luận. A dùng MongoDB độc lập tạm thời trên máy khách. B và C dùng hai shard có khóa phân mảnh băm theo authorId. Cả ba đợt đều ghi nhận cùng đường định tuyến trong winningPlan của từng cấu hình.

Mỗi đợt chạy lần lượt A, B và C. Với từng cấu hình, bỏ 5 lượt làm nóng và lấy 30 lượt đo thành công. Chương trình tính thời gian gọi find_one và kiểm tra bài trả về. Sau ba đợt có 270 lượt đo và 45 lượt làm nóng. Với mỗi cấu hình, sắp xếp 90 mẫu tăng dần, lấy trung bình mẫu thứ 45 và 46 làm trung vị và lấy mẫu thứ 86 làm P95.

## Nhận xét

Trung vị của C thấp hơn B 0,018399 ms (khoảng 2,40%). P95 của C thấp hơn B ở đợt 1 và 3, cao hơn B ở đợt 2. Hai câu truy vấn khác cả điều kiện lọc và cách định tuyến. Mỗi đợt lặp lại cùng bài theo một thứ tự cố định nên bộ nhớ đệm và trạng thái máy có thể ảnh hưởng đến kết quả. Chưa thể suy rộng rằng truy vấn qua hai shard luôn nhanh hơn. Phép đo này chưa đánh giá độ trễ giữa ba máy vật lý hoặc truy vấn ghép với Neo4j.

## Minh chứng

- [Kết quả gộp](tong_hop.csv) và [9 lượt chạy theo đợt](tung_dot.csv).
- [Bản tóm tắt một trang](Benchmark_S42_270_mau.pdf).
- Trên máy giữ các tệp samples.csv gốc trong benchmark/results, từ thư mục gốc chạy `python docs/ket-qua/lite-s42/doi_chieu.py` để kiểm tra các con số. Script chỉ đọc dữ liệu gốc của ba đợt ghi trong bảng.
- Để thực hiện thí nghiệm mới, dùng cụm Lite có bộ S-42, cấu hình kết nối trong .env và chạy `python benchmark/do_abc.py` ba lần. Mỗi đợt mới có mã khác và thời gian đo có thể thay đổi.
