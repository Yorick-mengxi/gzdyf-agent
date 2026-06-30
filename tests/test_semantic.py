"""
语义层单元测试
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from semantic.engine import SemanticEngine
from semantic.parser import SemanticParser
from semantic.sql_generator import SQLGenerator


def test_parser():
    """测试语义解析器"""
    engine = SemanticEngine()

    test_queries = [
        ("本月各门店的销售额", ["销售额"], ["门店"], "this_month"),
        ("最近7天毛利率趋势", ["毛利率"], [], "last_7_days"),
        ("处方药占比最高的5家门店", ["处方药占比"], ["门店"], None),
        ("畅销品TOP10", ["销售额", "销售量"], [], None),
    ]

    for query, expected_metrics, expected_dims, expected_time in test_queries:
        result = engine.process(query)
        context = result.context
        print(f"\n查询: {query}")
        print(f"  意图: {context.intent}")
        print(f"  指标: {context.metrics}")
        print(f"  维度: {context.dimensions}")
        print(f"  时间: {context.time_range}")
        print(f"  SQL: {result.sql[:100]}...")
        print(f"  解释: {result.explanation}")

        # 断言
        for m in expected_metrics:
            assert m in context.metrics, f"期望指标 {m} 未识别"
        for d in expected_dims:
            assert d in context.dimensions, f"期望维度 {d} 未识别"
        if expected_time:
            assert context.time_range == expected_time

    print("\n✅ 语义解析器测试通过")


if __name__ == "__main__":
    test_parser()
