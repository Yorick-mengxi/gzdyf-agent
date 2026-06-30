"""
腾讯文档智能表格同步模块
用于将语义层配置同步到腾讯文档 Smartsheet，实现可视化编辑
"""
from typing import Dict, List, Any, Optional
import json


class SmartsheetSync:
    """
    智能表格同步器

    负责：
    1. 将语义层定义导出为智能表格格式
    2. 从智能表格导入语义层定义
    3. 保持本地与云端同步

    注意：实际同步通过 MCP tdocs-app 工具完成
    """

    def __init__(self):
        self._local_metrics: List[Dict] = []
        self._local_dimensions: List[Dict] = []
        self._local_tables: List[Dict] = []
        self._local_relations: List[Dict] = []
        self._local_queries: List[Dict] = []

    def export_metrics_to_records(self, metrics: Dict[str, Dict]) -> List[Dict]:
        """将指标定义导出为智能表格记录格式"""
        records = []
        for name, defn in metrics.items():
            records.append({
                "metric_name": name,
                "aliases": ", ".join(defn.get("aliases", [])),
                "formula": defn.get("formula", ""),
                "table_name": defn.get("table", ""),
                "unit": defn.get("unit", ""),
                "category": defn.get("category", ""),
                "description": defn.get("description", ""),
            })
        self._local_metrics = records
        return records

    def export_dimensions_to_records(self, dimensions: Dict[str, Dict]) -> List[Dict]:
        """将维度定义导出为智能表格记录格式"""
        records = []
        for name, defn in dimensions.items():
            records.append({
                "dimension_name": name,
                "aliases": ", ".join(defn.get("aliases", [])),
                "field_name": defn.get("field", ""),
                "table_name": defn.get("table", ""),
                "data_type": defn.get("type", ""),
                "granularity": defn.get("granularity", ""),
            })
        self._local_dimensions = records
        return records

    def get_smartsheet_schemas(self) -> Dict[str, List[Dict]]:
        """
        获取5张智能表格的 Schema 定义
        用于在腾讯文档中创建表格
        """
        return {
            "semantic_metrics": [
                {"name": "metric_name", "type": "text", "description": "指标名称"},
                {"name": "aliases", "type": "text", "description": "别名（逗号分隔）"},
                {"name": "formula", "type": "text", "description": "计算公式"},
                {"name": "table_name", "type": "text", "description": "数据表"},
                {"name": "unit", "type": "text", "description": "单位"},
                {"name": "category", "type": "text", "description": "分类"},
                {"name": "description", "type": "text", "description": "说明"},
            ],
            "semantic_dimensions": [
                {"name": "dimension_name", "type": "text", "description": "维度名称"},
                {"name": "aliases", "type": "text", "description": "别名（逗号分隔）"},
                {"name": "field_name", "type": "text", "description": "数据库字段"},
                {"name": "table_name", "type": "text", "description": "所属数据表"},
                {"name": "data_type", "type": "text", "description": "数据类型"},
                {"name": "granularity", "type": "text", "description": "粒度"},
            ],
            "semantic_tables": [
                {"name": "table_name", "type": "text", "description": "表名"},
                {"name": "display_name", "type": "text", "description": "显示名称"},
                {"name": "description", "type": "text", "description": "表说明"},
                {"name": "primary_key", "type": "text", "description": "主键字段"},
                {"name": "row_count_estimate", "type": "number", "description": "预估行数"},
            ],
            "semantic_relations": [
                {"name": "from_table", "type": "text", "description": "源表"},
                {"name": "from_field", "type": "text", "description": "源字段"},
                {"name": "to_table", "type": "text", "description": "目标表"},
                {"name": "to_field", "type": "text", "description": "目标字段"},
                {"name": "relation_type", "type": "text", "description": "关系类型(one_to_one/one_to_many/many_to_many)"},
            ],
            "semantic_queries": [
                {"name": "query_name", "type": "text", "description": "查询名称"},
                {"name": "natural_language", "type": "text", "description": "自然语言描述"},
                {"name": "sql_template", "type": "text", "description": "SQL模板"},
                {"name": "metrics_used", "type": "text", "description": "使用的指标"},
                {"name": "dimensions_used", "type": "text", "description": "使用的维度"},
                {"name": "usage_count", "type": "number", "description": "使用次数"},
            ],
        }
