"""
看板 UI - Gradio 交互式数据看板
包含 KPI 卡片、趋势图、门店对比、品类分布、商品排行等模块
"""
import gradio as gr
import plotly.graph_objects as go
import pandas as pd
from typing import Dict, List, Any, Optional
import time

from dashboard.data_provider import DashboardDataProvider
from dashboard.charts import DashboardCharts


class DashboardUI:
    """数据看板 UI 构建器"""

    def __init__(self, data_provider: DashboardDataProvider):
        self.data = data_provider
        self.charts = DashboardCharts()
        self._last_refresh = 0

    def build(self) -> gr.Blocks:
        """构建完整的看板界面"""
        with gr.Blocks() as dashboard:
            # 顶部标题栏
            with gr.Row():
                gr.Markdown("""
                # 🏥 桂中大药房 — 数据分析看板
                """)
                refresh_btn = gr.Button("🔄 刷新数据", variant="secondary",
                                        size="sm", scale=0)

            # 筛选栏
            with gr.Row():
                with gr.Column(scale=1):
                    store_dropdown = gr.Dropdown(
                        choices=self.data.get_available_stores(),
                        value="all",
                        label="🏪 选择门店",
                        interactive=True,
                    )
                with gr.Column(scale=1):
                    days_slider = gr.Slider(
                        minimum=7, maximum=90, value=30, step=1,
                        label="📅 时间范围（天）",
                    )
                with gr.Column(scale=1):
                    refresh_status = gr.Textbox(
                        label="", value="就绪", interactive=False,
                        show_label=False, container=False,
                    )

            # ============================================
            # KPI 卡片行
            # ============================================
            kpi_html = gr.HTML(
                value=self._render_kpi_cards("all", 30),
                elem_id="kpi-cards",
            )

            # ============================================
            # 第一行图表：趋势图 + 品类分布
            # ============================================
            with gr.Row():
                with gr.Column(scale=2):
                    trend_chart = gr.Plot(
                        value=self._render_trend_chart("all", 30),
                        label="",
                        show_label=False,
                    )
                with gr.Column(scale=1):
                    category_chart = gr.Plot(
                        value=self._render_category_chart("all", 30),
                        label="",
                        show_label=False,
                    )

            # ============================================
            # 第二行图表：门店对比 + 商品排行
            # ============================================
            with gr.Row():
                with gr.Column(scale=1):
                    store_chart = gr.Plot(
                        value=self._render_store_chart(30),
                        label="",
                        show_label=False,
                    )
                with gr.Column(scale=1):
                    product_chart = gr.Plot(
                        value=self._render_product_chart("all", 30),
                        label="",
                        show_label=False,
                    )

            # ============================================
            # 第三行：时段分布 + 数据表格
            # ============================================
            with gr.Row():
                with gr.Column(scale=1):
                    hourly_chart = gr.Plot(
                        value=self._render_hourly_chart("all", 30),
                        label="",
                        show_label=False,
                    )
                with gr.Column(scale=1):
                    data_table = gr.Dataframe(
                        value=self._render_summary_table("all", 30),
                        label="📋 数据明细",
                        interactive=False,
                        max_rows=10,
                    )

            # ============================================
            # 底部状态栏
            # ============================================
            with gr.Row():
                last_update = gr.Textbox(
                    value=self._format_update_time(),
                    label="", interactive=False,
                    show_label=False, container=False,
                    elem_classes=["status-bar"],
                )

            # ============================================
            # 事件绑定
            # ============================================

            def refresh_all(store, days):
                return (
                    self._render_kpi_cards(store, days),
                    self._render_trend_chart(store, days),
                    self._render_category_chart(store, days),
                    self._render_store_chart(days),
                    self._render_product_chart(store, days),
                    self._render_hourly_chart(store, days),
                    self._render_summary_table(store, days),
                    f"✅ 已刷新 — {self._format_update_time()}",
                    self._format_update_time(),
                )

            # 筛选器变化时自动刷新
            store_dropdown.change(
                refresh_all,
                inputs=[store_dropdown, days_slider],
                outputs=[kpi_html, trend_chart, category_chart, store_chart,
                         product_chart, hourly_chart, data_table,
                         refresh_status, last_update],
            )

            days_slider.change(
                refresh_all,
                inputs=[store_dropdown, days_slider],
                outputs=[kpi_html, trend_chart, category_chart, store_chart,
                         product_chart, hourly_chart, data_table,
                         refresh_status, last_update],
            )

            # 手动刷新
            refresh_btn.click(
                refresh_all,
                inputs=[store_dropdown, days_slider],
                outputs=[kpi_html, trend_chart, category_chart, store_chart,
                         product_chart, hourly_chart, data_table,
                         refresh_status, last_update],
            )

        return dashboard

    # ============================================================
    # 渲染方法
    # ============================================================

    def _render_kpi_cards(self, store: str, days: int) -> str:
        kpi = self.data.get_kpi_cards(store, days)
        return self.charts.render_kpi_html(kpi)

    def _render_trend_chart(self, store: str, days: int) -> go.Figure:
        data = self.data.get_sales_trend(store, days)
        return self.charts.sales_trend_chart(
            data, f"📈 销售趋势 — 最近{days}天"
        )

    def _render_category_chart(self, store: str, days: int) -> go.Figure:
        data = self.data.get_category_distribution(store, days)
        return self.charts.category_pie_chart(
            data, f"🍩 品类分布 — 最近{days}天"
        )

    def _render_store_chart(self, days: int) -> go.Figure:
        data = self.data.get_store_comparison(days)
        return self.charts.store_comparison_chart(
            data, f"🏪 门店销售对比 — 最近{days}天"
        )

    def _render_product_chart(self, store: str, days: int) -> go.Figure:
        data = self.data.get_top_products(store, days, 10)
        return self.charts.top_products_chart(
            data, f"🏆 畅销商品 TOP10 — 最近{days}天"
        )

    def _render_hourly_chart(self, store: str, days: int) -> go.Figure:
        data = self.data.get_hourly_pattern(store, days)
        return self.charts.hourly_pattern_chart(
            data, f"⏰ 客流时段分布 — 最近{days}天"
        )

    def _render_summary_table(self, store: str, days: int) -> pd.DataFrame:
        """门店汇总数据表"""
        data = self.data.get_store_comparison(days)
        if not data:
            return pd.DataFrame()

        df = pd.DataFrame(data)
        # 格式化
        if "sales" in df.columns:
            df["销售额"] = df["sales"].apply(lambda x: f"¥{x:,.0f}")
        if "profit_rate" in df.columns:
            df["毛利率"] = df["profit_rate"].apply(lambda x: f"{x:.1f}%")
        if "avg_order" in df.columns:
            df["客单价"] = df["avg_order"].apply(lambda x: f"¥{x:,.0f}")
        if "orders" in df.columns:
            df["订单数"] = df["orders"].apply(lambda x: f"{x:,}")

        display_cols = []
        for c in ["name", "销售额", "订单数", "毛利率", "客单价"]:
            if c in df.columns:
                display_cols.append(c)

        if not display_cols:
            return df

        df = df[display_cols]
        if "name" in df.columns:
            df = df.rename(columns={"name": "门店"})

        return df

    def _format_update_time(self) -> str:
        from datetime import datetime
        return f"最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"


# 独立启动支持
if __name__ == "__main__":
    from dashboard.data_provider import DashboardDataProvider
    provider = DashboardDataProvider()
    ui = DashboardUI(provider)
    dashboard = ui.build()
    dashboard.launch(server_name="0.0.0.0", server_port=7861)
