"""
查询执行器 - 安全执行 SQL 查询
"""
import time
import hashlib
import json
from typing import List, Dict, Any, Optional
from db.connector import DatabaseConnector, LocalCache


class QueryExecutor:
    """安全的查询执行器"""

    def __init__(self, connector: DatabaseConnector, cache=None):
        self.connector = connector
        # 兼容 LocalCache 和 CacheManager
        self.cache = cache if cache is not None else LocalCache()
        self._query_history: List[Dict] = []

    def execute(self, sql: str, params: dict = None,
                use_cache: bool = True, cache_ttl: int = 300) -> Dict[str, Any]:
        """
        执行查询并返回结果
        """
        query_hash = hashlib.md5(
            (sql + json.dumps(params or {}, sort_keys=True, default=str)).encode()
        ).hexdigest()

        # 检查缓存 - 兼容两种缓存接口
        if use_cache:
            cached = None
            if hasattr(self.cache, 'get_cached_result'):
                cached = self.cache.get_cached_result(query_hash, cache_ttl)
            elif hasattr(self.cache, 'get_cached'):
                cached = self.cache.get_cached(sql, cache_ttl)

            if cached is not None:
                self._log_query(sql, params, 0, True)
                return {
                    "success": True,
                    "data": cached,
                    "row_count": len(cached),
                    "exec_time_ms": 0,
                    "sql": sql,
                    "cached": True,
                }

        # 执行查询
        start_time = time.time()
        try:
            data = self.connector.execute_query(sql, params)
            exec_time = (time.time() - start_time) * 1000

            # 写入缓存
            if use_cache:
                if hasattr(self.cache, 'set_cached_result'):
                    self.cache.set_cached_result(query_hash, sql, data, exec_time)
                elif hasattr(self.cache, 'set_cached'):
                    self.cache.set_cached(sql, sql, data, exec_time)

            self._log_query(sql, params, exec_time, False)

            return {
                "success": True,
                "data": data,
                "row_count": len(data),
                "exec_time_ms": round(exec_time, 2),
                "sql": sql,
                "cached": False,
            }
        except Exception as e:
            exec_time = (time.time() - start_time) * 1000
            self._log_query(sql, params, exec_time, False, error=str(e))
            return {
                "success": False,
                "data": [],
                "row_count": 0,
                "exec_time_ms": round(exec_time, 2),
                "sql": sql,
                "cached": False,
                "error": str(e),
            }

    def _log_query(self, sql: str, params: dict, exec_time: float,
                   cached: bool, error: str = None):
        self._query_history.append({
            "sql": sql,
            "params": params,
            "exec_time_ms": exec_time,
            "cached": cached,
            "error": error,
            "timestamp": time.time(),
        })
        if len(self._query_history) > 100:
            self._query_history = self._query_history[-100:]

    def get_query_history(self, limit: int = 20) -> List[Dict]:
        return self._query_history[-limit:]

    def clear_cache(self):
        import os
        if os.path.exists(".agent_cache.db"):
            os.remove(".agent_cache.db")
            self.cache = LocalCache()
