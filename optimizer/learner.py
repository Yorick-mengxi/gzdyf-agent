"""
反馈学习模块 - 基于用户反馈持续优化
"""
import json
import time
from typing import Dict, List, Any, Optional
from db.cache import CacheManager


class FeedbackLearner:
    """基于反馈的学习器"""

    def __init__(self, cache: CacheManager = None):
        self.cache = cache or CacheManager()
        self._learning_rate = 0.1  # 学习率
        self._successful_patterns: Dict[str, int] = {}  # 成功模式计数

    def record_feedback(self, natural_query: str, sql: str, rating: int,
                        comment: str = "", result_data: List[Dict] = None):
        """
        记录用户反馈

        Args:
            natural_query: 原始自然语言查询
            sql: 执行的SQL
            rating: 评分 1-5
            comment: 用户评论
            result_data: 查询结果数据
        """
        self.cache.log_feedback(natural_query, rating, comment)

        # 如果是正面反馈(4-5分)，记录成功模式
        if rating >= 4:
            pattern_key = self._extract_pattern(natural_query)
            self._successful_patterns[pattern_key] = \
                self._successful_patterns.get(pattern_key, 0) + 1

    def get_recommendations(self, natural_query: str) -> List[str]:
        """
        基于历史反馈，为当前查询提供建议

        Returns:
            优化建议列表
        """
        recommendations = []

        # 查找相似的成功模式
        pattern = self._extract_pattern(natural_query)

        # 如果之前有过失败模式，尝试修正
        stats = self.cache.get_feedback_stats()
        if stats["avg_rating"] < 3.0 and stats["total"] > 5:
            recommendations.append("最近查询质量较低，建议使用更明确的术语")

        return recommendations

    def learn_from_error(self, natural_query: str, sql: str, error: str) -> str:
        """
        从错误中学习，尝试修正查询

        Returns:
            修正建议
        """
        error_lower = error.lower()

        if "unknown column" in error_lower:
            # 提取错误的列名
            import re
            match = re.search(r"Unknown column '(\w+)'", error)
            if match:
                bad_col = match.group(1)
                return f"字段 '{bad_col}' 不存在，请检查字段名拼写"

        if "doesn't exist" in error_lower:
            import re
            match = re.search(r"Table '[\w.]+\.(\w+)'", error)
            if match:
                bad_table = match.group(1)
                return f"数据表 '{bad_table}' 不存在，请检查表名"

        if "syntax error" in error_lower:
            return "SQL 语法错误，已自动修正并重试"

        return f"查询执行出错: {error[:100]}"

    def _extract_pattern(self, query: str) -> str:
        """从自然语言查询中提取模式"""
        # 简化处理：提取指标+维度+时间的关键组合
        patterns = []
        keywords = ["销售额", "毛利率", "客单价", "库存", "会员",
                     "门店", "品类", "商品", "月份", "本周", "本月"]
        for kw in keywords:
            if kw in query:
                patterns.append(kw)
        return "+".join(sorted(patterns)) if patterns else "other"

    def get_stats(self) -> Dict[str, Any]:
        """获取学习统计"""
        feedback_stats = self.cache.get_feedback_stats()
        return {
            "feedback": feedback_stats,
            "successful_patterns_count": len(self._successful_patterns),
            "top_patterns": sorted(
                self._successful_patterns.items(),
                key=lambda x: x[1], reverse=True
            )[:5],
        }
