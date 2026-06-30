"""
看板可视化引擎 - 使用 Plotly 生成交互式图表
"""
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
from typing import Dict, List, Any, Optional

# 桂中大药房品牌色系
BRAND_COLORS = {
    "primary": "#2E86AB",      # 主色-深蓝
    "secondary": "#A23B72",    # 辅色-紫红
    "accent": "#F18F01",       # 强调-橙色
    "success": "#2CA02C",      # 成功-绿色
    "warning": "#E4572E",      # 警告-红橙
    "info": "#54A0FF",         # 信息-天蓝
    "bg_light": "#F8F9FA",     # 浅灰背景
    "text": "#2C3E50",         # 文字色
    "grid": "#E9ECEF",         # 网格线
}

# 图表配色方案
CHART_COLORS = [
    "#2E86AB", "#A23B72", "#F18F01", "#2CA02C", "#E4572E",
    "#54A0FF", "#8E44AD", "#1ABC9C", "#E74C3C", "#F39C12",
    "#3498DB", "#2ECC71", "#9B59B6", "#E67E22", "#1ABC9C",
]

# Plotly 通用模板
PLOTLY_TEMPLATE = go.layout.Template()
PLOTLY_TEMPLATE.layout = go.Layout(
    font=dict(family="Arial, sans-serif", size=12, color=BRAND_COLORS["text"]),
    plot_bgcolor=BRAND_COLORS["bg_light"],
    paper_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=20, r=20, t=40, b=20),
    xaxis=dict(gridcolor=BRAND_COLORS["grid"], showgrid=True, zeroline=False),
    yaxis=dict(gridcolor=BRAND_COLORS["grid"], showgrid=True, zeroline=False),
    hovermode="x unified",
)


