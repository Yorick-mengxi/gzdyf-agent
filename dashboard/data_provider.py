"""
看板数据接口层 - 提供预定义的分析查询和KPI计算
支持真实MySQL数据和模拟数据两种模式
"""
import time
import random
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

import pandas as pd

from db.connector import DatabaseConnector
from db.cache import CacheManager
from utils.logger import logger


@dataclass
class DashboardConfig:
    """看板配置"""
    refresh_interval: int = 300  # 自动刷新间隔（秒）
    use_cache: bool = True
    cache_ttl: int = 300
    default_store: str = "all"   # 默认门店（all=全部）
    default_days: int = 30       # 默认时间范围（天）


class DashboardDataProvider:
    """
    看板数据提供者

    职责：
    1. 从数据库获取真实数据
    2. 数据不可用时提供模拟演示数据
    3. 数据聚合和KPI计算
    4. 缓存管理
    """

    def __init__(self, connector: DatabaseConnector = None,
                 cache: CacheManager = None):
        self.connector = connector
        self.cache = cache or CacheManager()
        self.config = DashboardConfig()
        self._db_available = False
        self._schema_info: Dict[str, List[Dict]] = {}
        self._table_mapping: Dict[str, str] = {}  # 语义→实际表名

        if connector:
            self._probe_database()

    def _probe_database(self):
        """探测数据库结构，建立映射"""
        try:
            result = self.connector.test_connection()
            if result["connected"]:
                self._schema_info = self.connector.get_all_schemas()
                self._db_available = True
                self._build_table_mapping()
                logger.info(f"看板数据源: 已连接数据库, {len(self._schema_info)} 张表")
            else:
                logger.warning("看板数据源: 数据库未连接，使用模拟数据")
        except Exception as e:
            logger.warning(f"看板数据源: 数据库探测失败 ({e})，使用模拟数据")

    def _build_table_mapping(self):
        """根据数据库实际表结构建立语义映射"""
        table_names = [t.lower() for t in self._schema_info.keys()]
        candidates = {
            "sales": ["sales_order", "sales", "orders", "order_detail", "sale"],
            "product": ["product", "products", "drug", "goods", "item"],
            "store": ["store", "stores", "branch", "shop", "pharmacy"],
            "inventory": ["inventory", "stock", "warehouse"],
            "member": ["member", "customer", "members", "customers"],
            "category": ["category", "categories", "drug_category"],
        }
        for logical, names in candidates.items():
            for name in names:
                if name in table_names:
                    self._table_mapping[logical] = name
                    break

        # 默认映射
        if not self._table_mapping:
            for logical, names in candidates.items():
                for name in names:
                    for real_name in table_names:
                        if name in real_name:
                            self._table_mapping[logical] = real_name
                            break
                    if logical in self._table_mapping:
                        break

        logger.info(f"看板表映射: {self._table_mapping}")

    @property
    def is_db_available(self) -> bool:
        return self._db_available

    # ============================================================
    # KPI 核心指标
    # ============================================================

    def get_kpi_cards(self, store: str = "all", days: int = None) -> Dict[str, Any]:
        """
        获取看板顶部KPI卡片数据

        Returns:
            {
                "sales_amount": {"value": 123456, "change": 12.5, "unit": "元"},
                "order_count": {"value": 890, "change": 5.3, "unit": "笔"},
                "gross_profit_rate": {"value": 32.5, "change": -1.2, "unit": "%"},
                "avg_order_value": {"value": 138.7, "change": 6.8, "unit": "元"},
                "sku_count": {"value": 1523, "change": 2.1, "unit": "个"},
                "member_ratio": {"value": 68.3, "change": 3.5, "unit": "%"},
            }
        """
        days = days or self.config.default_days

        if self._db_available:
            return self._get_kpi_from_db(store, days)
        return self._get_kpi_mock(store, days)

    def _get_kpi_from_db(self, store: str, days: int) -> Dict[str, Any]:
        """从数据库获取KPI"""
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            store_filter = "" if store == "all" else f"AND store_name = '{store}'"

            sql = f"""
                SELECT 
                    COALESCE(SUM(sale_amount), 0) AS total_sales,
                    COALESCE(COUNT(DISTINCT order_id), 0) AS order_count,
                    COALESCE(
                        (SUM(sale_amount) - SUM(cost_amount)) / NULLIF(SUM(sale_amount), 0) * 100,
                        0
                    ) AS gross_profit_rate,
                    COALESCE(SUM(sale_amount) / NULLIF(COUNT(DISTINCT order_id), 0), 0) AS avg_order_value,
                    COALESCE(COUNT(DISTINCT product_id), 0) AS sku_count
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                {store_filter}
            """
            data = self.connector.execute_query(sql)

            # 同期对比
            prev_sql = f"""
                SELECT COALESCE(SUM(sale_amount), 0) AS prev_sales
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days * 2} DAY)
                  AND sale_date < DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                  {store_filter}
            """
            prev_data = self.connector.execute_query(prev_sql)

            current_sales = data[0]["total_sales"] if data else 0
            prev_sales = prev_data[0]["prev_sales"] if prev_data else 0
            sales_change = ((current_sales - prev_sales) / prev_sales * 100) if prev_sales else 0

            return {
                "sales_amount": {"value": round(current_sales, 2), "change": round(sales_change, 1), "unit": "元"},
                "order_count": {"value": data[0]["order_count"] if data else 0, "change": 0, "unit": "笔"},
                "gross_profit_rate": {"value": round(data[0]["gross_profit_rate"], 1) if data else 0, "change": 0, "unit": "%"},
                "avg_order_value": {"value": round(data[0]["avg_order_value"], 2) if data else 0, "change": 0, "unit": "元"},
                "sku_count": {"value": data[0]["sku_count"] if data else 0, "change": 0, "unit": "个"},
                "member_ratio": {"value": 0, "change": 0, "unit": "%"},
            }
        except Exception as e:
            logger.error(f"KPI查询失败: {e}")
            return self._get_kpi_mock(store, days)

    def _get_kpi_mock(self, store: str, days: int) -> Dict[str, Any]:
        """生成模拟KPI数据"""
        seed = hash(f"{store}_{days}") % 1000
        random.seed(seed)

        base_sales = 850000 + random.randint(-100000, 200000)
        return {
            "sales_amount": {"value": round(base_sales, 2), "change": round(random.uniform(-10, 25), 1), "unit": "元"},
            "order_count": {"value": random.randint(3000, 8000), "change": round(random.uniform(-8, 15), 1), "unit": "笔"},
            "gross_profit_rate": {"value": round(random.uniform(28, 38), 1), "change": round(random.uniform(-3, 5), 1), "unit": "%"},
            "avg_order_value": {"value": round(random.uniform(80, 200), 2), "change": round(random.uniform(-5, 12), 1), "unit": "元"},
            "sku_count": {"value": random.randint(1200, 2500), "change": round(random.uniform(-2, 8), 1), "unit": "个"},
            "member_ratio": {"value": round(random.uniform(55, 80), 1), "change": round(random.uniform(-2, 6), 1), "unit": "%"},
        }

    # ============================================================
    # 销售趋势
    # ============================================================

    def get_sales_trend(self, store: str = "all", days: int = 30) -> List[Dict]:
        """获取销售趋势数据（按日）"""
        if self._db_available:
            return self._get_trend_from_db(store, days)
        return self._get_trend_mock(store, days)

    def _get_trend_from_db(self, store: str, days: int) -> List[Dict]:
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            store_filter = "" if store == "all" else f"AND store_name = '{store}'"

            sql = f"""
                SELECT 
                    sale_date AS date,
                    COALESCE(SUM(sale_amount), 0) AS sales,
                    COALESCE(COUNT(DISTINCT order_id), 0) AS orders,
                    COALESCE(SUM(sale_qty), 0) AS quantity
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                {store_filter}
                GROUP BY sale_date
                ORDER BY sale_date
            """
            return self.connector.execute_query(sql)
        except Exception as e:
            logger.error(f"趋势查询失败: {e}")
            return self._get_trend_mock(store, days)

    def _get_trend_mock(self, store: str, days: int) -> List[Dict]:
        seed = hash(f"trend_{store}_{days}") % 1000
        random.seed(seed)
        data = []
        base_date = datetime.now() - timedelta(days=days)
        for i in range(days):
            date = base_date + timedelta(days=i)
            # 模拟周末效应
            is_weekend = date.weekday() >= 5
            base = 25000 + random.randint(-5000, 8000)
            if is_weekend:
                base = int(base * random.uniform(1.15, 1.35))
            data.append({
                "date": date.strftime("%Y-%m-%d"),
                "sales": round(base, 2),
                "orders": random.randint(80, 250) + (30 if is_weekend else 0),
                "quantity": random.randint(200, 600) + (100 if is_weekend else 0),
            })
        return data

    # ============================================================
    # 门店对比
    # ============================================================

    def get_store_comparison(self, days: int = 30) -> List[Dict]:
        """获取各门店对比数据"""
        if self._db_available:
            return self._get_store_comp_from_db(days)
        return self._get_store_comp_mock(days)

    def _get_store_comp_from_db(self, days: int) -> List[Dict]:
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            sql = f"""
                SELECT 
                    store_name AS name,
                    COALESCE(SUM(sale_amount), 0) AS sales,
                    COALESCE(COUNT(DISTINCT order_id), 0) AS orders,
                    COALESCE(
                        (SUM(sale_amount) - SUM(cost_amount)) / NULLIF(SUM(sale_amount), 0) * 100,
                        0
                    ) AS profit_rate,
                    COALESCE(SUM(sale_amount) / NULLIF(COUNT(DISTINCT order_id), 0), 0) AS avg_order
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                GROUP BY store_name
                ORDER BY sales DESC
                LIMIT 10
            """
            return self.connector.execute_query(sql)
        except Exception as e:
            logger.error(f"门店对比查询失败: {e}")
            return self._get_store_comp_mock(days)

    def _get_store_comp_mock(self, days: int) -> List[Dict]:
        stores = ["城中店", "城东店", "城南店", "城西店", "城北店",
                   "柳南店", "鱼峰店", "高新店", "万象店", "阳光店"]
        random.seed(hash(f"store_{days}") % 1000)
        return [
            {
                "name": s,
                "sales": round(random.uniform(50000, 250000), 2),
                "orders": random.randint(200, 1200),
                "profit_rate": round(random.uniform(25, 40), 1),
                "avg_order": round(random.uniform(60, 180), 2),
            }
            for s in stores
        ]

    # ============================================================
    # 品类分布
    # ============================================================

    def get_category_distribution(self, store: str = "all", days: int = 30) -> List[Dict]:
        """获取品类销售分布"""
        if self._db_available:
            return self._get_category_from_db(store, days)
        return self._get_category_mock(store, days)

    def _get_category_from_db(self, store: str, days: int) -> List[Dict]:
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            store_filter = "" if store == "all" else f"AND store_name = '{store}'"

            sql = f"""
                SELECT 
                    COALESCE(category_name, '未分类') AS name,
                    COALESCE(SUM(sale_amount), 0) AS sales,
                    COALESCE(SUM(sale_qty), 0) AS quantity,
                    COUNT(DISTINCT product_id) AS sku_count
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                {store_filter}
                GROUP BY category_name
                ORDER BY sales DESC
                LIMIT 12
            """
            return self.connector.execute_query(sql)
        except Exception as e:
            logger.error(f"品类查询失败: {e}")
            return self._get_category_mock(store, days)

    def _get_category_mock(self, store: str, days: int) -> List[Dict]:
        categories = [
            "心脑血管", "糖尿病用药", "呼吸系统", "消化系统",
            "抗生素", "中成药", "保健品", "医疗器械",
            "皮肤用药", "妇科用药", "儿科用药", "其他"
        ]
        random.seed(hash(f"cat_{store}_{days}") % 1000)
        total = 100
        values = [random.randint(5, 25) for _ in categories]
        scale = total / sum(values)
        values = [round(v * scale, 1) for v in values]

        return [
            {"name": c, "sales": round(random.uniform(30000, 180000), 2),
             "quantity": random.randint(100, 2000), "sku_count": random.randint(20, 200)}
            for c in categories
        ]

    # ============================================================
    # 商品排行
    # ============================================================

    def get_top_products(self, store: str = "all", days: int = 30,
                         top_n: int = 10, sort_by: str = "sales") -> List[Dict]:
        """获取商品销售排行"""
        if self._db_available:
            return self._get_top_products_from_db(store, days, top_n, sort_by)
        return self._get_top_products_mock(store, days, top_n)

    def _get_top_products_from_db(self, store: str, days: int,
                                  top_n: int, sort_by: str) -> List[Dict]:
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            store_filter = "" if store == "all" else f"AND store_name = '{store}'"
            sort_field = "sales" if sort_by == "sales" else "qty"

            sql = f"""
                SELECT 
                    product_name AS name,
                    COALESCE(category_name, '未分类') AS category,
                    COALESCE(SUM(sale_amount), 0) AS sales,
                    COALESCE(SUM(sale_qty), 0) AS quantity,
                    COALESCE(
                        (SUM(sale_amount) - SUM(cost_amount)) / NULLIF(SUM(sale_amount), 0) * 100,
                        0
                    ) AS profit_rate
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                {store_filter}
                GROUP BY product_name, category_name
                ORDER BY {sort_field} DESC
                LIMIT {top_n}
            """
            return self.connector.execute_query(sql)
        except Exception as e:
            logger.error(f"商品排行查询失败: {e}")
            return self._get_top_products_mock(store, days, top_n)

    def _get_top_products_mock(self, store: str, days: int,
                               top_n: int) -> List[Dict]:
        products = [
            ("阿托伐他汀钙片", "心脑血管"), ("二甲双胍缓释片", "糖尿病用药"),
            ("氨氯地平片", "心脑血管"), ("阿莫西林胶囊", "抗生素"),
            ("布洛芬缓释胶囊", "解热镇痛"), ("连花清瘟胶囊", "中成药"),
            ("维生素D滴剂", "保健品"), ("氯雷他定片", "呼吸系统"),
            ("奥美拉唑肠溶片", "消化系统"), ("复方丹参滴丸", "中成药"),
            ("硝苯地平控释片", "心脑血管"), ("头孢克肟胶囊", "抗生素"),
            ("蒙脱石散", "消化系统"), ("云南白药气雾剂", "中成药"),
            ("健胃消食片", "消化系统"),
        ]
        random.seed(hash(f"product_{store}_{days}") % 1000)
        return [
            {
                "name": p[0], "category": p[1],
                "sales": round(random.uniform(5000, 80000), 2),
                "quantity": random.randint(50, 800),
                "profit_rate": round(random.uniform(15, 55), 1),
            }
            for p in products[:top_n]
        ]

    # ============================================================
    # 时段分析（按小时）
    # ============================================================

    def get_hourly_pattern(self, store: str = "all", days: int = 30) -> List[Dict]:
        """获取24小时销售分布"""
        if self._db_available:
            return self._get_hourly_from_db(store, days)
        return self._get_hourly_mock(store, days)

    def _get_hourly_from_db(self, store: str, days: int) -> List[Dict]:
        try:
            sales_table = self._table_mapping.get("sales", "sales_order")
            store_filter = "" if store == "all" else f"AND store_name = '{store}'"

            sql = f"""
                SELECT 
                    HOUR(created_at) AS hour,
                    COALESCE(SUM(sale_amount), 0) AS sales,
                    COALESCE(COUNT(DISTINCT order_id), 0) AS orders
                FROM {sales_table}
                WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                {store_filter}
                GROUP BY HOUR(created_at)
                ORDER BY hour
            """
            return self.connector.execute_query(sql)
        except Exception as e:
            logger.error(f"时段查询失败: {e}")
            return self._get_hourly_mock(store, days)

    def _get_hourly_mock(self, store: str, days: int) -> List[Dict]:
        random.seed(hash(f"hourly_{store}_{days}") % 1000)
        data = []
        # 模拟药店时段特征：早晚高峰
        for hour in range(8, 22):
            if 9 <= hour <= 11:
                base = random.uniform(5000, 12000)  # 上午高峰
            elif 16 <= hour <= 19:
                base = random.uniform(7000, 15000)  # 下午高峰
            elif hour == 8 or hour == 21:
                base = random.uniform(1000, 3000)   # 早晚低峰
            else:
                base = random.uniform(2000, 6000)   # 平峰
            data.append({
                "hour": hour,
                "sales": round(base, 2),
                "orders": random.randint(10, 80),
            })
        return data

    # ============================================================
    # 概览摘要
    # ============================================================

    def get_summary(self, store: str = "all", days: int = 30) -> Dict[str, Any]:
        """获取看板概览摘要"""
        kpi = self.get_kpi_cards(store, days)
        top_stores = self.get_store_comparison(days)[:5]
        top_products = self.get_top_products(store, days, 5)

        return {
            "kpi": kpi,
            "top_stores": [s["name"] for s in top_stores],
            "top_products": [p["name"] for p in top_products],
            "best_store": top_stores[0]["name"] if top_stores else "N/A",
            "best_category": "心脑血管" if not self._db_available else "N/A",
        }

    def get_available_stores(self) -> List[str]:
        """获取可用门店列表"""
        if self._db_available:
            try:
                sales_table = self._table_mapping.get("sales", "sales_order")
                sql = f"SELECT DISTINCT store_name FROM {sales_table} ORDER BY store_name"
                rows = self.connector.execute_query(sql)
                return ["all"] + [r["store_name"] for r in rows]
            except Exception:
                pass
        return ["all", "城中店", "城东店", "城南店", "城西店", "城北店",
                "柳南店", "鱼峰店", "高新店", "万象店", "阳光店"]

    def clear_cache(self):
        """清除看板缓存"""
        self.cache.clear_expired(ttl=0)
