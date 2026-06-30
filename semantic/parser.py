"""
自然语言解析器 - 从用户输入中提取意图、指标、维度、条件
"""
import re
from typing import Dict, List, Any, Optional
from semantic.models import SemanticContext


class SemanticParser:
    """自然语言 → 语义上下文的解析器"""

    # 意图模式匹配
    INTENT_PATTERNS = [
        ("compare", re.compile(r"(对比|比较|vs|相比|哪个.*更|哪家.*最)")),
        ("trend", re.compile(r"(趋势|走势|变化|增长|下降|波动|每日|每月|每周|最近.*天)")),
        ("top_n", re.compile(r"(TOP|排名|前\d+|排行|最高|最低|畅销|热销)")),
        ("summary", re.compile(r"(总计|汇总|整体|概况|概览|合计|一共)")),
    ]

    # 时间范围模式（更具体的模式放在前面）
    TIME_PATTERNS = [
        ("today", re.compile(r"(今天|今日|当天|本日)")),
        ("yesterday", re.compile(r"(昨天|昨日)")),
        ("last_7_days", re.compile(r"(最近7天|近7天|过去7天)")),
        ("last_30_days", re.compile(r"(最近30天|近30天|过去30天)")),
        ("last_90_days", re.compile(r"(最近90天|近90天|近三个月|近3个月)")),
        ("this_week", re.compile(r"(本周|这周|近一周)")),
        ("last_week", re.compile(r"(上周|前一周)")),
        ("this_month", re.compile(r"(本月|这个月|当月|近一个月)")),
        ("last_month", re.compile(r"(上月|上个月|前一个月)")),
        ("this_quarter", re.compile(r"(本季度|本季|当季)")),
        ("this_year", re.compile(r"(今年|本年|当年)")),
        ("last_year", re.compile(r"(去年|上年)")),
    ]

    # 排序模式
    SORT_PATTERNS = [
        ("desc", re.compile(r"(最高|最大|最多|TOP|排名|畅销|热销|降序|从高到低|从大到小)")),
        ("asc", re.compile(r"(最低|最小|最少|升序|从低到高|从小到大)")),
    ]

    # TOP N 模式
    TOP_N_PATTERN = re.compile(r"(前|TOP)\s*(\d+)", re.IGNORECASE)

    def parse(self, query: str, metrics: Dict[str, Dict],
              dimensions: Dict[str, Dict]) -> SemanticContext:
        """解析自然语言查询"""
        context = SemanticContext(raw_query=query)

        # 1. 提取意图
        context.intent = self._extract_intent(query)

        # 2. 提取指标
        context.metrics = self._extract_metrics(query, metrics)

        # 3. 提取维度
        context.dimensions = self._extract_dimensions(query, dimensions)

        # 4. 提取时间范围
        context.time_range = self._extract_time_range(query)

        # 5. 提取排序
        context.sort_by = self._extract_sort(query)

        # 6. 提取限制
        context.limit = self._extract_limit(query)

        # 7. 提取过滤条件
        context.filters = self._extract_filters(query, dimensions)

        # 8. 智能补全：有维度没指标时，根据上下文推断
        if not context.metrics:
            q = query
            if any(kw in q for kw in ["费用", "成本", "租金", "人工", "薪酬", "工资"]):
                for m in ["费用合计", "人工成本", "租金", "费用率"]:
                    if m in metrics:
                        context.metrics.append(m)
                        break
            elif any(kw in q for kw in ["库存", "存货", "存货量"]):
                context.metrics.append("库存数量")
            elif any(kw in q for kw in ["SKU", "品种", "品规", "商品数"]):
                context.metrics.append("SKU数")
            elif any(kw in q for kw in ["门店", "店铺", "分店"]) and context.dimensions:
                # 趋势类查询，默认加费用合计
                if context.intent in ("trend", "compare"):
                    context.metrics.append("费用合计")
                else:
                    context.metrics.append("库存数量")
            else:
                context.metrics.append("库存数量")

        # 8. 计算置信度
        context.confidence = self._calculate_confidence(context)

        return context

    def _extract_intent(self, query: str) -> str:
        """提取查询意图"""
        for intent, pattern in self.INTENT_PATTERNS:
            if pattern.search(query):
                return intent
        return "query"  # 默认意图：普通查询

    def _extract_metrics(self, query: str, metrics: Dict[str, Dict]) -> List[str]:
        """提取指标 - 匹配指标名称和别名"""
        found = []
        for metric_name, metric_def in metrics.items():
            search_terms = [metric_name] + metric_def.get("aliases", [])
            for term in search_terms:
                if term in query:
                    found.append(metric_name)
                    break

        # 如果没有匹配到指标，根据上下文关键词智能推断
        if not found:
            if "库存" in query or "存货" in query:
                found = ["库存数量"]
            elif "费用" in query or "成本" in query:
                found = ["费用合计"]
            elif "人工" in query or "工资" in query or "薪酬" in query:
                found = ["人工成本"]
            elif "租金" in query or "房租" in query:
                found = ["租金"]
            elif "SKU" in query.upper() or "品种" in query or "品规" in query:
                found = ["SKU数"]
            elif "门店" in query or "店铺" in query:
                found = ["库存数量"]
            else:
                found = ["库存数量"]  # 默认查库存

        return found

    def _extract_dimensions(self, query: str, dimensions: Dict[str, Dict]) -> List[str]:
        """提取分析维度"""
        found = []
        for dim_name, dim_def in dimensions.items():
            search_terms = [dim_name] + dim_def.get("aliases", [])
            for term in search_terms:
                if term in query:
                    found.append(dim_name)
                    break

        # 智能推断：如果提到了"各XX"但没有明确维度，尝试推断
        if not found:
            ge_pattern = re.compile(r"各(\S+)")
            match = ge_pattern.search(query)
            if match:
                candidate = match.group(1)
                for dim_name, dim_def in dimensions.items():
                    if candidate in dim_def.get("aliases", []) or candidate == dim_name:
                        found.append(dim_name)
                        break

        return found

    def _extract_time_range(self, query: str) -> Optional[str]:
        """提取时间范围"""
        for time_key, pattern in self.TIME_PATTERNS:
            if pattern.search(query):
                return time_key
        return None

    def _extract_sort(self, query: str) -> Optional[str]:
        """提取排序方向"""
        for sort_dir, pattern in self.SORT_PATTERNS:
            if pattern.search(query):
                return sort_dir
        return None

    def _extract_limit(self, query: str) -> Optional[int]:
        """提取结果数量限制"""
        match = self.TOP_N_PATTERN.search(query)
        if match:
            return int(match.group(2))
        # 默认限制
        if "TOP" in query.upper() or "排名" in query:
            return 10
        return None

    def _extract_filters(self, query: str, dimensions: Dict[str, Dict]) -> Dict[str, Any]:
        """提取过滤条件"""
        filters = {}

        # 门店过滤：仅匹配明确的商业实体名
        # "XX分公司" / "XX分店" / "XX药店" / "XX药房" — 这些一定是具体店名
        filters = {}
        m = re.search(r"([\u4e00-\u9fff]{2,8}(?:分公司|分店|药店|药房))", query)
        if m:
            filters["orgname"] = m.group(1)
        else:
            # "XX店" — 需要排除"家门店/各门店/的门店/高门店"等泛化用法
            # 店名限制2-4个中文字符
            m = re.search(r"([\u4e00-\u9fff]{2,4})店", query)
            if m and m.group(1) not in ('家', '各', '的', '高', '低', '大', '小', '这', '那', '哪', '什么', '多少', '门'):
                name = m.group(1) + '店'
                if len(name) >= 4:
                    filters["orgname"] = name

        # 品类过滤 - 只有明确品类名才添加
        category_pattern = re.compile(r"([^\s，,。！!]+)(类|品类|分类)")
        match = category_pattern.search(query)
        if match and len(match.group(1)) > 1:
            filters["category_name"] = match.group(1) + match.group(2)

        # 处方药过滤
        if "处方药" in query or "RX" in query.upper():
            filters["is_prescription"] = 1
        elif "OTC" in query.upper() or "非处方药" in query:
            filters["is_prescription"] = 0

        return filters

    def _calculate_confidence(self, context: SemanticContext) -> float:
        """计算解析置信度"""
        score = 0.0

        # 有明确指标 +0.4
        if context.metrics:
            score += min(len(context.metrics) * 0.2, 0.4)

        # 有明确维度 +0.3
        if context.dimensions:
            score += min(len(context.dimensions) * 0.15, 0.3)

        # 有明确时间范围 +0.2
        if context.time_range:
            score += 0.2

        # 意图明确 +0.1
        if context.intent != "query":
            score += 0.1

        return min(score, 1.0)
