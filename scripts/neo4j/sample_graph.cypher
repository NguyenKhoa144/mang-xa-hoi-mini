// Đồ thị mẫu 6 node để kiểm tra Neo4j (GĐ2). Dùng userId 900001..900006 để không đụng dữ liệu thật.
// FRIEND lưu 1 chiều (id nhỏ -> id lớn), truy vấn không xét chiều.
UNWIND [
  {id:900001, name:'an'}, {id:900002, name:'binh'}, {id:900003, name:'chi'},
  {id:900004, name:'dung'}, {id:900005, name:'em'}, {id:900006, name:'giang'}
] AS r
MERGE (u:User {userId: r.id}) SET u.username = 'sample_' + r.name;

UNWIND [[900001,900002],[900001,900003],[900002,900003],[900002,900004],[900003,900005],[900004,900006]] AS p
MATCH (a:User {userId: p[0]}), (b:User {userId: p[1]})
MERGE (a)-[:FRIEND]-(b);

// 1) Bạn của 900001 (mong đợi: 900002, 900003)
MATCH (:User {userId:900001})-[:FRIEND]-(f) RETURN 'ban_cua_1' AS kiem_tra, collect(f.userId) AS ket_qua;

// 2) Gợi ý bạn (bạn của bạn, chưa là bạn) cho 900001 (mong đợi: 900004 có 1 bạn chung, 900005 có 1 bạn chung)
MATCH (me:User {userId:900001})-[:FRIEND]-(f)-[:FRIEND]-(s)
WHERE s <> me AND NOT (me)-[:FRIEND]-(s)
RETURN 'goi_y_cho_1' AS kiem_tra, s.userId AS goi_y, count(DISTINCT f) AS ban_chung ORDER BY goi_y;

// 3) Đường ngắn nhất 900001 -> 900006 (mong đợi: 3 cạnh qua 900002, 900004)
MATCH p = shortestPath((:User {userId:900001})-[:FRIEND*..6]-(:User {userId:900006}))
RETURN 'duong_1_6' AS kiem_tra, [n IN nodes(p) | n.userId] AS ket_qua, length(p) AS so_canh;

// 4) Thử ràng buộc unique: tạo trùng userId phải bị từ chối (chạy riêng trong init-neo4j.sh)
