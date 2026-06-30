"""
访问控制 - 表级和字段级权限管理
"""
from typing import List, Dict, Set, Optional
from config.settings import HarnessConfig


class AccessControl:
    """访问控制器"""

    def __init__(self, config: HarnessConfig = None):
        self.config = config or HarnessConfig()
        self._role_permissions: Dict[str, Dict] = {
            "analyst": {
                "allowed_tables": ["*"],  # * 表示所有
                "forbidden_tables": ["sys_config", "user_credentials"],
                "forbidden_fields": ["password", "secret_key", "api_token"],
                "allow_export": True,
                "max_rows": 5000,
            },
            "viewer": {
                "allowed_tables": ["sales_order", "inventory", "product", "store"],
                "forbidden_tables": ["finance_detail", "salary"],
                "forbidden_fields": ["cost_amount", "purchase_price", "supplier_contact"],
                "allow_export": False,
                "max_rows": 500,
            },
            "admin": {
                "allowed_tables": ["*"],
                "forbidden_tables": [],
                "forbidden_fields": [],
                "allow_export": True,
                "max_rows": 50000,
            },
        }
        self._current_role = "analyst"  # 默认角色

    def set_role(self, role: str):
        """设置当前角色"""
        if role not in self._role_permissions:
            raise ValueError(f"未知角色: {role}. 可用角色: {list(self._role_permissions.keys())}")
        self._current_role = role

    def get_permissions(self) -> Dict:
        """获取当前角色权限"""
        return self._role_permissions.get(self._current_role, {})

    def can_access_table(self, table_name: str) -> bool:
        """检查是否可以访问指定表"""
        perms = self.get_permissions()
        allowed = perms.get("allowed_tables", ["*"])
        forbidden = perms.get("forbidden_tables", [])

        if table_name in forbidden:
            return False
        if "*" in allowed:
            return True
        return table_name in allowed

    def can_access_field(self, field_name: str) -> bool:
        """检查是否可以访问指定字段"""
        perms = self.get_permissions()
        forbidden = perms.get("forbidden_fields", [])
        return field_name not in forbidden

    def filter_fields(self, fields: List[str]) -> List[str]:
        """过滤掉禁止访问的字段"""
        perms = self.get_permissions()
        forbidden = set(perms.get("forbidden_fields", []))
        return [f for f in fields if f not in forbidden]

    def get_max_rows(self) -> int:
        """获取当前角色最大查询行数"""
        return self.get_permissions().get("max_rows", 1000)

    def can_export(self) -> bool:
        """检查是否可以导出数据"""
        return self.get_permissions().get("allow_export", False)
