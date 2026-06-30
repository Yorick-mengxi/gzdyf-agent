"""
本地 SQLite 缓存 - 查询结果缓存、反馈记录、优化模式存储
"""
import apsw
import json
import time
import hashlib
from typing import List, Dict, Optional


class CacheManager:
    """缓存管理器"""

    def __init__(self, db_path: str = ".agent_cache.db"):
        self.db_path = db_path
        self.conn = apsw.Connection(db_path)
        self._init_tables()

    def _init_tables(self):
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS query_cache (
                query_hash TEXT PRIMARY KEY,
                natural_query TEXT,
                sql TEXT NOT NULL,
                result_json TEXT,
                row_count INTEGER,
                exec_time_ms REAL,
                created_at REAL,
                hit_count INTEGER DEFAULT 1
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS feedback_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_hash TEXT,
                rating INTEGER CHECK(rating BETWEEN 1 AND 5),
                comment TEXT,
                created_at REAL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS optimization_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern_name TEXT UNIQUE,
                original_query TEXT,
                optimized_query TEXT,
                success_count INTEGER DEFAULT 0,
                created_at REAL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_snapshot (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                table_name TEXT,
                columns_json TEXT,
                captured_at REAL
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_query_hash ON query_cache(query_hash)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_query ON feedback_log(query_hash)"
        )

    def hash_query(self, natural_query: str) -> str:
        return hashlib.md5(natural_query.encode()).hexdigest()

    def get_cached(self, natural_query: str, ttl: int = 300) -> Optional[List[Dict]]:
        h = self.hash_query(natural_query)
        cursor = self.conn.cursor()
        rows = list(cursor.execute(
            "SELECT result_json, created_at FROM query_cache WHERE query_hash = ?", (h,)
        ))
        if rows:
            result_json, created_at = rows[0]
            if time.time() - created_at < ttl:
                cursor.execute(
                    "UPDATE query_cache SET hit_count = hit_count + 1 WHERE query_hash = ?", (h,)
                )
                return json.loads(result_json) if result_json else None
        return None

    def set_cached(self, natural_query: str, sql: str,
                   result: List[Dict], exec_time_ms: float):
        h = self.hash_query(natural_query)
        cursor = self.conn.cursor()
        cursor.execute(
            """INSERT OR REPLACE INTO query_cache 
               (query_hash, natural_query, sql, result_json, row_count, exec_time_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (h, natural_query, sql, json.dumps(result, default=str),
             len(result), exec_time_ms, time.time())
        )

    def log_feedback(self, natural_query: str, rating: int, comment: str = ""):
        h = self.hash_query(natural_query)
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO feedback_log (query_hash, rating, comment, created_at) VALUES (?, ?, ?, ?)",
            (h, rating, comment, time.time())
        )

    def get_feedback_stats(self) -> Dict:
        cursor = self.conn.cursor()
        rows = list(cursor.execute(
            "SELECT AVG(rating), COUNT(*) FROM feedback_log"
        ))
        if rows and rows[0][0]:
            return {"avg_rating": round(rows[0][0], 2), "total": rows[0][1]}
        return {"avg_rating": 0, "total": 0}

    def save_pattern(self, name: str, original: str, optimized: str):
        cursor = self.conn.cursor()
        cursor.execute(
            """INSERT OR REPLACE INTO optimization_patterns 
               (pattern_name, original_query, optimized_query, created_at)
               VALUES (?, ?, ?, ?)""",
            (name, original, optimized, time.time())
        )

    def get_patterns(self) -> List[Dict]:
        cursor = self.conn.cursor()
        return [
            {"name": r[0], "original": r[1], "optimized": r[2], "success": r[3]}
            for r in cursor.execute(
                "SELECT pattern_name, original_query, optimized_query, success_count FROM optimization_patterns"
            )
        ]

    def clear_expired(self, ttl: int = 3600):
        """清理过期缓存"""
        cursor = self.conn.cursor()
        cutoff = time.time() - ttl
        cursor.execute("DELETE FROM query_cache WHERE created_at < ?", (cutoff,))