class DashboardCharts:
    """看板图表生成器"""

    # ============================================================
    # KPI 卡片（HTML 渲染，不用 Plotly）
    # ============================================================

    @staticmethod
    def render_kpi_html(kpi_data: Dict[str, Any]) -> str:
        """渲染KPI卡片HTML"""
        cards = []
        icons = {
            "sales_amount": "💰", "order_count": "📋",
            "gross_profit_rate": "📈", "avg_order_value": "🛒",
            "sku_count": "📦", "member_ratio": "👥",
        }
        labels = {
            "sales_amount": "销售额", "order_count": "订单数",
            "gross_profit_rate": "毛利率", "avg_order_value": "客单价",
            "sku_count": "动销SKU", "member_ratio": "会员占比",
        }

        for key, info in kpi_data.items():
            value = info["value"]
            change = info.get("change", 0)
            unit = info.get("unit", "")

            # 格式化数值
            if unit == "元":
                if abs(value) >= 10000:
                    formatted = f"{value/10000:.1f}万"
                else:
                    formatted = f"{value:,.0f}"
            elif unit == "%":
                formatted = f"{value:.1f}%"
            elif isinstance(value, float):
                formatted = f"{value:,.1f}"
            else:
                formatted = f"{value:,}"

            # 变化箭头
            if change > 0:
                arrow = "↑"
                change_color = "#2CA02C" if key != "gross_profit_rate" or change > 0 else "#E4572E"
            elif change < 0:
                arrow = "↓"
                change_color = "#E4572E" if key != "gross_profit_rate" or change < 0 else "#2CA02C"
            else:
                arrow = "→"
                change_color = "#999"

            icon = icons.get(key, "📊")
            label = labels.get(key, key)

            card = f"""
            <div style="
                background: white;
                border-radius: 12px;
                padding: 16px 14px;
                text-align: center;
                box-shadow: 0 2px 8px rgba(0,0,0,0.06);
                border: 1px solid #eee;
                min-width: 130px;
                flex: 1;
            ">
                <div style="font-size: 22px; margin-bottom: 6px;">{icon}</div>
                <div style="font-size: 11px; color: #888; margin-bottom: 4px;">{label}</div>
                <div style="font-size: 22px; font-weight: 700; color: #2C3E50;">
                    {formatted}<span style="font-size:13px;font-weight:400;color:#999;">{unit}</span>
                </div>
                <div style="font-size: 12px; color: {change_color}; margin-top: 4px;">
                    {arrow} {abs(change):.1f}% <span style="color:#999;">同比</span>
                </div>
            </div>
            """
            cards.append(card)

        return f"""
        <div style="display: flex; gap: 12px; flex-wrap: wrap; justify-content: space-between;">
            {''.join(cards)}
        </div>
        """

    # ============================================================
    # 销售趋势图（折线+柱状组合）
    # ============================================================

    @staticmethod
    def sales_trend_chart(data: List[Dict], title: str = "销售趋势") -> go.Figure:
        """销售趋势图 - 柱状图+折线图组合"""
        df = pd.DataFrame(data)
        if df.empty:
            return go.Figure()

        fig = make_subplots(specs=[[{"secondary_y": True}]])

        # 柱状图 - 销售额
        fig.add_trace(
            go.Bar(
                x=df["date"], y=df["sales"],
                name="销售额", marker_color=BRAND_COLORS["primary"],
                opacity=0.85, hovertemplate="%{x}<br>销售额: ¥%{y:,.0f}<extra></extra>",
            ),
            secondary_y=False,
        )

        # 折线图 - 订单数
        if "orders" in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df["date"], y=df["orders"],
                    name="订单数", mode="lines+markers",
                    line=dict(color=BRAND_COLORS["secondary"], width=2),
                    marker=dict(size=5),
                    hovertemplate="%{x}<br>订单数: %{y}<extra></extra>",
                ),
                secondary_y=True,
            )

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            height=350,
        )
        fig.update_yaxes(title_text="销售额 (元)", secondary_y=False, gridcolor=BRAND_COLORS["grid"])
        fig.update_yaxes(title_text="订单数", secondary_y=True, gridcolor=None)
        fig.update_xaxes(title_text="")

        return fig

    # ============================================================
    # 门店对比图（横向柱状图）
    # ============================================================

    @staticmethod
    def store_comparison_chart(data: List[Dict], title: str = "各门店销售对比") -> go.Figure:
        """门店横向对比柱状图"""
        df = pd.DataFrame(data)
        if df.empty:
            return go.Figure()

        df = df.sort_values("sales", ascending=True)

        fig = go.Figure()

        # 销售额柱状图
        fig.add_trace(go.Bar(
            y=df["name"], x=df["sales"],
            orientation="h",
            name="销售额",
            marker=dict(
                color=df["profit_rate"].values,
                colorscale=["#F18F01", "#2E86AB", "#2CA02C"],
                colorbar=dict(title="毛利率%", thickness=12, x=1.02),
                showscale=True,
            ),
            hovertemplate="<b>%{y}</b><br>销售额: ¥%{x:,.0f}<br>毛利率: %{marker.color:.1f}%<extra></extra>",
            text=[f"¥{v:,.0f}" for v in df["sales"].values],
            textposition="outside",
            textfont=dict(size=11),
        ))

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            height=380,
            showlegend=False,
            xaxis=dict(title="销售额 (元)", gridcolor=BRAND_COLORS["grid"]),
            yaxis=dict(title="", autorange="reversed"),
            margin=dict(l=20, r=60, t=40, b=20),
        )

        return fig

    # ============================================================
    # 品类分布图（饼图/环形图）
    # ============================================================

    @staticmethod
    def category_pie_chart(data: List[Dict], title: str = "品类销售分布") -> go.Figure:
        """品类环形图"""
        df = pd.DataFrame(data)
        if df.empty:
            return go.Figure()

        fig = go.Figure()

        fig.add_trace(go.Pie(
            labels=df["name"],
            values=df["sales"],
            hole=0.55,
            textinfo="label+percent",
            textposition="outside",
            marker=dict(colors=CHART_COLORS[:len(df)]),
            hovertemplate="<b>%{label}</b><br>销售额: ¥%{value:,.0f}<br>占比: %{percent}<extra></extra>",
            textfont=dict(size=11),
        ))

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            height=380,
            showlegend=False,
            margin=dict(l=20, r=20, t=40, b=20),
        )

        return fig

    # ============================================================
    # 商品排行图（横向柱状图）
    # ============================================================

    @staticmethod
    def top_products_chart(data: List[Dict], title: str = "畅销品 TOP10") -> go.Figure:
        """商品排行横向柱状图"""
        df = pd.DataFrame(data)
        if df.empty:
            return go.Figure()

        df = df.sort_values("sales", ascending=True)

        fig = go.Figure()

        fig.add_trace(go.Bar(
            y=df["name"], x=df["sales"],
            orientation="h",
            name="销售额",
            marker_color=BRAND_COLORS["accent"],
            opacity=0.9,
            hovertemplate="<b>%{y}</b><br>销售额: ¥%{x:,.0f}<br>品类: %{customdata}<extra></extra>",
            customdata=df["category"].values if "category" in df.columns else [],
            text=[f"¥{v:,.0f}" for v in df["sales"].values],
            textposition="outside",
            textfont=dict(size=11),
        ))

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            height=380,
            showlegend=False,
            xaxis=dict(title="销售额 (元)", gridcolor=BRAND_COLORS["grid"]),
            yaxis=dict(title="", autorange="reversed"),
            margin=dict(l=20, r=40, t=40, b=20),
        )

        return fig

    # ============================================================
    # 时段热力图（按小时分布）
    # ============================================================

    @staticmethod
    def hourly_pattern_chart(data: List[Dict], title: str = "客流时段分布") -> go.Figure:
        """24小时销售分布"""
        df = pd.DataFrame(data)
        if df.empty:
            return go.Figure()

        fig = go.Figure()

        # 面积图
        fig.add_trace(go.Scatter(
            x=df["hour"], y=df["sales"],
            mode="lines",
            fill="tozeroy",
            name="销售额",
            line=dict(color=BRAND_COLORS["primary"], width=2),
            fillcolor="rgba(46, 134, 171, 0.15)",
            hovertemplate="%{x}:00<br>销售额: ¥%{y:,.0f}<extra></extra>",
        ))

        # 标记峰值
        if len(df) > 0:
            max_idx = df["sales"].idxmax()
            fig.add_trace(go.Scatter(
                x=[df.iloc[max_idx]["hour"]],
                y=[df.iloc[max_idx]["sales"]],
                mode="markers+text",
                name="峰值",
                marker=dict(color=BRAND_COLORS["secondary"], size=12, symbol="star"),
                text=["高峰时段"],
                textposition="top center",
                textfont=dict(size=11, color=BRAND_COLORS["secondary"]),
                showlegend=False,
            ))

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            height=300,
            showlegend=False,
            xaxis=dict(
                title="时间",
                tickmode="linear",
                dtick=2,
                gridcolor=BRAND_COLORS["grid"],
            ),
            yaxis=dict(title="销售额 (元)", gridcolor=BRAND_COLORS["grid"]),
        )

        return fig

    # ============================================================
    # 综合仪表盘
    # ============================================================

    @staticmethod
    def gauge_chart(value: float, max_value: float, title: str,
                    unit: str = "%", color: str = None) -> go.Figure:
        """仪表盘指示器"""
        color = color or BRAND_COLORS["primary"]

        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=value,
            title={"text": title, "font": {"size": 14}},
            number={"suffix": unit, "font": {"size": 28, "color": BRAND_COLORS["text"]}},
            gauge={
                "axis": {"range": [0, max_value], "tickwidth": 1},
                "bar": {"color": color},
                "bgcolor": "white",
                "borderwidth": 1,
                "bordercolor": BRAND_COLORS["grid"],
                "steps": [
                    {"range": [0, max_value * 0.5], "color": "rgba(0,0,0,0.03)"},
                    {"range": [max_value * 0.5, max_value * 0.8], "color": "rgba(0,0,0,0.05)"},
                    {"range": [max_value * 0.8, max_value], "color": "rgba(0,0,0,0.08)"},
                ],
            },
        ))

        fig.update_layout(
            height=200,
            margin=dict(l=20, r=20, t=40, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
        )

        return fig

    # ============================================================
    # 同比趋势对比图
    # ============================================================

    @staticmethod
    def yoy_comparison_chart(current: List[Dict], previous: List[Dict],
                             title: str = "同比对比") -> go.Figure:
        """同比对比图"""
        df_curr = pd.DataFrame(current)
        df_prev = pd.DataFrame(previous)

        fig = go.Figure()

        if not df_curr.empty:
            fig.add_trace(go.Scatter(
                x=df_curr["date"], y=df_curr["sales"],
                name="本期", mode="lines",
                line=dict(color=BRAND_COLORS["primary"], width=3),
                hovertemplate="本期 %{x}<br>¥%{y:,.0f}<extra></extra>",
            ))

        if not df_prev.empty:
            fig.add_trace(go.Scatter(
                x=df_prev["date"], y=df_prev["sales"],
                name="同期", mode="lines",
                line=dict(color=BRAND_COLORS["grid"], width=2, dash="dash"),
                hovertemplate="同期 %{x}<br>¥%{y:,.0f}<extra></extra>",
            ))

        fig.update_layout(
            template=PLOTLY_TEMPLATE,
            title=dict(text=title, font=dict(size=16), x=0),
            height=350,
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
        )
        fig.update_yaxes(title_text="销售额 (元)", gridcolor=BRAND_COLORS["grid"])
        fig.update_xaxes(title_text="")

        return fig
