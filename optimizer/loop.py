"""
自我优化主循环 - 协调校验、重写、学习
"""
import time
import hashlib
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass

from optimizer.validator import ResultValidator
from optimizer.learner import FeedbackLearner
from semantic.engine import SemanticEngine
from semantic.models import SemanticContext, SemanticResult
from db.query_executor import QueryExecutor
from harness.firewall import SQLFirewall
from harness.limiter import QueryLimiter
from harness.auditor import Auditor
from utils.logger import logger


@dataclass
class OptimizationResult:
    """优化循环结果"""
    original_query: str
    original_sql: str
    final_sql: str
    data: List[Dict]
    attempts: int
    total_time_ms: float
    explanation: str
    warnings: List[str]
    suggestions: List[str]
    quality_score: float
    was_optimized: bool
    optimization_log: List[str]


class OptimizerLoop:
    """
    自我优化主循环

    流程：
    1. 语义解析 → SQL生成
    2. Harness 安全检查
    3. 执行查询
    4. 结果校验
    5. 如果结果不佳 → 自动调整重试（最多 N 次）
    6. 记录反馈用于未来优化
    """

    def __init__(self, semantic_engine: SemanticEngine,
                 query_executor: QueryExecutor,
                 firewall: SQLFirewall,
                 limiter: QueryLimiter,
                 auditor: Auditor,
                 max_retries: int = 3):
        self.semantic = semantic_engine
        self.executor = query_executor
        self.firewall = firewall
        self.limiter = limiter
        self.auditor = auditor
        self.validator = ResultValidator()
        self.learner = FeedbackLearner()
        self.max_retries = max_retries

    def execute(self, natural_query: str) -> OptimizationResult:
        """
        执行完整的优化循环

        Args:
            natural_query: 用户自然语言查询

        Returns:
            OptimizationResult: 优化后的查询结果
        """
        start_time = time.time()
        optimization_log = []
        warnings = []
        suggestions = []
        data = []
        final_sql = ""
        explanation = ""
        was_optimized = False
        quality_score = 0.0

        # Step 1: 语义解析
        semantic_result = self.semantic.process(natural_query)
        original_sql = semantic_result.sql
        current_sql = original_sql
        explanation = semantic_result.explanation
        optimization_log.append(f"[语义解析] 意图={semantic_result.context.intent}, "
                                f"指标={semantic_result.context.metrics}, "
                                f"维度={semantic_result.context.dimensions}, "
                                f"置信度={semantic_result.context.confidence:.0%}")

        # 如果置信度太低，给出提示
        if semantic_result.context.confidence < 0.3:
            warnings.append("查询理解置信度较低，结果可能不准确。建议使用更明确的术语。")

        # Step 2-5: 重试循环
        for attempt in range(self.max_retries):
            if attempt > 0:
                was_optimized = True
                optimization_log.append(f"[重试 {attempt}] 尝试优化查询...")
                current_sql = self._rewrite_query(current_sql, semantic_result.context)

            # Harness: 安全检查
            is_safe, error_msg = self.firewall.validate(current_sql)
            if not is_safe:
                optimization_log.append(f"[安全拦截] {error_msg}")
                self.auditor.log_security_event("blocked", current_sql, error_msg)
                warnings.append(f"查询被安全策略拦截: {error_msg}")
                break

            # Harness: 清理SQL
            current_sql = self.firewall.sanitize(current_sql)

            # Harness: 限制检查
            ok, current_sql, limit_warnings = self.limiter.check_limits(current_sql)
            if not ok:
                optimization_log.append(f"[限流拦截] {limit_warnings[0]}")
                warnings.extend(limit_warnings)
                break
            warnings.extend(limit_warnings)

            # 执行查询
            result = self.executor.execute(current_sql)
            optimization_log.append(
                f"[查询执行] 耗时={result['exec_time_ms']}ms, "
                f"行数={result['row_count']}, "
                f"缓存={result['cached']}"
            )

            if not result["success"]:
                # 查询失败，尝试学习修正
                error = result.get("error", "未知错误")
                optimization_log.append(f"[查询失败] {error[:100]}")

                correction = self.learner.learn_from_error(
                    natural_query, current_sql, error
                )
                optimization_log.append(f"[修正建议] {correction}")

                if attempt < self.max_retries - 1:
                    continue
                else:
                    warnings.append(f"查询失败: {error[:100]}")
                    break

            data = result["data"]

            # 结果校验
            validation = self.validator.validate(data, {
                "dimensions": semantic_result.context.dimensions,
                "limit": semantic_result.context.limit,
            })

            if validation["warnings"]:
                optimization_log.append(f"[校验警告] {validation['warnings']}")
                warnings.extend(validation["warnings"])

            if validation["suggestions"]:
                suggestions.extend(validation["suggestions"])

            # 如果结果有效，跳出循环
            if validation["is_valid"] or len(data) > 0:
                final_sql = current_sql
                quality_score = validation["quality_score"]
                break

            # 结果为空但可能有优化空间
            if len(data) == 0 and attempt < self.max_retries - 1:
                optimization_log.append("[结果为空] 尝试放宽条件...")
                current_sql = self._relax_conditions(current_sql)
                continue

            final_sql = current_sql
            quality_score = validation["quality_score"]
            break
        else:
            # 循环正常结束（所有重试都用完了）
            final_sql = current_sql
            quality_score = 0.5

        # 审计记录
        total_time = (time.time() - start_time) * 1000
        self.auditor.log_query(
            natural_query, final_sql or current_sql,
            len(data), total_time,
            success=len(data) > 0,
        )

        return OptimizationResult(
            original_query=natural_query,
            original_sql=original_sql,
            final_sql=final_sql or current_sql,
            data=data,
            attempts=attempt + 1,
            total_time_ms=round(total_time, 2),
            explanation=explanation,
            warnings=warnings,
            suggestions=suggestions,
            quality_score=quality_score,
            was_optimized=was_optimized,
            optimization_log=optimization_log,
        )

    def _rewrite_query(self, sql: str, context: SemanticContext) -> str:
        """重写查询以优化"""
        # 如果有限制条件，尝试简化
        if "WHERE" in sql.upper() and "AND" in sql.upper():
            # 去掉最严格的过滤条件（最后一个AND条件）
            parts = sql.upper().split("AND")
            if len(parts) > 2:
                # 保留时间条件，去掉其他过滤
                sql_upper = sql.upper()
                time_keywords = ["SALE_DATE", "CURDATE", "DATE_SUB", "DATE_FORMAT"]
                preserved_parts = []
                removed = False
                for part in parts:
                    if any(kw in part for kw in time_keywords) or not removed:
                        preserved_parts.append(part)
                    else:
                        removed = True
                if removed:
                    return "AND".join(preserved_parts)

        return sql

    def _relax_conditions(self, sql: str) -> str:
        """放宽查询条件"""
        # 移除 WHERE 中的具体值过滤，保留时间条件
        import re

        # 如果有限制行数，增加限制
        if "LIMIT" not in sql.upper():
            return sql + " LIMIT 500"

        # 移除严格的等于条件，保留时间范围
        time_pattern = re.compile(
            r'(sale_date\s*(>=|<=|>|<|=|BETWEEN)\s*[\w\',()\s-]+)',
            re.IGNORECASE
        )
        time_conditions = time_pattern.findall(sql)

        if time_conditions:
            time_clause = " AND ".join([t[0] for t in time_conditions])
            # 去掉 WHERE 之后、时间条件之外的其他条件
            # 简化处理：返回带时间条件的基础查询
            base_sql = sql.split("WHERE")[0].strip()
            return f"{base_sql} WHERE {time_clause} LIMIT 500"

        return sql

    def record_feedback(self, natural_query: str, sql: str,
                        rating: int, comment: str = ""):
        """记录用户反馈"""
        self.learner.record_feedback(natural_query, sql, rating, comment)

    def get_optimization_stats(self) -> Dict[str, Any]:
        """获取优化统计"""
        return {
            "learner": self.learner.get_stats(),
            "auditor": self.auditor.get_stats(),
        }
