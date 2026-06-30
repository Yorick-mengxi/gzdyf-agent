"""
桂中大药房数据分析 Agent - 主入口
Gradio 双模式：对话分析 + 数据看板
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gradio as gr
import pandas as pd
import time
from typing import List, Dict, Any

from config.settings import AppConfig, config
from db.connector import DatabaseConnector, LocalCache
from db.query_executor import QueryExecutor
from db.cache import CacheManager
from db.remote_connector import RemoteDBConnector
from semantic.engine import SemanticEngine
from harness.firewall import SQLFirewall
from harness.limiter import QueryLimiter
from harness.access_control import AccessControl
from harness.auditor import Auditor
from optimizer.loop import OptimizerLoop
from skills.registry import SkillRegistry
from skills.sales_analysis import SalesAnalysisSkill
from skills.inventory_analysis import InventoryAnalysisSkill
from skills.customer_analysis import CustomerAnalysisSkill
from skills.drug_category import DrugCategorySkill
from utils.logger import setup_logger
from utils.formatter import ResultFormatter
from utils.llm_client import llm_client

from dashboard.data_provider import DashboardDataProvider
from dashboard.charts import DashboardCharts
from dashboard.ui import DashboardUI

logger = setup_logger("pharmacy_agent", config.log_level)

# ============================================================
# 初始化所有模块
# ============================================================

# 优先使用远程 API
remote_db = RemoteDBConnector("http://122.152.220.186:8000")
remote_ok = remote_db.test_connection().get("connected", False)

if remote_ok:
    db_connector = remote_db
    logger.info("使用远程 API 连接数据库")
else:
    db_config = config.db
    db_connector = DatabaseConnector(db_config)
    logger.info("远程 API 不可用，使用直连模式")

cache_manager = CacheManager()
query_executor = QueryExecutor(db_connector, cache_manager)

semantic_engine = SemanticEngine()

firewall = SQLFirewall(config.harness)
limiter = QueryLimiter(config.harness)
access_control = AccessControl(config.harness)
auditor = Auditor()

optimizer = OptimizerLoop(
    semantic_engine=semantic_engine,
    query_executor=query_executor,
    firewall=firewall,
    limiter=limiter,
    auditor=auditor,
    max_retries=config.optimizer.max_retries,
)

skill_registry = SkillRegistry()
skill_registry.register(SalesAnalysisSkill())
skill_registry.register(InventoryAnalysisSkill())
skill_registry.register(CustomerAnalysisSkill())
skill_registry.register(DrugCategorySkill())

# 看板数据层
dashboard_data = DashboardDataProvider(db_connector, cache_manager)
dashboard_charts = DashboardCharts()

# ============================================================
# 系统状态
# ============================================================
db_connected = False
system_ready = False

SHARED_CSS = """
.sql-box { background: #1e1e1e; color: #d4d4d4; font-family: monospace; 
           padding: 12px; border-radius: 6px; font-size: 12px; margin: 8px 0;
           overflow-x: auto; }
.warning-box { background: #fff3cd; border-left: 4px solid #ffc107; 
               padding: 12px; margin: 8px 0; border-radius: 4px; }
footer { visibility: hidden; }
.gradio-container { max-width: 1400px !important; margin: auto !important; }
"""


# ============================================================
# 对话模式 - 处理函数
# ============================================================

# ============================================================
# 对话模式 - 处理函数
# ============================================================

def chat(message, history):
    """对话处理"""
    history.append({"role": "user", "content": message})

    # 特殊命令
    if message.strip().lower() in ["help", "帮助", "/help", "/帮助"]:
        history.append({"role": "assistant", "content": semantic_engine.get_help_text()})
        return "", history

    if message.strip().lower() in ["skills", "技能", "/skills", "/技能"]:
        skills_info = "## 已加载分析技能\n\n"
        for s in skill_registry.list_all():
            skills_info += f"- **{s['name']}**: {s['description']}\n"
            skills_info += f"  触发词: {', '.join(s['triggers'][:5])}\n\n"
        history.append({"role": "assistant", "content": skills_info})
        return "", history

    if message.strip().lower() in ["stats", "统计", "/stats", "/统计"]:
        stats = optimizer.get_optimization_stats()
        audit_stats = stats["auditor"]
        feedback_stats = stats["learner"]["feedback"]
        stats_text = f"""## 系统统计

