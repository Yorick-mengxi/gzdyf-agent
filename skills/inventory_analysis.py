"""
库存分析技能 - 库存周转、效期、缺货预警
"""
from typing import Dict, List, Any
import pandas as pd
from skills.base import BaseSkill, AnalysisResult


class InventoryAnalysisSkill(BaseSkill):
    name = "inventory_analysis"
    description = "库存数据分析 - 库存金额、周转天数、效期管理、缺货预警"
    keywords = ["库存", "周转", "效期", "缺货", "存货", "积压"]
    triggers = [
        "库存", "存货", "周转", "效期", "过期", "缺货",
        "积压", "滞销", "断货", "库存天数", "库存金额",
    ]

    def analyze(self, data: List[Dict], params: Dict[str, Any] = None) -> AnalysisResult:
        if not data:
            return AnalysisResult(
                skill_name=self.name,
                summary="未查询到库存相关数据",
                recommendations=["确认数据库中是否存在库存表(inventory)"],
            )

        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        summary_lines = ["## 库存分析结果\n"]
        recommendations = []

        for col in numeric_cols[:5]:
            total = df[col].sum()
            avg = df[col].mean()
            if total > 0:
                summary_lines.append(f"- **{col}**: 合计 {total:,.2f}，均值 {avg:,.2f}")

        # 周转天数分析
        turnover_cols = [c for c in df.columns if "周转" in str(c)]
        if turnover_cols:
            turnover_val = df[turnover_cols[0]].mean()
            summary_lines.append(f"\n📦 **平均周转天数**: {turnover_val:.1f} 天")
            if turnover_val > 60:
                recommendations.append("库存周转天数偏高(>60天)，建议优化库存结构")
                recommendations.append("关注滞销品种，考虑促销或退货处理")
            elif turnover_val < 15:
                recommendations.append("库存周转较快(<15天)，注意补货及时性")

        # 图表
        chart_data = ""
        if len(df) > 0 and len(numeric_cols) > 0:
            chart_data = self._generate_chart(
                data, "bar", df.columns[0], numeric_cols[0],
                title="库存分析"
            )

        # 药房特有建议
        recommendations.extend([
            "定期检查近效期药品（6个月内到期）",
            "关注冷链药品的库存管理",
            "建议设置安全库存预警线",
        ])

        return AnalysisResult(
            skill_name=self.name,
            summary="\n".join(summary_lines),
            data=data,
            chart_type="bar",
            chart_title="库存分析",
            chart_data=chart_data,
            recommendations=recommendations,
        )
