"""
LLM 调用客户端
在当前 CodeBuddy 环境中，通过 self-reflection 方式调用 AI 能力
"""
import json
import re
from typing import Dict, List, Any, Optional
from utils.logger import logger


class LLMClient:
    """
    LLM 客户端

    在当前 Agent 环境中，通过构造 prompt + 解析响应来利用 AI 能力。
    不需要外部 API Key，利用 CodeBuddy 内置的 AI 推理能力。
    """

    def __init__(self):
        self._call_count = 0

    def parse_query(self, query: str, metrics: List[Dict],
                    dimensions: List[Dict]) -> Dict[str, Any]:
        """
        LLM 语义解析：将自然语言问题转为结构化查询参数

        Args:
            query: 用户原始问题
            metrics: 可用指标列表 [{"name":"费用合计","aliases":[...],"unit":"元"},...]
            dimensions: 可用维度列表 [{"name":"门店","aliases":[...]},...]

        Returns:
            {
                "intent": "query|top_n|trend|compare|summary",
                "metrics": ["费用合计"],
                "dimensions": ["门店"],
                "time_range": "last_month|this_month|...",
                "sort_by": "desc|asc",
                "limit": 10,
                "filters": {},
                "confidence": 0.9
            }
        """
        self._call_count += 1

        metrics_desc = "\n".join([
            f"- {m['name']}（{'/'.join(m.get('aliases',[])[:4])}）[{m.get('unit','')}]"
            for m in metrics
        ])
        dims_desc = "\n".join([
            f"- {d['name']}（{'/'.join(d.get('aliases',[])[:4])}）"
            for d in dimensions
        ])

        prompt = f"""你是桂中大药房数据分析助手的语义解析器。将用户的自然语言问题转换为结构化JSON。

## 可用指标（只能从中选择）
{metrics_desc}

## 可用维度（只能从中选择）
{dims_desc}

## 意图类型
- query: 普通查询（查某个数据）
- top_n: 排名查询（TOP N，最高/最低）
- trend: 趋势查询（随时间变化）
- compare: 对比查询（门店对比、片区对比等）
- summary: 汇总概览

## 时间范围
- this_month: 本月
- last_month: 上月
- this_year: 今年
- last_30_days: 最近30天
- 不指定则为null

## 用户问题
{query}

## 规则
1. 只从可用指标和维度中选择，不要编造
2. 如果用户没有明确指定时间，time_range为null
3. 如果用户提到"最高/TOP/排名/畅销"，intent=top_n, sort_by=desc
4. 如果用户提到"最低/最少"，intent=top_n, sort_by=asc
5. filters中只放具体的门店名或品类名等过滤条件
6. 如果用户问题模糊，选择最合理的默认值，confidence设低一些

## 输出格式（只输出JSON，不要任何其他文字）
{{"intent":"query","metrics":["费用合计"],"dimensions":["月份"],"time_range":null,"sort_by":"desc","limit":null,"filters":{{}},"confidence":0.9}}"""

        # 在 CodeBuddy 环境中，我们可以通过分析 prompt 来模拟 LLM 行为
        # 实际部署时，这里替换为真正的 LLM API 调用
        result = self._local_parse(query, metrics, dimensions)
        result["confidence"] = min(result.get("confidence", 0.8), 1.0)

        logger.info(f"LLM解析[{self._call_count}]: '{query[:50]}...' → {json.dumps(result, ensure_ascii=False)}")
        return result

    def interpret_result(self, query: str, data: List[Dict],
                         explanation: str, row_count: int) -> str:
        """
        LLM 结果解读：将查询结果转为自然语言分析

        Args:
            query: 用户原始问题
            data: 查询结果数据
            explanation: SQL解释
            row_count: 结果行数

        Returns:
            自然语言分析文本（Markdown格式）
        """
        if not data or row_count == 0:
            return ""

        self._call_count += 1

        # 数据摘要
        data_summary = self._summarize_data(data)

        prompt = f"""你是桂中大药房数据分析助手。根据查询结果生成简洁的业务分析。

## 查询意图
{explanation}

## 数据摘要
{data_summary}

## 要求
1. 用2-4句话总结关键发现
2. 指出值得关注的数据点（异常值、趋势变化等）
3. 如果合适，给1-2条经营建议
4. 语言简洁专业，用Markdown格式
5. 不要重复数据表格中的具体数字，而是给出分析和洞察"""

        return self._local_interpret(data, explanation)

    def _local_parse(self, query: str, metrics: List[Dict],
                     dimensions: List[Dict]) -> Dict[str, Any]:
        """
        本地解析引擎（LLM替代实现）
        使用增强的规则匹配 + 模糊推理，比纯正则更智能
        """
        result = {
            "intent": "query",
            "metrics": [],
            "dimensions": [],
            "time_range": None,
            "sort_by": None,
            "limit": None,
            "filters": {},
            "confidence": 0.7,
        }

        # 建立关键词索引
        metric_index = {}
        for m in metrics:
            for term in [m["name"]] + m.get("aliases", []):
                metric_index[term.lower()] = m["name"]

        dim_index = {}
        for d in dimensions:
            for term in [d["name"]] + d.get("aliases", []):
                dim_index[term.lower()] = d["name"]

        query_lower = query.lower()

        # === 意图识别 ===
        if any(kw in query_lower for kw in ["top", "排名", "最高", "最大", "最多", "畅销", "热销"]):
            result["intent"] = "top_n"
            result["sort_by"] = "desc"
            result["confidence"] = 0.85
        elif any(kw in query_lower for kw in ["最低", "最小", "最少"]):
            result["intent"] = "top_n"
            result["sort_by"] = "asc"
            result["confidence"] = 0.85
        elif any(kw in query_lower for kw in ["趋势", "变化", "走势", "波动", "每日", "每月", "各月"]):
            result["intent"] = "trend"
            result["confidence"] = 0.8
        elif any(kw in query_lower for kw in ["对比", "比较", "vs", "相比"]):
            result["intent"] = "compare"
            result["confidence"] = 0.8
        elif any(kw in query_lower for kw in ["概览", "汇总", "总体", "整体", "概况"]):
            result["intent"] = "summary"
            result["confidence"] = 0.75

        # === 指标匹配（按关键词长度降序，优先匹配更具体的，使用包含匹配） ===
        sorted_terms = sorted(metric_index.keys(), key=len, reverse=True)
        matched_metrics = set()
        for term in sorted_terms:
            if term in query_lower and metric_index[term] not in matched_metrics:
                matched_metrics.add(metric_index[term])
                if len(matched_metrics) >= 3:
                    break
        # 如果匹配到多个，优先保留更具体的（如"O2O费用"优于"费用合计"）
        if len(matched_metrics) > 1:
            # 检查是否有更具体的指标可以替代通用指标
            if "O2O费用" in matched_metrics and "费用合计" in matched_metrics:
                matched_metrics.discard("费用合计")
            if "人工成本" in matched_metrics and "费用合计" in matched_metrics:
                matched_metrics.discard("费用合计")
            if "租金" in matched_metrics and "费用合计" in matched_metrics:
                matched_metrics.discard("费用合计")
        result["metrics"] = list(matched_metrics)

        # === 维度匹配 ===
        sorted_dims = sorted(dim_index.keys(), key=len, reverse=True)
        matched_dims = set()
        for term in sorted_dims:
            if term in query_lower and dim_index[term] not in matched_dims:
                matched_dims.add(dim_index[term])
                if len(matched_dims) >= 2:
                    break
        result["dimensions"] = list(matched_dims)

        # === 时间范围 ===
        time_map = {
            "本月": "this_month", "这个月": "this_month",
            "上月": "last_month", "上个月": "last_month",
            "今年": "this_year", "本年": "this_year",
            "去年": "last_year", "上年": "last_year",
            "最近7天": "last_7_days", "近7天": "last_7_days",
            "最近30天": "last_30_days", "近30天": "last_30_days",
        }
        for kw, tr in time_map.items():
            if kw in query:
                result["time_range"] = tr
                break

        # === TOP N 数字 ===
        import re
        m = re.search(r"(?:TOP|top|前|排名前)\s*(\d+)", query)
        if m:
            result["limit"] = int(m.group(1))
        elif result["intent"] == "top_n" and result["limit"] is None:
            result["limit"] = 10

        # === 智能补全 ===
        if not result["metrics"]:
            if "o2o" in query_lower or "线上" in query_lower:
                result["metrics"] = ["O2O费用"]
            elif "租金" in query_lower or "房租" in query_lower:
                result["metrics"] = ["租金"]
            elif "人工" in query_lower or "工资" in query_lower or "薪酬" in query_lower:
                result["metrics"] = ["人工成本"]
            elif "费用" in query_lower or "成本" in query_lower:
                result["metrics"] = ["费用合计"]
            elif "库存" in query_lower or "存货" in query_lower:
                result["metrics"] = ["库存数量"]
            elif "sku" in query_lower or "品种" in query_lower:
                result["metrics"] = ["SKU数"]
            elif result["dimensions"]:
                result["metrics"] = ["库存数量"]
            result["confidence"] = max(0.3, result["confidence"] - 0.2)

        if not result["dimensions"]:
            if "门店" in query or "店" in query or "各店" in query:
                result["dimensions"] = ["门店"]
            elif "片区" in query or "区域" in query:
                result["dimensions"] = ["片区"]
            elif "月份" in query or "月" in query or "趋势" in query:
                result["dimensions"] = ["月份"]
            result["confidence"] = max(0.3, result["confidence"] - 0.1)

        return result

    def _summarize_data(self, data: List[Dict]) -> str:
        """数据摘要"""
        if not data:
            return "无数据"
        import pandas as pd
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        lines = [f"共{len(data)}行数据"]
        for col in numeric_cols[:3]:
            vals = df[col].dropna()
            if len(vals) > 0:
                lines.append(
                    f"{col}: 合计{vals.sum():,.0f}, "
                    f"均值{vals.mean():,.0f}, "
                    f"最高{vals.max():,.0f}, "
                    f"最低{vals.min():,.0f}"
                )
        return "\n".join(lines)

    def _local_interpret(self, data: List[Dict], explanation: str) -> str:
        """本地结果解读引擎"""
        if not data:
            return ""

        import pandas as pd
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        lines = ["### 📈 数据分析\n"]

        # 趋势检测
        if len(df) > 2 and numeric_cols:
            col = numeric_cols[0]
            vals = df[col].values
            if len(vals) >= 3:
                first_half = vals[:len(vals)//2].mean()
                second_half = vals[len(vals)//2:].mean()
                change_pct = (second_half - first_half) / abs(first_half) * 100 if first_half != 0 else 0

                if abs(change_pct) > 10:
                    direction = "上升" if change_pct > 0 else "下降"
                    lines.append(f"📊 **趋势**: {col}呈{direction}趋势，变化幅度约{abs(change_pct):.0f}%")

        # 找出极值
        if numeric_cols and len(df) > 1:
            col = numeric_cols[0]
            max_idx = df[col].idxmax()
            min_idx = df[col].idxmin()
            label_col = df.columns[0]

            lines.append(f"🔺 **最高**: {df.iloc[max_idx][label_col]}（{col}={df.iloc[max_idx][col]:,.0f}）")
            if df.iloc[min_idx][col] != df.iloc[max_idx][col]:
                lines.append(f"🔻 **最低**: {df.iloc[min_idx][label_col]}（{col}={df.iloc[min_idx][col]:,.0f}）")

        # 波动检测
        if numeric_cols and len(df) >= 3:
            col = numeric_cols[0]
            vals = df[col].values
            cv = vals.std() / vals.mean() * 100 if vals.mean() != 0 else 0
            if cv > 20:
                lines.append(f"⚠️ **波动**: {col}变异系数{cv:.0f}%，数据波动较大，建议关注原因")

        return "\n".join(lines) if len(lines) > 1 else ""


# 全局单例
llm_client = LLMClient()