| 指标 | 值 |
|------|-----|
| 总查询次数 | {audit_stats['total_queries']} |
| 成功率 | {audit_stats['success_rate']} |
| 被拦截次数 | {audit_stats['blocked']} |
| 平均耗时 | {audit_stats['avg_exec_time_ms']}ms |
| 用户反馈均分 | {feedback_stats['avg_rating']} ({feedback_stats['total']}条) |
| 优化模式数 | {stats['learner']['successful_patterns_count']} |
"""
        history.append({"role": "assistant", "content": stats_text})
        return "", history

    # 正常查询
    try:
        result = optimizer.execute(message)
        skill = skill_registry.find_handler(message)

        response_parts = []
        response_parts.append(f"**📋 查询理解**: {result.explanation}")
        if result.was_optimized or result.warnings:
            response_parts.append(f"**置信度**: {result.quality_score:.0%}")
        response_parts.append(f'\n<pre class="sql-box">{result.final_sql}</pre>')

        if result.data:
            df = pd.DataFrame(result.data)
            response_parts.append(
                f"\n**📊 查询结果** ({len(result.data)} 行, {result.total_time_ms}ms):"
            )

            # 始终显示数据表格
            response_parts.append(ResultFormatter.to_markdown_table(result.data))

            # 如果有技能匹配，追加技能分析
            if skill:
                try:
                    skill_result = skill.analyze(result.data)
                    if skill_result.summary and '未查询到' not in skill_result.summary:
                        response_parts.append(skill_result.summary)
                    if skill_result.recommendations:
                        r_text = "\n".join([f"- {r}" for r in skill_result.recommendations])
                        response_parts.append(f'\n🎯 <b>经营建议:</b>\n{r_text}')
                except Exception as e:
                    logger.warning(f"技能分析失败: {e}")

            # 生成 Plotly 图表（替代静态图片）
            if len(result.data) > 1 and len(result.data) <= 100:
                try:
                    import plotly.graph_objects as go
                    df_chart = pd.DataFrame(result.data)
                    # 排除维度/ID列，只保留真正的数值指标
                    dim_cols = set(semantic_engine._dimension_definitions.keys())
                    numeric_cols = [c for c in df_chart.select_dtypes(include=['number']).columns.tolist()
                                    if c not in dim_cols and c not in ['月份', 'month', 'year', '年度']]
                    if numeric_cols:
                        fig = go.Figure()
                        fig.add_trace(go.Bar(
                            x=df_chart[df_chart.columns[0]].astype(str).tolist(),
                            y=df_chart[numeric_cols[0]].astype(float).tolist(),
                            marker_color="#2E86AB",
                            hovertemplate="%{x}<br>¥%{y:,.0f}<extra></extra>",
                        ))
                        fig.update_layout(
                            height=300, margin=dict(l=20, r=20, t=30, b=80),
                            template="plotly_white",
                            xaxis=dict(tickangle=-45, type="category"),
                            yaxis=dict(tickformat=",.0f"),
                        )
                        response_parts.append(
                            f'\n<div style="margin-top:12px;">{fig.to_html(include_plotlyjs="cdn", full_html=False)}</div>'
                        )
                except Exception as e:
                    logger.warning(f"图表生成失败: {e}")
        else:
            response_parts.append("\n⚠️ 查询未返回数据")

        if result.warnings:
            w_text = "\n".join([f"- {w}" for w in result.warnings])
            response_parts.append(f'\n<div class="warning-box">⚠️ <b>提示:</b>\n{w_text}</div>')

        if result.suggestions:
            s_text = "\n".join([f"- {s}" for s in result.suggestions])
            response_parts.append(f'\n💡 <b>建议:</b>\n{s_text}')

        # LLM 结果解读
        if result.data and len(result.data) > 0:
            try:
                llm_insight = llm_client.interpret_result(
                    message, result.data, result.explanation, len(result.data)
                )
                if llm_insight:
                    response_parts.append(llm_insight)
            except Exception as e:
                logger.warning(f"LLM解读失败: {e}")

        history.append({"role": "assistant", "content": "\n".join(response_parts)})
    except Exception as e:
        logger.error(f"查询异常: {e}")
        history.append({"role": "assistant", "content": f"❌ 处理查询时发生错误: {str(e)}"})

    return "", history


def vote_response(rating, history):
    """用户评分反馈"""
    if history and rating is not None:
        last_user_msg = ""
        last_sql = ""
        for msg in reversed(history):
            if msg["role"] == "user":
                last_user_msg = msg["content"]
                break
        for msg in reversed(history):
            if msg["role"] == "assistant" and "<pre" in msg["content"]:
                import re
                match = re.search(r'<pre[^>]*>(.*?)</pre>', msg["content"], re.DOTALL)
                if match:
                    last_sql = match.group(1).strip()
                break
        optimizer.record_feedback(last_user_msg, last_sql, rating)
    return history


# ============================================================
# 看板模式 - 处理函数
# ============================================================

def dashboard_refresh_kpi(store, days):
    """刷新KPI卡片"""
    kpi = dashboard_data.get_kpi_cards(store, days)
    return dashboard_charts.render_kpi_html(kpi)


def dashboard_refresh_trend(store, days):
    """刷新趋势图"""
    data = dashboard_data.get_sales_trend(store, days)
    return dashboard_charts.sales_trend_chart(data, f"📈 销售趋势 — 最近{days}天")


def dashboard_refresh_category(store, days):
    """刷新品类分布"""
    data = dashboard_data.get_category_distribution(store, days)
    return dashboard_charts.category_pie_chart(data, f"🍩 品类分布 — 最近{days}天")


def dashboard_refresh_store(days):
    """刷新门店对比"""
    data = dashboard_data.get_store_comparison(days)
    return dashboard_charts.store_comparison_chart(data, f"🏪 门店销售对比 — 最近{days}天")


def dashboard_refresh_products(store, days):
    """刷新商品排行"""
    data = dashboard_data.get_top_products(store, days, 10)
    return dashboard_charts.top_products_chart(data, f"🏆 畅销商品 TOP10 — 最近{days}天")


def dashboard_refresh_hourly(store, days):
    """刷新时段分布"""
    data = dashboard_data.get_hourly_pattern(store, days)
    return dashboard_charts.hourly_pattern_chart(data, f"⏰ 客流时段分布 — 最近{days}天")


def dashboard_refresh_table(store, days):
    """刷新汇总表格"""
    data = dashboard_data.get_store_comparison(days)
    if not data:
        return pd.DataFrame()
    df = pd.DataFrame(data)
    if "sales" in df.columns:
        df["销售额"] = df["sales"].apply(lambda x: f"¥{x:,.0f}")
    if "profit_rate" in df.columns:
        df["毛利率"] = df["profit_rate"].apply(lambda x: f"{x:.1f}%")
    if "avg_order" in df.columns:
        df["客单价"] = df["avg_order"].apply(lambda x: f"¥{x:,.0f}")
    if "orders" in df.columns:
        df["订单数"] = df["orders"].apply(lambda x: f"{x:,}")
    display_cols = [c for c in ["name", "销售额", "订单数", "毛利率", "客单价"] if c in df.columns]
    if not display_cols:
        return df
    df = df[display_cols]
    if "name" in df.columns:
        df = df.rename(columns={"name": "门店"})
    return df


def dashboard_refresh_all(store, days):
    """刷新看板全部数据"""
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return (
        dashboard_refresh_kpi(store, days),
        dashboard_refresh_trend(store, days),
        dashboard_refresh_category(store, days),
        dashboard_refresh_store(days),
        dashboard_refresh_products(store, days),
        dashboard_refresh_hourly(store, days),
        dashboard_refresh_table(store, days),
        f"✅ 已刷新 — {ts}",
        f"最后更新: {ts}",
    )


# ============================================================
# 构建 Gradio UI - 双Tab布局
# ============================================================

with gr.Blocks(title="桂中大药房数据分析 Agent") as app:
    # 顶部标题
    gr.Markdown("""
    # 🏥 桂中大药房数据分析平台
    **语义层** · **Harness边界管理** · **Loop自我优化** · **Skill插件空间** · **数据看板**
    """)

    # 数据库状态（自动连接远程API）
    db_status_text = "✅ 已连接数据库 (远程API)" if remote_ok else "⚠️ 远程API不可用，使用模拟数据"
    with gr.Row():
        connect_status = gr.Textbox(
            label="", value=db_status_text,
            interactive=False, show_label=False, container=False,
        )
        refresh_conn_btn = gr.Button("🔄 重试连接", variant="secondary", size="sm", scale=0)

    def retry_connection():
        global remote_ok, db_connector, query_executor, dashboard_data, optimizer
        remote_db2 = RemoteDBConnector("http://122.152.220.186:8000")
        ok = remote_db2.test_connection().get("connected", False)
        if ok:
            db_connector = remote_db2
            query_executor = QueryExecutor(db_connector, cache_manager)
            dashboard_data = DashboardDataProvider(db_connector, cache_manager)
            optimizer = OptimizerLoop(semantic_engine, query_executor, firewall, limiter, auditor, max_retries=config.optimizer.max_retries)
            return "✅ 已连接数据库 (远程API)"
        return "❌ 连接失败，使用模拟数据"

    refresh_conn_btn.click(retry_connection, outputs=[connect_status])

    # ============================================
    # 双Tab：看板 | 对话分析
    # ============================================
    with gr.Tabs() as tabs:
        # ---------- Tab 1: 数据看板 ----------
        with gr.TabItem("📊 数据看板", id="dashboard"):
            with gr.Row():
                with gr.Column(scale=1):
                    dash_store = gr.Dropdown(
                        choices=dashboard_data.get_available_stores(),
                        value="all", label="🏪 门店筛选",
                    )
                with gr.Column(scale=1):
                    dash_days = gr.Slider(
                        7, 90, value=30, step=1,
                        label="📅 时间范围（天）",
                    )
                with gr.Column(scale=1):
                    dash_refresh_btn = gr.Button(
                        "🔄 刷新看板", variant="secondary", size="sm"
                    )
                    dash_status = gr.Textbox(
                        label="", value="就绪", interactive=False,
                        show_label=False, container=False,
                    )

            # KPI 卡片
            dash_kpi = gr.HTML(value=dashboard_refresh_kpi("all", 30))

            # 图表行1：趋势 + 品类
            with gr.Row():
                dash_trend = gr.Plot(
                    value=dashboard_refresh_trend("all", 30),
                    show_label=False,
                )
                dash_category = gr.Plot(
                    value=dashboard_refresh_category("all", 30),
                    show_label=False,
                )

            # 图表行2：门店 + 商品
            with gr.Row():
                dash_store_chart = gr.Plot(
                    value=dashboard_refresh_store(30),
                    show_label=False,
                )
                dash_products = gr.Plot(
                    value=dashboard_refresh_products("all", 30),
                    show_label=False,
                )

            # 图表行3：时段 + 数据表
            with gr.Row():
                dash_hourly = gr.Plot(
                    value=dashboard_refresh_hourly("all", 30),
                    show_label=False,
                )
                dash_table = gr.Dataframe(
                    value=dashboard_refresh_table("all", 30),
                    label="📋 门店数据明细",
                    interactive=False,
                )

            dash_update_time = gr.Textbox(
                label="", value="最后更新: --",
                interactive=False, show_label=False, container=False,
            )

        # ---------- Tab 2: AI 对话分析 ----------
        with gr.TabItem("💬 AI 对话分析", id="chat"):
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### 📋 快捷操作")
                    gr.Markdown("""
                    - 输入 `help` 查看可用指标和维度
                    - 输入 `skills` 查看已加载技能
                    - 输入 `stats` 查看系统统计
                    """)
                    gr.Markdown("### 👍 反馈评分")
                    rating = gr.Slider(1, 5, value=3, step=1, label="对本次回答评分")

                    gr.Markdown("### 💡 示例问题")
                    gr.Markdown("""
                    - 本月各门店的销售额
                    - 最近7天毛利率趋势
                    - 处方药占比最高的5家门店
                    - 畅销品TOP10
                    - 客单价最高的门店
                    - 各品类销售占比
                    """)

                with gr.Column(scale=2):
                    chatbot = gr.Chatbot(label="对话", height=550)
                    with gr.Row():
                        msg_input = gr.Textbox(
                            label="",
                            placeholder="输入您的问题... 例如：本月各门店的销售额是多少？",
                            scale=9, show_label=False,
                        )
                        send_btn = gr.Button("发送", variant="primary", scale=1)

    # ============================================================
    # 事件绑定
    # ============================================================

    # 对话事件
    send_btn.click(chat, inputs=[msg_input, chatbot], outputs=[msg_input, chatbot])
    msg_input.submit(chat, inputs=[msg_input, chatbot], outputs=[msg_input, chatbot])
    rating.change(vote_response, inputs=[rating, chatbot], outputs=[chatbot])

    # 看板事件
    dash_refresh_btn.click(
        dashboard_refresh_all,
        inputs=[dash_store, dash_days],
        outputs=[dash_kpi, dash_trend, dash_category, dash_store_chart,
                 dash_products, dash_hourly, dash_table,
                 dash_status, dash_update_time],
    )

    dash_store.change(
        dashboard_refresh_all,
        inputs=[dash_store, dash_days],
        outputs=[dash_kpi, dash_trend, dash_category, dash_store_chart,
                 dash_products, dash_hourly, dash_table,
                 dash_status, dash_update_time],
    )

    dash_days.change(
        dashboard_refresh_all,
        inputs=[dash_store, dash_days],
        outputs=[dash_kpi, dash_trend, dash_category, dash_store_chart,
                 dash_products, dash_hourly, dash_table,
                 dash_status, dash_update_time],
    )


# ============================================================
# 启动
# ============================================================

if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════╗
    ║   🏥 桂中大药房数据分析平台                 ║
    ║                                             ║
    ║   📊 数据看板 — KPI+趋势+品类+门店+排行     ║
    ║   💬 AI对话 — 自然语言查询+语义理解         ║
    ║                                             ║
    ║   语义层: 腾讯文档 Smartsheet               ║
    ║   边界管理: SQL防火墙 + 限流 + 审计         ║
    ║   自我优化: 3次重试 + 自动纠错              ║
    ║   技能空间: 4个分析技能                     ║
    ║                                             ║
    ║   启动地址: http://0.0.0.0:7860             ║
    ╚═══════════════════════════════════════════════╝
    """)

    app.launch(
        server_name="0.0.0.0",
        server_port=config.app_port,
        share=False,
        show_error=True,
        css=SHARED_CSS,
    )
