"""
销售分析技能 - 核心销售数据分析
"""
from typing import Dict, List, Any
import pandas as pd
from skills.base import BaseSkill, AnalysisResult


class SalesAnalysisSkill(BaseSkill):
    name = "sales_analysis"
    description = "销售数据分析 - 销售额、毛利率、客单价、同比环比、门店/品类对比"
    keywords = ["销售", "营收", "毛利", "客单价", "处方药", "订单"]
    triggers = [
        "销售", "营收", "收入", "营业额", "毛利", "利润",
        "客单价", "订单", "交易", "处方药", "RX", "畅销",
        "门店对比", "品类对比", "环比", "同比",
    ]

    def analyze(self, data: List[Dict], params: Dict[str, Any] = None) -> AnalysisResult:
        if not data:
            return AnalysisResult(
                skill_name=self.name,
                summary="未查询到相关销售数据",
                recommendations=["请检查时间范围是否合理", "确认门店或品类名称是否正确"],
            )

        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        # 构建摘要
        summary_lines = ["## 销售数据分析结果\n"]

        # 汇总统计
        for col in numeric_cols[:5]:
            total = df[col].sum()
            avg = df[col].mean()
            if total > 0:
                summary_lines.append(f"- **{col}**: 合计 {total:,.2f}，均值 {avg:,.2f}")

        # 如果有门店维度，找最佳门店
        if "门店" in df.columns or "store_name" in df.columns:
            store_col = "门店" if "门店" in df.columns else "store_name"
            if len(df) > 1 and len(numeric_cols) > 0:
                top_store = df.loc[df[numeric_cols[0]].idxmax()]
                summary_lines.append(f"\n🏆 **最佳门店**: {top_store[store_col]}")

        # 如果有品类维度，计算占比
        if "品类" in df.columns or "category_name" in df.columns:
            cat_col = "品类" if "品类" in df.columns else "category_name"
            if len(numeric_cols) > 0:
                total_val = df[numeric_cols[0]].sum()
                if total_val > 0:
                    df_pct = df.copy()
                    df_pct['占比'] = (df_pct[numeric_cols[0]] / total_val * 100).round(1)
                    top_cats = df_pct.nlargest(3, numeric_cols[0])
                    summary_lines.append(f"\n📊 **TOP3品类**:")
                    for _, row in top_cats.iterrows():
                        summary_lines.append(
                            f"  - {row[cat_col]}: {row[numeric_cols[0]]:,.2f} ({row['占比']}%)"
                        )

        # 生成图表
        chart_data = ""
        if len(df) > 0 and len(numeric_cols) > 0:
            x_col = df.columns[0]  # 第一个非数值列作为X轴
            chart_data = self._generate_chart(
                data, "bar", x_col, numeric_cols[0],
                title="销售数据分析"
            )

        # 建议
        recommendations = []
        if "毛利率" in df.columns and df["毛利率"].mean() < 30:
            recommendations.append("毛利率偏低，建议关注高毛利品种的推广")
        if "客单价" in df.columns and df["客单价"].mean() < 50:
            recommendations.append("客单价较低，可考虑增加关联销售推荐")

        return AnalysisResult(
            skill_name=self.name,
            summary="\n".join(summary_lines),
            data=data,
            chart_type="bar",
            chart_title="销售数据分析",
            chart_data=chart_data,
            recommendations=recommendations,
        )
