# API ghép hai CSDL và độ trễ ghi trên cụm dev (S-42)

Cụm dev một máy (`compose.dev.yml`): 9 mongod (cfgRS, rsA, rsB mỗi RS 3 thành viên) + 3 mongos + Neo4j 5.26, MongoDB 8.0.40, Linux x86_64, ngày 17/12/2026. Bộ S-42 (1.000 người dùng, 10.000 bài viết, 20.000 bình luận, 5.000 cặp bạn). API `app.minisocial` chạy cùng máy, kết nối qua cả 3 mongos.

Lệnh: `python benchmark/do_tich_hop.py`, chạy 3 đợt. Mỗi phép HTTP: 5 lượt làm nóng rồi 30 lượt đo cho mỗi userId 1, 42, 1000 (90 mẫu/đợt). Ghi: 5 lượt làm nóng rồi 90 lần `insert_one` vào collection tạm, xoá sau khi đo.

| Phép đo | Trung vị đợt 1 / 2 / 3 (ms) | P95 đợt 1 / 2 / 3 (ms) |
| --- | --- | --- |
| GET /feed/{uid} | 13,5 / 10,1 / 14,5 | 23,5 / 22,1 / 26,4 |
| GET /suggestions/{uid} | 13,1 / 12,3 / 11,6 | 21,6 / 16,6 / 20,7 |
| insert w:1 | 1,35 / 1,77 / 1,59 | 2,70 / 3,57 / 4,78 |
| insert w:"majority" | 3,11 / 2,79 / 4,16 | 6,03 / 5,29 / 8,22 |

Số liệu từng đợt: [tung_dot.csv](tung_dot.csv). `explain()` của truy vấn bảng tin (`authorId $in` 10 người bạn) cho `SHARD_MERGE_SORT` trên rsA và rsB; với 1 authorId cho `SINGLE_SHARD`.

Đây là số đo trên một máy: các bản sao không cách nhau qua mạng thật, nên chênh lệch w:1 và w:majority trên 3 máy LAN sẽ lớn hơn.
