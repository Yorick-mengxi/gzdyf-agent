#!/bin/bash
# 桂中大药房 API 中间层 - 一键部署脚本
# 在腾讯云轻量服务器上执行

set -e

echo "========================================"
echo "  桂中大药房 API 中间层 部署脚本"
echo "========================================"

# 1. 检查 Python
echo "[1/5] 检查环境..."
python3 --version || { echo "需要 Python3.8+"; exit 1; }

# 2. 安装依赖
echo "[2/5] 安装依赖..."
pip3 install fastapi uvicorn pymysql -q

# 3. 创建 API 服务
echo "[3/5] 创建 API 服务..."
mkdir -p /opt/gzdyf-api

cat > /opt/gzdyf-api/server.py << 'PYEOF'
"""
桂中大药房 API 中间层
提供数据库查询接口，供 Agent 远程调用
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import pymysql
import os
import time
from typing import Optional
from pydantic import BaseModel

app = FastAPI(title="桂中大药房 API", version="1.0")

# CORS
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# 数据库配置
DB_CONFIG = {
    "host": "gz-cdb-eguvj0f9.sql.tencentcdb.com",
    "port": 26565,
    "user": "root",
    "password": "GzReacera@79",
    "database": "gzdyf",
    "charset": "utf8mb4",
    "connect_timeout": 10,
}

def get_conn():
    return pymysql.connect(**DB_CONFIG)


class SQLRequest(BaseModel):
    sql: str


# ===== 健康检查 =====
@app.get("/health")
def health():
    try:
        conn = get_conn()
        conn.ping()
        conn.close()
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ===== 数据库概览 =====
@app.get("/db/tables")
def list_tables():
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [row[0] for row in cursor.fetchall()]
    conn.close()
    return {"tables": tables}


@app.get("/db/schema/{table}")
def table_schema(table: str):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute(f"SHOW FULL COLUMNS FROM `{table}`")
    cols = [{"name": r[0], "type": r[1], "comment": r[8] or ""} for r in cursor.fetchall()]
    conn.close()
    return {"table": table, "columns": cols}


# ===== 数据查询 =====
@app.post("/query")
def execute_query(req: SQLRequest):
    """执行只读 SQL 查询（自动限制行数）"""
    sql_upper = req.sql.strip().upper()
    
    # 安全检查：只允许 SELECT
    if not sql_upper.startswith("SELECT"):
        raise HTTPException(403, "仅允许 SELECT 查询")
    
    # 禁止危险操作
    dangerous = ["DROP", "ALTER", "TRUNCATE", "DELETE", "UPDATE", "INSERT",
                 "CREATE", "GRANT", "REVOKE", "INTO OUTFILE", "INTO DUMPFILE"]
    for kw in dangerous:
        if kw in sql_upper:
            raise HTTPException(403, f"禁止操作: {kw}")
    
    # 自动加 LIMIT
    if "LIMIT" not in sql_upper:
        req.sql = req.sql.rstrip(";") + " LIMIT 1000"
    
    start = time.time()
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute(req.sql)
        columns = [d[0] for d in cursor.description] if cursor.description else []
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        elapsed = round((time.time() - start) * 1000, 2)
        conn.close()
        return {
            "success": True,
            "columns": columns,
            "data": rows,
            "row_count": len(rows),
            "exec_time_ms": elapsed,
        }
    except Exception as e:
        conn.close()
        return {"success": False, "error": str(e)}


@app.get("/query")
def execute_get_query(sql: str = Query(..., description="SQL语句")):
    """GET 方式执行只读查询"""
    return execute_query(SQLRequest(sql=sql))


# ===== 预定义快捷查询 =====
@app.get("/kpi/cost/{year}/{month}")
def cost_summary(year: int, month: int):
    """某月费用汇总"""
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) AS stores,
               ROUND(SUM(total_fee),0) AS total_fee,
               ROUND(SUM(labor),0) AS labor,
               ROUND(SUM(rent),0) AS rent,
               ROUND(SUM(o2o_fee),0) AS o2o_fee
        FROM t_cost WHERE year=%s AND month=%s
    """, (year, month))
    row = cursor.fetchone()
    conn.close()
    return {"year": year, "month": month, "stores": row[0], "total_fee": float(row[1]),
            "labor": float(row[2]), "rent": float(row[3]), "o2o_fee": float(row[4])}


@app.get("/kpi/inventory")
def inventory_summary():
    """最新库存汇总"""
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(DISTINCT busno) AS stores,
               COUNT(DISTINCT warecode) AS sku_count,
               ROUND(SUM(qty),0) AS total_qty
        FROM t_store_d WHERE DATE(updateTime) = CURDATE()
    """)
    row = cursor.fetchone()
    conn.close()
    return {"stores": row[0], "sku_count": row[1], "total_qty": float(row[2])}


@app.get("/kpi/inventory/trend")
def inventory_trend(days: int = 7):
    """库存趋势"""
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT snapshot_date, COUNT(*) AS stores,
               ROUND(SUM(total_qty),0) AS total_qty,
               ROUND(SUM(zero_qty_count),0) AS zero_qty
        FROM t_store_daily_summary
        WHERE snapshot_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY snapshot_date ORDER BY snapshot_date
    """, (days,))
    rows = [{"date": str(r[0]), "stores": r[1], "total_qty": float(r[2]), "zero_qty": int(r[3])}
            for r in cursor.fetchall()]
    conn.close()
    return {"days": days, "data": rows}


# ===== 启动 =====
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    print(f"\n  桂中大药房 API 启动: http://0.0.0.0:{port}")
    print(f"  文档: http://0.0.0.0:{port}/docs\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
PYEOF

echo "   ✅ API 服务文件已创建"

# 4. 创建 systemd 服务
echo "[4/5] 创建 systemd 服务..."
cat > /etc/systemd/system/gzdyf-api.service << EOF
[Unit]
Description=桂中大药房 API 中间层
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/gzdyf-api
ExecStart=/usr/bin/python3 /opt/gzdyf-api/server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable gzdyf-api
systemctl start gzdyf-api

# 5. 验证
echo "[5/5] 验证服务..."
sleep 2
curl -s http://localhost:8000/health

echo ""
echo "========================================"
echo "  ✅ 部署完成!"
echo "  API 地址: http://$(curl -s ifconfig.me):8000"
echo "  文档地址: http://$(curl -s ifconfig.me):8000/docs"
echo "========================================"
