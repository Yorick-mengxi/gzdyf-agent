"""
语义层数据模型 - 避免循环导入
"""
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional


@dataclass
class SemanticContext:
    """语义上下文 - 一次查询的完整语义信息"""
    raw_query: str                          # 原始自然语言查询
    intent: str = ""                        # 查询意图：query, compare, trend, top_n, summary
    metrics: List[str] = field(default_factory=list)       # 识别的指标列表
    dimensions: List[str] = field(default_factory=list)    # 识别的维度列表
    filters: Dict[str, Any] = field(default_factory=dict)  # 过滤条件
    time_range: Optional[str] = None        # 时间范围
    sort_by: Optional[str] = None           # 排序字段
    limit: Optional[int] = None             # 结果限制
    confidence: float = 0.0                 # 解析置信度


@dataclass
class SemanticResult:
    """语义分析结果"""
    context: SemanticContext
    sql: str = ""
    params: dict = field(default_factory=dict)
    explanation: str = ""  # 对生成SQL的自然语言解释
