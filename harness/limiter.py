"""
查询限制器 - 查询超时、行数限制、频率控制
"""
import time
import threading
from typing import Dict, Any
from config.settings import HarnessConfig


class QueryLimiter:
    """查询限制器"""

    def __init__(self, config: HarnessConfig = None):
        self.config = config or HarnessConfig()
        self._query_count: Dict[str, int] = {}  # 按分钟统计查询次数
        self._last_reset = time.time()

    def check_limits(self, sql: str) -> tuple:
        """
        检查查询限制

        Returns:
            (is_ok, modified_sql, warnings)
        """
        warnings = []

        # 1. 检查频率限制
        if not self._check_rate_limit():
            return False, sql, ["查询频率过高，请稍后再试"]

        # 2. 添加行数限制
        modified_sql = self._add_row_limit(sql)

        # 3. 检查超时风险
        timeout_risk = self._check_timeout_risk(sql)
        if timeout_risk:
            warnings.append(timeout_risk)

        return True, modified_sql, warnings

    def _check_rate_limit(self) -> bool:
        """检查频率限制（每分钟最多60次查询）"""
        now = time.time()
        if now - self._last_reset > 60:
            self._query_count = {}
            self._last_reset = now

        minute_key = str(int(now // 60))
        count = self._query_count.get(minute_key, 0)
        if count >= 60:
            return False

        self._query_count[minute_key] = count + 1
        return True

    def _add_row_limit(self, sql: str) -> str:
        """自动添加行数限制"""
        sql_upper = sql.upper().strip()
        if "LIMIT" in sql_upper:
            return sql

        # 对于 SELECT 语句添加 LIMIT
        if sql_upper.startswith("SELECT"):
            return f"{sql.rstrip(';')} LIMIT {self.config.max_rows}"

        return sql

    def _check_timeout_risk(self, sql: str) -> str:
        """检查超时风险"""
        sql_upper = sql.upper()
        risk_factors = []

        if "CROSS JOIN" in sql_upper:
            risk_factors.append("CROSS JOIN")
        if sql_upper.count("JOIN") > 3:
            risk_factors.append("多表关联")
        if "LIKE '%" in sql_upper:
            risk_factors.append("全模糊匹配")
        if "GROUP BY" in sql_upper and sql_upper.count(",") > 5:
            risk_factors.append("多维度分组")

        if risk_factors:
            return f"查询可能较慢（{', '.join(risk_factors)}），已设置 {self.config.query_timeout}s 超时"

        return ""

    def get_stats(self) -> Dict[str, Any]:
        """获取查询统计"""
        now = time.time()
        minute_key = str(int(now // 60))
        return {
            "queries_this_minute": self._query_count.get(minute_key, 0),
            "max_rows": self.config.max_rows,
            "timeout": self.config.query_timeout,
        }
