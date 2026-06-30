"""
审计日志 - 记录所有查询操作
"""
import time
import json
import os
from typing import Dict, Any, List, Optional
from datetime import datetime


class Auditor:
    """查询审计日志"""

    def __init__(self, log_file: str = ".audit_log.jsonl"):
        self.log_file = log_file
        self._session_id = datetime.now().strftime("%Y%m%d%H%M%S")

    def log(self, event_type: str, details: Dict[str, Any],
            user: str = "agent", result: str = "success"):
        """记录一条审计日志"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "session_id": self._session_id,
            "event_type": event_type,
            "user": user,
            "result": result,
            "details": details,
        }
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def log_query(self, natural_query: str, sql: str, row_count: int,
                  exec_time_ms: float, success: bool, error: str = None):
        """记录查询操作"""
        self.log(
            event_type="query",
            details={
                "natural_query": natural_query[:200],
                "sql": sql[:500],
                "row_count": row_count,
                "exec_time_ms": exec_time_ms,
                "error": error,
            },
            result="success" if success else "error",
        )

    def log_security_event(self, event: str, sql: str, reason: str):
        """记录安全事件"""
        self.log(
            event_type="security",
            details={
                "event": event,
                "sql": sql[:200],
                "reason": reason,
            },
            result="blocked",
        )

    def log_optimization(self, original: str, optimized: str, improvement: str):
        """记录优化操作"""
        self.log(
            event_type="optimization",
            details={
                "original_sql": original[:200],
                "optimized_sql": optimized[:200],
                "improvement": improvement,
            },
            result="success",
        )

    def get_recent_logs(self, limit: int = 50) -> List[Dict]:
        """获取最近的审计日志"""
        if not os.path.exists(self.log_file):
            return []

        logs = []
        with open(self.log_file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    logs.append(json.loads(line.strip()))
                except json.JSONDecodeError:
                    continue

        return logs[-limit:]

    def get_stats(self) -> Dict[str, Any]:
        """获取审计统计"""
        logs = self.get_recent_logs(1000)
        total = len(logs)
        if total == 0:
            return {"total_queries": 0}

        success = sum(1 for l in logs if l["result"] == "success")
        errors = sum(1 for l in logs if l["result"] == "error")
        blocked = sum(1 for l in logs if l["result"] == "blocked")
        queries = [l for l in logs if l["event_type"] == "query"]

        avg_time = 0
        if queries:
            times = [q["details"].get("exec_time_ms", 0) for q in queries]
            avg_time = sum(times) / len(times)

        return {
            "total_queries": total,
            "success_rate": f"{success/total*100:.1f}%" if total > 0 else "N/A",
            "errors": errors,
            "blocked": blocked,
            "avg_exec_time_ms": round(avg_time, 2),
        }
