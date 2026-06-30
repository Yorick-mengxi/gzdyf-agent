"""
SQL生成器 - 将语义上下文转换为可执行的SQL语句
"""
from typing import Dict, List, Tuple, Optional
from semantic.models import SemanticContext


class SQLGenerator:
    """SQL 语句生成器"""

    # 时间范围 → SQL 条件映射
    # t_cost 用 year/month，t_store_d 用 updateTime
    TIME_CONDITIONS = {
        "this_month": "year = YEAR(CURDATE()) AND month = MONTH(CURDATE())",
        "last_month": "year = YEAR(DATE_SUB(CURDATE(), INTERVAL 1 MONTH)) AND month = MONTH(DATE_SUB(CURDATE(), INTERVAL 1 MONTH))",
        "this_year": "year = YEAR(CURDATE())",
        "last_year": "year = YEAR(CURDATE()) - 1",
        "last_7_days": "snapshot_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)",
        "last_30_days": "snapshot_date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)",
        "last_90_days": "snapshot_date >= DATE_SUB(CURDATE(), INTERVAL 90 DAY)",
        "today": "snapshot_date = CURDATE()",
        "yesterday": "snapshot_date = DATE_SUB(CURDATE(), INTERVAL 1 DAY)",
        "this_week": "snapshot_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)",
        "last_week": "snapshot_date >= DATE_SUB(CURDATE(), INTERVAL 14 DAY) AND snapshot_date < DATE_SUB(CURDATE(), INTERVAL 7 DAY)",
        "this_quarter": "1=1",
    }

    def generate(self, context: SemanticContext,
                 metrics: Dict[str, Dict],
                 dimensions: Dict[str, Dict]) -> Tuple[str, dict, str]:
        """
        生成 SQL 语句

        Returns:
            (sql, params, explanation)
        """
        # 收集所有涉及的表
        tables = self._collect_tables(context, metrics, dimensions)

        # 构建 SELECT 子句
        select_parts, metric_descriptions = self._build_select(context, metrics, dimensions)

        # 构建 FROM 子句（默认使用 sales_order 表）
        from_clause = self._build_from(tables)

        # 构建 WHERE 子句
        where_clause, params = self._build_where(context)

        # 构建 GROUP BY 子句
        group_clause = self._build_group_by(context, dimensions)

        # 构建 ORDER BY 子句
        order_clause = self._build_order_by(context, metrics)

        # 构建 LIMIT 子句
        limit_clause = self._build_limit(context)

        # 组装完整SQL
        sql_parts = [
            f"SELECT {', '.join(select_parts)}",
            f"FROM {from_clause}",
        ]
        if where_clause:
            sql_parts.append(f"WHERE {where_clause}")
        if group_clause:
            sql_parts.append(f"GROUP BY {group_clause}")
        if order_clause:
            sql_parts.append(f"ORDER BY {order_clause}")
        if limit_clause:
            sql_parts.append(f"LIMIT {limit_clause}")

        sql = "\n".join(sql_parts)

        # 生成人类可读的解释
        explanation = self._build_explanation(context, metric_descriptions)

        return sql, params, explanation

    def _collect_tables(self, context: SemanticContext,
                        metrics: Dict, dimensions: Dict) -> set:
        """收集查询涉及的所有表"""
        tables = set()
        for m in context.metrics:
            if m in metrics:
                tables.add(metrics[m].get("table", "t_store_d"))
        for d in context.dimensions:
            if d in dimensions:
                tables.add(dimensions[d].get("table", "t_store_d"))
        if not tables:
            tables.add("t_store_d")
        return tables

    def _build_select(self, context: SemanticContext,
                      metrics: Dict, dimensions: Dict = None) -> Tuple[List[str], List[str]]:
        """构建 SELECT 子句"""
        parts = []
        descriptions = []

        # 添加维度字段
        for dim_name in context.dimensions:
            dim_def = (dimensions or {}).get(dim_name, {})
            field = dim_def.get("field", dim_name)
            parts.append(f"{field} AS `{dim_name}`")

        # 添加指标
        for metric_name in context.metrics:
            metric_def = metrics.get(metric_name)
            if metric_def:
                formula = metric_def["formula"]
                parts.append(f"{formula} AS `{metric_name}`")
                descriptions.append(f"{metric_name}({metric_def.get('unit', '')})")

        if len(parts) == 0:
            parts.append("1 AS placeholder")

        return parts, descriptions

    def _build_from(self, tables: set) -> str:
        """构建 FROM 子句"""
        if len(tables) == 1:
            return list(tables)[0]
        # 优先选 t_cost（费用查询最常用）
        priority = ["t_cost", "t_store_d", "t_o2ostock_temp", "t_ware", "t_store_info"]
        for t in priority:
            if t in tables:
                return t
        return list(tables)[0]

    def _build_where(self, context: SemanticContext) -> Tuple[str, dict]:
        """构建 WHERE 子句"""
        conditions = []
        params = {}

        # 时间条件
        if context.time_range and context.time_range in self.TIME_CONDITIONS:
            conditions.append(self.TIME_CONDITIONS[context.time_range])

        # 过滤条件
        for key, value in context.filters.items():
            if isinstance(value, (int, float)):
                conditions.append(f"{key} = :{key}")
            else:
                conditions.append(f"{key} LIKE :{key}")
            params[key] = value

        return " AND ".join(conditions), params

    def _build_group_by(self, context: SemanticContext,
                        dimensions: Dict) -> Optional[str]:
        """构建 GROUP BY 子句"""
        if not context.dimensions:
            return None
        group_fields = []
        for dim_name in context.dimensions:
            dim_def = dimensions.get(dim_name)
            if dim_def:
                group_fields.append(dim_def["field"])
            else:
                group_fields.append(dim_name)
        return ", ".join(group_fields) if group_fields else None

    def _build_order_by(self, context: SemanticContext,
                        metrics: Dict) -> Optional[str]:
        """构建 ORDER BY 子句"""
        direction = "DESC" if context.sort_by != "asc" else "ASC"
        if context.metrics:
            return f"`{context.metrics[0]}` {direction}"
        if context.dimensions:
            return f"`{context.dimensions[0]}` ASC"
        return None

    def _build_limit(self, context: SemanticContext) -> Optional[str]:
        """构建 LIMIT 子句"""
        if context.limit:
            return str(context.limit)
        # 默认限制
        if context.intent == "top_n":
            return "10"
        if context.intent == "query" and not context.dimensions:
            return "100"
        return None

    def _build_explanation(self, context: SemanticContext,
                           metric_descriptions: List[str]) -> str:
        """生成自然语言解释"""
        parts = ["查询"]

        # 指标说明
        if metric_descriptions:
            parts.append("指标: " + "、".join(metric_descriptions))

        # 维度说明
        if context.dimensions:
            parts.append(f"按 {'、'.join(context.dimensions)} 分组")

        # 时间说明
        time_labels = {
            "today": "今天", "yesterday": "昨天", "this_week": "本周",
            "last_week": "上周", "this_month": "本月", "last_month": "上月",
            "this_year": "今年", "last_year": "去年",
            "last_7_days": "最近7天", "last_30_days": "最近30天",
            "last_90_days": "最近90天",
        }
        if context.time_range:
            parts.append(f"时间: {time_labels.get(context.time_range, context.time_range)}")

        # 排序说明
        if context.sort_by == "desc":
            parts.append("从高到低排序")
        elif context.sort_by == "asc":
            parts.append("从低到高排序")

        # 限制说明
        if context.limit:
            parts.append(f"前{context.limit}条")

        return "，".join(parts[1:]) if len(parts) > 1 else "通用查询"
