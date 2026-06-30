"""
客户/会员分析技能
"""
from typing import Dict, List, Any
import pandas as pd
from skills.base import BaseSkill, AnalysisResult


class CustomerAnalysisSkill(BaseSkill):
    name = "customer_analysis"
    description = "客户数据分析 - 会员消费、客群画像、复购率、RFM分析"
    keywords = ["会员", "客户", "消费者", "复购", "新客", "老客"]
    triggers = [
        "会员", "客户", "消费者", "复购", "回头客",
        "新客户", "老客户", "会员等级", "积分",
    ]

    def analyze(self, data: List[Dict], params: Dict[str, Any] = None) -> AnalysisResult:
        if not data:
            return AnalysisResult(
                skill_name=self.name,
                summary="未查询到会员相关数据",
                recommendations=["请确认数据库中是否存在会员表(member/customer)"],
            )

        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        summary_lines = ["## 会员分析结果\n"]

        for col in numeric_cols[:5]:
            total = df[col].sum()
            avg = df[col].mean()
            if total > 0:
                summary_lines.append(f"- **{col}**: 合计 {total:,.2f}，均值 {avg:,.2f}")

        # 会员消费占比
        if "会员消费占比" in df.columns:
            ratio = df["会员消费占比"].mean()
            summary_lines.append(f"\n👥 **会员消费占比**: {ratio:.1f}%")
            if ratio < 50:
                summary_lines.append("会员消费占比较低，建议加强会员营销")

        chart_data = ""
        if len(df) > 0 and len(numeric_cols) > 0:
            chart_data = self._generate_chart(
                data, "pie" if len(df) <= 10 else "bar",
                df.columns[0], numeric_cols[0],
                title="会员分析"
            )

        return AnalysisResult(
            skill_name=self.name,
            summary="\n".join(summary_lines),
            data=data,
            chart_type="bar",
            chart_title="会员分析",
            chart_data=chart_data,
            recommendations=[
                "定期开展会员日活动，提升复购率",
                "针对高价值会员提供专属优惠",
                "建立慢病会员管理体系",
            ],
        )
