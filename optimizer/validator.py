"""
结果校验器 - 检查查询结果的合理性
"""
from typing import List, Dict, Any, Optional
import pandas as pd


class ResultValidator:
    """查询结果校验器"""

    def validate(self, data: List[Dict], context: dict = None) -> Dict[str, Any]:
        """
        校验查询结果

        Returns:
            {
                "is_valid": bool,
                "warnings": List[str],
                "suggestions": List[str],
                "quality_score": float  # 0-1
            }
        """
        warnings = []
        suggestions = []
        score = 1.0

        if not data:
            return {
                "is_valid": False,
                "warnings": ["查询结果为空"],
                "suggestions": [
                    "尝试放宽过滤条件",
                    "检查时间范围是否合理",
                    "确认指标和维度的拼写是否正确",
                ],
                "quality_score": 0.0,
            }

        df = pd.DataFrame(data)

        # 1. 检查行数是否达到上限（可能数据被截断）
        if len(df) >= 1000 and context and context.get("limit") is None:
            warnings.append("结果行数达到上限(1000行)，数据可能不完整")
            suggestions.append("可以添加更具体的过滤条件来缩小范围")
            score -= 0.1

        # 2. 检查是否有大量空值
        null_ratio = df.isnull().sum().sum() / (len(df) * len(df.columns))
        if null_ratio > 0.5:
            warnings.append(f"数据缺失率较高 ({null_ratio:.0%})")
            suggestions.append("某些字段可能不适用于当前查询条件")
            score -= 0.2

        # 3. 检查数值列是否有异常值
        numeric_cols = df.select_dtypes(include=['number']).columns
        for col in numeric_cols:
            if df[col].std() > df[col].mean() * 3 and df[col].mean() > 0:
                warnings.append(f"字段 '{col}' 波动较大，可能存在异常值")
                score -= 0.05

        # 4. 检查是否全是零值
        if len(numeric_cols) > 0 and (df[numeric_cols].sum() == 0).all():
            warnings.append("所有数值均为零，可能数据未正确统计")
            score -= 0.3

        # 5. 单行结果提示
        if len(df) == 1 and context and context.get("dimensions"):
            warnings.append("分组查询仅返回1条结果，可能维度粒度太粗")

        score = max(score, 0.0)

        return {
            "is_valid": len(warnings) == 0,
            "warnings": warnings,
            "suggestions": suggestions,
            "quality_score": round(score, 2),
        }

    def quick_check(self, data: List[Dict]) -> bool:
        """快速检查结果是否有效"""
        if not data:
            return False
        if len(data) == 0:
            return False
        return True
