"""
SQL 防火墙 - SQL注入检测与安全防护
"""
import re
from typing import List, Tuple, Optional
from config.settings import HarnessConfig


class SQLFirewall:
    """SQL 安全防火墙"""

    def __init__(self, config: HarnessConfig = None):
        self.config = config or HarnessConfig()
        self._compile_patterns()

    def _compile_patterns(self):
        """编译危险模式正则"""
        self._forbidden_patterns = []
        for keyword in self.config.forbidden_keywords:
            # 匹配独立的关键词（不匹配作为表名/字段名一部分的情况）
            pattern = re.compile(
                rf'\b{re.escape(keyword)}\b',
                re.IGNORECASE
            )
            self._forbidden_patterns.append((keyword, pattern))

        # SQL 注入特征模式
        self._injection_patterns = [
            re.compile(r"('|\")\s*OR\s+('?1'?='?1|'?\w+'?='?\w+)", re.IGNORECASE),
            re.compile(r"UNION\s+SELECT", re.IGNORECASE),
            re.compile(r"--\s*$", re.IGNORECASE),  # 行尾注释（可能用于截断）
            re.compile(r"/\*.*\*/", re.IGNORECASE),  # 块注释注入
            re.compile(r";\s*(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|EXEC)", re.IGNORECASE),
            re.compile(r"INTO\s+(OUTFILE|DUMPFILE)", re.IGNORECASE),
            re.compile(r"LOAD_FILE\s*\(|BENCHMARK\s*\(|SLEEP\s*\(", re.IGNORECASE),
        ]

    def validate(self, sql: str) -> Tuple[bool, str]:
        """
        验证 SQL 安全性

        Returns:
            (is_safe, error_message)
        """
        # 检查长度
        if len(sql) > self.config.max_query_length:
            return False, f"SQL 语句过长（{len(sql)} > {self.config.max_query_length} 字符）"

        # 检查禁止的关键词
        for keyword, pattern in self._forbidden_patterns:
            if pattern.search(sql):
                return False, f"禁止的操作: {keyword}"

        # 检查注入特征
        for pattern in self._injection_patterns:
            match = pattern.search(sql)
            if match:
                return False, f"检测到潜在 SQL 注入: {match.group(0)[:50]}..."

        return True, ""

    def sanitize(self, sql: str) -> str:
        """清理 SQL 中的危险内容"""
        # 移除多余分号
        sql = sql.strip().rstrip(";")
        # 移除行尾注释
        sql = re.sub(r'--.*$', '', sql, flags=re.MULTILINE)
        return sql.strip()

    def check_table_access(self, sql: str, allowed_tables: List[str] = None) -> Tuple[bool, str]:
        """
        检查表访问权限

        Returns:
            (is_allowed, error_message)
        """
        if not allowed_tables:
            allowed_tables = self.config.allowed_tables

        if not allowed_tables:
            return True, ""  # 空列表表示允许所有

        # 提取 SQL 中引用的表名
        table_pattern = re.compile(
            r'(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+`?(\w+)`?',
            re.IGNORECASE
        )
        referenced_tables = set(table_pattern.findall(sql))

        # 检查禁止表
        for table in self.config.forbidden_tables:
            if table.lower() in {t.lower() for t in referenced_tables}:
                return False, f"禁止访问表: {table}"

        return True, ""
