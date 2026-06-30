"""
语义层引擎 - 基于真实数据库 gzdyf 的语义映射
支持 LLM 优先解析 + 正则降级
"""
from typing import Dict, List, Any, Optional

from semantic.models import SemanticContext, SemanticResult
from semantic.parser import SemanticParser
from semantic.sql_generator import SQLGenerator
from utils.logger import logger
from utils.llm_client import llm_client


class SemanticEngine:
    """语义层引擎 — gzdyf 数据库版，LLM增强"""

    def __init__(self):
        self.parser = SemanticParser()
        self.generator = SQLGenerator()
        self._metric_definitions = self._init_metric_definitions()
        self._dimension_definitions = self._init_dimension_definitions()
        self._use_llm = True  # 是否启用LLM解析

    def _init_metric_definitions(self) -> Dict[str, Dict]:
        """基于 gzdyf 真实表的指标定义"""
        return {
            # ===== 库存指标 (t_store_d — 按 updateTime 做时间切片) =====
            "库存总量": {
                "name": "库存总量",
                "aliases": ["库存量", "库存件数", "存货量", "库存", "库存总数", "库存数量"],
                "formula": "SUM(total_qty)",
                "table": "t_store_daily_summary",
                "unit": "件",
                "category": "库存",
                "source": "database",
                "time_field": "snapshot_date",
            },
            "SKU数": {
                "name": "SKU数",
                "aliases": ["品种数", "商品数", "品规数", "动销SKU"],
                "formula": "SUM(sku_count)",
                "table": "t_store_daily_summary",
                "unit": "个",
                "category": "库存",
                "source": "database",
                "time_field": "snapshot_date",
            },
            "门店数": {
                "name": "门店数",
                "aliases": ["店铺数", "分店数"],
                "formula": "COUNT(DISTINCT busno)",
                "table": "t_store_daily_summary",
                "unit": "家",
                "category": "库存",
                "source": "database",
                "time_field": "snapshot_date",
            },
            # 库存质量指标
            "零库存品种数": {
                "name": "零库存品种数",
                "aliases": ["缺货品种", "断货数", "零库存SKU"],
                "formula": "SUM(zero_qty_count)",
                "table": "t_store_daily_summary",
                "unit": "个",
                "category": "库存质量",
                "source": "database",
                "time_field": "snapshot_date",
            },
            "零库存率": {
                "name": "零库存率",
                "aliases": ["缺货率", "断货比例"],
                "formula": "SUM(zero_qty_count) * 100.0 / NULLIF(SUM(sku_count), 0)",
                "table": "t_store_daily_summary",
                "unit": "%",
                "category": "库存质量",
                "source": "database",
                "time_field": "snapshot_date",
            },
            "近效期品种数": {
                "name": "近效期品种数",
                "aliases": ["近效品种", "临期商品数"],
                "formula": "SUM(near_expiry_count)",
                "table": "t_store_daily_summary",
                "unit": "个",
                "category": "库存质量",
                "source": "database",
                "time_field": "snapshot_date",
            },
            "低库存品种数": {
                "name": "低库存品种数",
                "aliases": ["低库存SKU", "库存不足品种"],
                "formula": "SUM(low_stock_count)",
                "table": "t_store_daily_summary",
                "unit": "个",
                "category": "库存质量",
                "source": "database",
                "time_field": "snapshot_date",
            },

            # ===== 费用指标 (t_cost) =====
            "费用合计": {
                "name": "费用合计",
                "aliases": ["总费用", "费用总计", "成本合计", "总成本"],
                "formula": "SUM(total_fee)",
                "table": "t_cost",
                "unit": "元",
                "category": "费用",
                "source": "database",
            },
            "人工成本": {
                "name": "人工成本",
                "aliases": ["人工", "工资", "人力成本", "薪酬"],
                "formula": "SUM(labor)",
                "table": "t_cost",
                "unit": "元",
                "category": "费用",
                "source": "database",
            },
            "租金": {
                "name": "租金",
                "aliases": ["房租", "门店租金"],
                "formula": "SUM(rent)",
                "table": "t_cost",
                "unit": "元",
                "category": "费用",
                "source": "database",
            },
            "O2O费用": {
                "name": "O2O费用",
                "aliases": ["线上费用", "外卖费用", "o2o", "O2O", "o2o费", "O2O费"],
                "formula": "SUM(o2o_fee)",
                "table": "t_cost",
                "unit": "元",
                "category": "费用",
                "source": "database",
            },
            "摊销合计": {
                "name": "摊销合计",
                "aliases": ["摊销费用", "摊销"],
                "formula": "SUM(total_amortization)",
                "table": "t_cost",
                "unit": "元",
                "category": "费用",
                "source": "database",
            },
            "费用率": {
                "name": "费用率",
                "aliases": ["人工占比", "人工费用率"],
                "formula": "SUM(labor) / NULLIF(SUM(total_fee), 0) * 100",
                "table": "t_cost",
                "unit": "%",
                "category": "费用",
                "source": "database",
            },

            # ===== O2O库存指标 =====
            "O2O库存量": {
                "name": "O2O库存量",
                "aliases": ["线上库存", "O2O库存"],
                "formula": "SUM(wareqty)",
                "table": "t_o2ostock_temp",
                "unit": "件",
                "category": "库存",
                "source": "database",
            },

            # ===== 商品主数据 =====
            "商品总数": {
                "name": "商品总数",
                "aliases": ["品种总数", "品规总数"],
                "formula": "COUNT(DISTINCT warecode)",
                "table": "t_ware",
                "unit": "个",
                "category": "商品",
                "source": "database",
            },
        }

    def _init_dimension_definitions(self) -> Dict[str, Dict]:
        """基于 gzdyf 真实表的维度定义"""
        return {
            "门店": {
                "name": "门店",
                "aliases": ["店铺", "分店", "药店", "药房", "门店名称", "店名"],
                "field": "orgname",
                "table": "t_store_d",
                "type": "categorical",
                "source": "database",
            },
            "片区": {
                "name": "片区",
                "aliases": ["区域", "大区", "管理区"],
                "field": "are_name1",
                "table": "t_cost",
                "type": "categorical",
                "source": "database",
            },
            "战区": {
                "name": "战区",
                "aliases": ["销售战区"],
                "field": "are_name2",
                "table": "t_cost",
                "type": "categorical",
                "source": "database",
            },
            "月份": {
                "name": "月份",
                "aliases": ["月", "月度", "每月", "按月"],
                "field": "month",
                "table": "t_cost",
                "type": "numeric",
                "granularity": "month",
                "source": "database",
            },
            "日期": {
                "name": "日期",
                "aliases": ["天", "每日", "按日", "日", "每天", "按天", "时间"],
                "field": "snapshot_date",
                "table": "t_store_daily_summary",
                "type": "date",
                "granularity": "day",
                "source": "database",
            },
            "商品": {
                "name": "商品",
                "aliases": ["药品", "产品", "品种", "品规", "商品名称"],
                "field": "warename",
                "table": "t_store_d",
                "type": "categorical",
                "source": "database",
            },
            "城市": {
                "name": "城市",
                "aliases": ["市"],
                "field": "city",
                "table": "t_store_info",
                "type": "categorical",
                "source": "database",
            },
            "O2O类型": {
                "name": "O2O类型",
                "aliases": ["是否O2O", "线上门店"],
                "field": "is_o2o",
                "table": "t_store_info",
                "type": "categorical",
                "source": "database",
            },
        }

    def process(self, natural_query: str) -> SemanticResult:
        logger.info(f"语义解析: {natural_query}")

        # Step 1: 尝试 LLM 解析
        if self._use_llm:
            try:
                context = self._llm_parse(natural_query)
                if context.confidence >= 0.5:
                    logger.info(f"LLM解析成功, 置信度={context.confidence:.0%}")
                    sql, params, explanation = self.generator.generate(
                        context, self._metric_definitions, self._dimension_definitions,
                    )
                    return SemanticResult(context=context, sql=sql, params=params, explanation=explanation)
                else:
                    logger.info(f"LLM置信度低({context.confidence:.0%}), 降级正则解析")
            except Exception as e:
                logger.warning(f"LLM解析失败: {e}, 降级正则解析")

        # Step 2: 降级正则解析
        context = self.parser.parse(
            natural_query,
            metrics=self._metric_definitions,
            dimensions=self._dimension_definitions,
        )
        sql, params, explanation = self.generator.generate(
            context, self._metric_definitions, self._dimension_definitions,
        )
        return SemanticResult(context=context, sql=sql, params=params, explanation=explanation)

    def _llm_parse(self, query: str) -> SemanticContext:
        """使用LLM解析自然语言"""
        metrics_info = [
            {"name": v["name"], "aliases": v.get("aliases", []), "unit": v.get("unit", "")}
            for v in self._metric_definitions.values()
        ]
        dims_info = [
            {"name": v["name"], "aliases": v.get("aliases", [])}
            for v in self._dimension_definitions.values()
        ]

        parsed = llm_client.parse_query(query, metrics_info, dims_info)

        context = SemanticContext(raw_query=query)
        context.intent = parsed.get("intent", "query")
        context.metrics = parsed.get("metrics", [])
        context.dimensions = parsed.get("dimensions", [])
        context.time_range = parsed.get("time_range")
        context.sort_by = parsed.get("sort_by")
        context.limit = parsed.get("limit")
        context.filters = parsed.get("filters", {})
        context.confidence = parsed.get("confidence", 0.5)

        # 校验：确保指标和维度都存在于定义中
        valid_metrics = set(self._metric_definitions.keys())
        valid_dims = set(self._dimension_definitions.keys())
        context.metrics = [m for m in context.metrics if m in valid_metrics]
        context.dimensions = [d for d in context.dimensions if d in valid_dims]

        return context

    def get_metrics(self) -> List[Dict]:
        return [
            {"name": v["name"], "aliases": v["aliases"], "unit": v["unit"], "category": v["category"]}
            for v in self._metric_definitions.values()
        ]

    def get_dimensions(self) -> List[Dict]:
        return [
            {"name": v["name"], "aliases": v["aliases"], "type": v["type"], "granularity": v.get("granularity", "")}
            for v in self._dimension_definitions.values()
        ]

    def get_help_text(self) -> str:
        cats = {}
        for v in self._metric_definitions.values():
            cat = v.get("category", "其他")
            cats.setdefault(cat, []).append(v)

        lines = ["## 📊 可用分析指标（gzdyf 数据库）\n"]
        for cat, metrics in cats.items():
            lines.append(f"### {cat}")
            for m in metrics:
                lines.append(f"- **{m['name']}**（{'/'.join(m['aliases'][:3])}）— {m.get('unit','')}")
            lines.append("")

        lines.append("## 📐 可用分析维度")
        for v in self._dimension_definitions.values():
            lines.append(f"- **{v['name']}**（{'/'.join(v['aliases'][:3])}）")

        lines.append("\n## 💡 示例问题")
        lines.append('- "各门店库存数量排名"')
        lines.append('- "近7天库存趋势"')
        lines.append('- "零库存率最高的门店"')
        lines.append('- "近效期品种最多的门店"')
        lines.append('- "1月各片区费用合计对比"')
        lines.append('- "人工成本最高的10家门店"')
        lines.append('- "各月O2O费用趋势"')
        lines.append('- "租金占比最高的门店"')
        lines.append('\n> ⚠️ 销售数据在腾讯文档财务报表中。库存数据在 t_store_d 表中，按 updateTime 自动累积历史。')
        lines.append('\n> ⚠️ 注意：销售数据（销售额/毛利率等）存储在腾讯文档财务报表中，不在MySQL数据库里。查询销售数据请提及"财务报表"。')
        return "\n".join(lines)
