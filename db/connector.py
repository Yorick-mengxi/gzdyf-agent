"""
数据库连接器 - 支持 MySQL + SQLite 缓存
"""
from contextlib import contextmanager
from typing import Optional, List, Dict, Any
from urllib.parse import quote_plus
import sqlalchemy as sa
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.pool import QueuePool
import apsw
import json
import time

from config.settings import DatabaseConfig


class DatabaseConnector:
    """MySQL 数据库连接器"""

    def __init__(self, config: DatabaseConfig = None):
        self.config = config or DatabaseConfig()
        self._engine = None
        self._inspector = None
        self._table_cache = None

    @property
    def engine(self):
        if self._engine is None:
            # URL编码密码中的特殊字符（如 @ # % 等）
            encoded_password = quote_plus(self.config.password)
            url = (
                f"mysql+pymysql://{self.config.user}:{encoded_password}"
                f"@{self.config.host}:{self.config.port}/{self.config.database}"
                f"?charset={self.config.charset}"
            )
            self._engine = create_engine(
                url,
                poolclass=QueuePool,
                pool_size=self.config.pool_size,
                pool_recycle=self.config.pool_recycle,
                connect_args={"connect_timeout": self.config.connect_timeout},
                echo=False,
            )
        return self._engine

    @property
    def inspector(self):
        if self._inspector is None:
            self._inspector = inspect(self.engine)
        return self._inspector

    def test_connection(self) -> Dict[str, Any]:
        """测试数据库连接"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text("SELECT 1 AS ok"))
                row = result.fetchone()
                return {"connected": True, "message": "数据库连接成功"}
        except Exception as e:
            return {"connected": False, "message": str(e)}

    def get_tables(self) -> List[str]:
        """获取所有表名"""
        if self._table_cache is None:
            self._table_cache = self.inspector.get_table_names()
        return self._table_cache

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """获取表结构"""
        columns = self.inspector.get_columns(table_name)
        pk = self.inspector.get_pk_constraint(table_name)
        pk_cols = set(pk.get("constrained_columns", []))
        fks = self.inspector.get_foreign_keys(table_name)

        schema = []
        for col in columns:
            schema.append({
                "name": col["name"],
                "type": str(col["type"]),
                "nullable": col.get("nullable", True),
                "is_primary_key": col["name"] in pk_cols,
                "default": str(col.get("default")) if col.get("default") else None,
                "comment": col.get("comment", ""),
            })
        return schema

    def get_all_schemas(self) -> Dict[str, List[Dict]]:
        """获取所有表的结构"""
        tables = self.get_tables()
        return {t: self.get_table_schema(t) for t in tables}

    @contextmanager
    def session(self):
        """获取数据库会话上下文"""
        with self.engine.connect() as conn:
            yield conn

    def execute_query(self, sql: str, params: dict = None) -> List[Dict]:
        """执行查询并返回字典列表"""
        with self.engine.connect() as conn:
            result = conn.execute(text(sql), params or {})
            if result.returns_rows:
                columns = list(result.keys())
                return [dict(zip(columns, row)) for row in result.fetchall()]
            return []

    def execute_raw(self, sql: str, params: dict = None):
        """执行原始SQL（不返回结果集）"""
        with self.engine.connect() as conn:
            return conn.execute(text(sql), params or {})

    def refresh_schema_cache(self):
        """刷新表结构缓存"""
        self._table_cache = None
        self._inspector = None


class LocalCache:
    """本地 SQLite 缓存，用于存储查询结果和优化数据"""

    def __init__(self, db_path: str = ".agent_cache.db"):
        self.conn = apsw.Connection(db_path)
        self._init_tables()

    def _init_tables(self):
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS query_cache (
                query_hash TEXT PRIMARY KEY,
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
                rating INTEGER,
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

    def get_cached_result(self, query_hash: str, ttl: int = 300) -> Optional[List[Dict]]:
        """获取缓存结果"""
        cursor = self.conn.cursor()
        row = list(cursor.execute(
            "SELECT result_json, created_at FROM query_cache WHERE query_hash = ?",
            (query_hash,)
        ))
        if row:
            result_json, created_at = row[0]
            if time.time() - created_at < ttl:
                cursor.execute(
                    "UPDATE query_cache SET hit_count = hit_count + 1 WHERE query_hash = ?",
                    (query_hash,)
                )
                return json.loads(result_json)
        return None

    def set_cached_result(self, query_hash: str, sql: str, result: List[Dict], exec_time_ms: float):
        """设置缓存"""
        cursor = self.conn.cursor()
        cursor.execute(
            """INSERT OR REPLACE INTO query_cache 
               (query_hash, sql, result_json, row_count, exec_time_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (query_hash, sql, json.dumps(result, default=str), len(result), exec_time_ms, time.time())
        )

    def log_feedback(self, query_hash: str, rating: int, comment: str = ""):
        """记录用户反馈"""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO feedback_log (query_hash, rating, comment, created_at) VALUES (?, ?, ?, ?)",
            (query_hash, rating, comment, time.time())
        )

    def save_optimization_pattern(self, name: str, original: str, optimized: str):
        """保存优化模式"""
        cursor = self.conn.cursor()
        cursor.execute(
            """INSERT OR REPLACE INTO optimization_patterns 
               (pattern_name, original_query, optimized_query, created_at)
               VALUES (?, ?, ?, ?)""",
            (name, original, optimized, time.time())
        )

    def get_optimization_patterns(self) -> List[Dict]:
        """获取所有优化模式"""
        cursor = self.conn.cursor()
        return [
            {"name": r[0], "original": r[1], "optimized": r[2], "success": r[3]}
            for r in cursor.execute(
                "SELECT pattern_name, original_query, optimized_query, success_count FROM optimization_patterns"
            )
        ]
