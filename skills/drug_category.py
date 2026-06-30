"""
药品品类分析技能
"""
from typing import Dict, List, Any
import pandas as pd
from skills.base import BaseSkill, AnalysisResult


class DrugCategorySkill(BaseSkill):
    name = "drug_category"
    description = "药品品类分析 - 品类结构、处方药/OTC、中西药占比、品牌分析"
    keywords = ["品类", "分类", "处方药", "OTC", "中药", "西药", "品牌", "品种"]
    triggers = [
        "品类", "分类", "处方药", "OTC", "非处方药",
        "中药", "西药", "中成药", "品牌", "品种", "品规",
        "药品结构", "品类占比",
    ]

    def analyze(self, data: List[Dict], params: Dict[str, Any] = None) -> AnalysisResult:
        if not data:
            return AnalysisResult(
                skill_name=self.name,
                summary="未查询到品类相关数据",
                recommendations=["请确认数据库中是否有品类/分类字段"],
            )

        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        summary_lines = ["## 药品品类分析结果\n"]

        # 处方药占比
        if "处方药占比" in df.columns:
            rx_ratio = df["处方药占比"].mean()
            summary_lines.append(f"💊 **处方药销售占比**: {rx_ratio:.1f}%")
            if rx_ratio > 60:
                summary_lines.append("处方药占比偏高，需关注处方外流政策和DTP业务")

        # 品类排名
        if len(df) > 1 and len(numeric_cols) > 0:
            top_idx = df[numeric_cols[0]].nlargest(3).index
            summary_lines.append(f"\n📊 **TOP3品类**:")
            for i, idx in enumerate(top_idx):
                row = df.iloc[idx]
                cat_name = row[df.columns[0]]
                val = row[numeric_cols[0]]
                summary_lines.append(f"  {i+1}. {cat_name}: {val:,.2f}")

        chart_data = ""
        if len(df) > 0 and len(numeric_cols) > 0:
            chart_type = "pie" if len(df) <= 10 else "bar"
            chart_data = self._generate_chart(
                data, chart_type, df.columns[0], numeric_cols[0],
                title="品类结构分析"
            )

        return AnalysisResult(
            skill_name=self.name,
            summary="\n".join(summary_lines),
            data=data,
            chart_type="pie",
            chart_title="品类结构分析",
            chart_data=chart_data,
            recommendations=[
                "关注高毛利品类的推广和陈列",
                "优化处方药与非处方药的品类结构",
                "定期分析品种动销率，淘汰滞销品规",
                "加强中药饮片和保健品的差异化经营",
            ],
        )
