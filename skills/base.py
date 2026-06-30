"""
技能基类 - 所有分析技能的基础抽象
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
import pandas as pd


@dataclass
class AnalysisResult:
    """分析结果"""
    skill_name: str
    summary: str                        # 文字摘要
    data: List[Dict] = field(default_factory=list)
    chart_type: str = ""                # bar, line, pie, table
    chart_title: str = ""
    chart_data: str = ""                # base64 图片
    warnings: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


class BaseSkill(ABC):
    """
    技能基类

    所有分析技能必须继承此类并实现以下方法：
    - analyze: 执行分析
    - get_info: 返回技能信息
    """

    # 子类必须定义
    name: str = "base"
    description: str = "基础技能"
    keywords: List[str] = []
    triggers: List[str] = []  # 触发该技能的查询模式

    @abstractmethod
    def analyze(self, data: List[Dict], params: Dict[str, Any] = None) -> AnalysisResult:
        """执行分析，子类必须实现"""
        pass

    def can_handle(self, query: str) -> bool:
        """判断是否能处理该查询"""
        query_lower = query.lower()
        for trigger in self.triggers:
            if trigger.lower() in query_lower:
                return True
        return False

    def get_info(self) -> Dict[str, Any]:
        """获取技能信息"""
        return {
            "name": self.name,
            "description": self.description,
            "keywords": self.keywords,
            "triggers": self.triggers,
        }

    def _to_dataframe(self, data: List[Dict]) -> pd.DataFrame:
        """数据转为DataFrame"""
        return pd.DataFrame(data) if data else pd.DataFrame()

    def _generate_chart(self, data: List[Dict], chart_type: str = "bar",
                        x_col: str = None, y_col: str = None,
                        title: str = "") -> str:
        """生成图表（base64 png）"""
        from utils.formatter import ResultFormatter
        return ResultFormatter.to_chart_image(data, chart_type, x_col, y_col, title)
