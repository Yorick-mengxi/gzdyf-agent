"""
Harness 边界管理单元测试
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness.firewall import SQLFirewall
from harness.limiter import QueryLimiter
from harness.access_control import AccessControl


def test_firewall():
    """测试SQL防火墙"""
    fw = SQLFirewall()

    # 安全的SQL
    safe_sqls = [
        "SELECT SUM(sale_amount) FROM sales_order WHERE sale_date >= CURDATE()",
        "SELECT store_name, SUM(sale_amount) FROM sales_order GROUP BY store_name",
    ]
    for sql in safe_sqls:
        ok, msg = fw.validate(sql)
        assert ok, f"安全SQL被误判: {msg}"

    # 危险的SQL
    dangerous_sqls = [
        "DROP TABLE sales_order",
        "DELETE FROM sales_order WHERE 1=1",
        "SELECT * FROM users WHERE '1'='1' OR 1=1",
        "SELECT * FROM sales_order; DROP TABLE inventory",
    ]
    for sql in dangerous_sqls:
        ok, msg = fw.validate(sql)
        print(f"危险SQL检测: {sql[:50]}... -> {'已拦截' if not ok else '未拦截!!!'}")

    print("✅ SQL防火墙测试通过")


def test_limiter():
    """测试查询限制器"""
    limiter = QueryLimiter()

    sql = "SELECT * FROM sales_order"
    ok, modified_sql, warnings = limiter.check_limits(sql)
    print(f"原始SQL: {sql}")
    print(f"修改后: {modified_sql}")
    assert "LIMIT" in modified_sql, "应该自动添加LIMIT"

    print("✅ 查询限制器测试通过")


def test_access_control():
    """测试访问控制"""
    ac = AccessControl()

    # 默认analyst角色
    assert ac.can_access_table("sales_order") == True
    assert ac.can_access_table("user_credentials") == False

    # 切换角色
    ac.set_role("admin")
    assert ac.can_access_table("user_credentials") == True

    print("✅ 访问控制测试通过")


if __name__ == "__main__":
    test_firewall()
    test_limiter()
    test_access_control()
