"""
结果格式化工具 - 将查询结果转换为可读文本、表格、图表
"""
from typing import List, Dict, Any, Optional
import pandas as pd
import io
import base64


class ResultFormatter:
    """查询结果格式化器"""

    @staticmethod
    def to_dataframe(data: List[Dict]) -> pd.DataFrame:
        """转换为 DataFrame"""
        if not data:
            return pd.DataFrame()
        return pd.DataFrame(data)

    @staticmethod
    def to_markdown_table(data: List[Dict], max_rows: int = 20) -> str:
        """转换为 Markdown 表格"""
        if not data:
            return "*(无数据)*"

        df = pd.DataFrame(data)
        # 格式化数值列，避免科学计数法
        for col in df.columns:
            if df[col].dtype in ('float64', 'int64'):
                df[col] = df[col].apply(
                    lambda x: f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}"
                )
        # 截断显示
        if len(df) > max_rows:
            truncated = df.head(max_rows)
            result = truncated.to_markdown(index=False)
            result += f"\n\n*... 共 {len(df)} 行，仅显示前 {max_rows} 行*"
            return result
        return df.to_markdown(index=False)

    @staticmethod
    def to_html_table(data: List[Dict], max_rows: int = 20) -> str:
        """转换为 HTML 表格"""
        if not data:
            return "<p><i>(无数据)</i></p>"

        df = pd.DataFrame(data)
        if len(df) > max_rows:
            html = df.head(max_rows).to_html(index=False, classes="data-table")
            html += f'<p><i>... 共 {len(df)} 行，仅显示前 {max_rows} 行</i></p>'
            return html
        return df.to_html(index=False, classes="data-table")

    @staticmethod
    def to_chart_image(data: List[Dict], chart_type: str = "bar",
                       x_col: str = None, y_col: str = None,
                       title: str = "") -> Optional[str]:
        """
        生成图表并返回 base64 编码的图片

        Args:
            data: 数据列表
            chart_type: bar, line, pie, scatter
            x_col: X轴字段
            y_col: Y轴字段
            title: 图表标题

        Returns:
            base64 编码的 PNG 图片字符串
        """
        if not data or len(data) < 1:
            return None

        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        plt.rcParams['font.sans-serif'] = ['DejaVu Sans']

        df = pd.DataFrame(data)

        # 自动选择列
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        if not numeric_cols:
            return None

        if x_col is None:
            x_col = df.columns[0]
        if y_col is None:
            y_col = numeric_cols[0] if numeric_cols else df.columns[-1]

        fig, ax = plt.subplots(figsize=(10, 5))

        if chart_type == "bar":
            ax.bar(df[x_col].astype(str), df[y_col], color="#2E86AB")
            plt.xticks(rotation=45, ha='right')
        elif chart_type == "line":
            ax.plot(df[x_col].astype(str), df[y_col], marker='o', color="#A23B72")
            plt.xticks(rotation=45, ha='right')
        elif chart_type == "pie":
            ax.pie(df[y_col], labels=df[x_col].astype(str), autopct='%1.1f%%')
        elif chart_type == "scatter":
            ax.scatter(df[x_col], df[y_col], color="#F18F01")

        ax.set_title(title or f"{y_col} 分析", fontsize=14)
        ax.set_xlabel(x_col)
        ax.set_ylabel(y_col)
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return base64.b64encode(buf.read()).decode()

    @staticmethod
    def format_natural_response(data: List[Dict], metric_name: str,
                                dimensions: List[str] = None) -> str:
        """生成自然语言摘要"""
        if not data:
            return f"未找到关于 **{metric_name}** 的相关数据。"

        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()

        lines = [f"## {metric_name} 分析结果\n"]

        if len(df) == 1 and numeric_cols:
            # 单行结果 - 直接展示数值
            for col in numeric_cols:
                lines.append(f"- **{col}**: {df[col].iloc[0]:,.2f}")
        else:
            # 多行结果 - 显示摘要统计
            lines.append(f"共 **{len(df)}** 条记录\n")
            for col in numeric_cols[:3]:
                lines.append(
                    f"- **{col}**: 合计 {df[col].sum():,.2f}，"
                    f"平均 {df[col].mean():,.2f}，"
                    f"最高 {df[col].max():,.2f}"
                )

        return "\n".join(lines)
