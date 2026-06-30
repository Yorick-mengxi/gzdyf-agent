"""
远程 API 数据库连接器 — 通过 HTTP API 中间层访问 gzdyf
"""
import requests
import json
from typing import Dict, List, Any, Optional
from urllib.parse import quote


class RemoteDBConnector:
    """通过远程 API 访问数据库"""

    def __init__(self, base_url: str = "http://122.152.220.186:8000"):
        self.base_url = base_url.rstrip("/")
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})

    def test_connection(self) -> Dict[str, Any]:
        try:
            resp = self._session.get(f"{self.base_url}/health", timeout=10)
            if resp.status_code == 200:
                return {"connected": True, "message": "远程API连接成功"}
            return {"connected": False, "message": f"HTTP {resp.status_code}"}
        except Exception as e:
            return {"connected": False, "message": str(e)}

    def execute_query(self, sql: str, params: dict = None) -> List[Dict]:
        url = f"{self.base_url}/query?sql={quote(sql)}"
        resp = self._session.get(url, timeout=30)
        data = resp.json()
        if data.get("success"):
            return data["data"]
        raise Exception(data.get("error", "查询失败"))

    def get_tables(self) -> List[str]:
        resp = self._session.get(f"{self.base_url}/db/tables", timeout=10)
        return resp.json()["tables"]

    def get_table_schema(self, table_name: str) -> List[Dict]:
        resp = self._session.get(f"{self.base_url}/db/schema/{table_name}", timeout=10)
        return resp.json()["columns"]

    def get_all_schemas(self) -> Dict[str, List[Dict]]:
        tables = self.get_tables()
        return {t: self.get_table_schema(t) for t in tables}
