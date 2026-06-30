"""
数据库连接配置管理
"""
import json
import os
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).parent.parent / ".db_config.json"


def save_db_config(
    host: str, port: int, user: str, password: str, database: str,
    path: str = None
):
    """保存数据库配置到文件（仅本地存储，不提交到版本控制）"""
    target = path or str(DEFAULT_CONFIG_PATH)
    config_data = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
    }
    with open(target, "w") as f:
        json.dump(config_data, f, indent=2)
    os.chmod(target, 0o600)  # 仅所有者可读写
    return target


def load_db_config(path: str = None) -> dict:
    """加载数据库配置"""
    target = path or str(DEFAULT_CONFIG_PATH)
    if not os.path.exists(target):
        # 尝试从环境变量加载
        return {
            "host": os.getenv("DB_HOST", "localhost"),
            "port": int(os.getenv("DB_PORT", "3306")),
            "user": os.getenv("DB_USER", "root"),
            "password": os.getenv("DB_PASSWORD", ""),
            "database": os.getenv("DB_NAME", "guizhong_pharmacy"),
        }
    with open(target, "r") as f:
        return json.load(f)
