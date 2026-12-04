// Lược đồ Neo4j (TV1). Chạy lại được.
// Khoá liên kết với MongoDB: userId (int, từ 1)
CREATE CONSTRAINT user_userId_unique IF NOT EXISTS
FOR (u:User) REQUIRE u.userId IS UNIQUE;
