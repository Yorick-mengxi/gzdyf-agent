"""
桂中大药房数据分析 Agent - 全局配置
"""
from dataclasses import dataclass, field
from typing import Optional, List, Dict
import os
import json


@dataclass
class DatabaseConfig:
    """MySQL 数据库连接配置"""
    host: str = "localhost"
    port: int = 3306
    user: str = "root"
    password: str = ""
    database: str = "guizhong_pharmacy"
    charset: str = "utf8mb4"
    pool_size: int = 5
    pool_recycle: int = 3600
    connect_timeout: int = 10

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        return cls(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "guizhong_pharmacy"),
            charset=os.getenv("DB_CHARSET", "utf8mb4"),
        )

    @classmethod
    def from_json(cls, path: str) -> "DatabaseConfig":
        with open(path, "r") as f:
            data = json.load(f)
        return cls(**data)


@dataclass
class HarnessConfig:
    """Harness 边界管理配置"""
    # SQL 安全
    forbidden_keywords: List[str] = field(default_factory=lambda: [
        "DROP", "ALTER", "TRUNCATE", "DELETE", "UPDATE",
        "INSERT", "CREATE", "GRANT", "REVOKE", "EXEC",
        "EXECUTE", "INTO OUTFILE", "INTO DUMPFILE", "LOAD_FILE"
    ])
    allowed_tables: List[str] = field(default_factory=list)  # 空列表表示允许所有
    forbidden_tables: List[str] = field(default_factory=lambda: [
        "users", "user_credentials", "admin_users", "sys_config"
    ])
    # 查询限制
    max_rows: int = 1000
    query_timeout: int = 30  # 秒
    max_query_length: int = 5000  # 字符
    # 数据脱敏
    sensitive_fields: Dict[str, str] = field(default_factory=lambda: {
        "phone": "phone",
        "mobile": "mobile",
        "id_card": "id_card",
        "address": "address",
        "email": "email",
        "bank_account": "bank_account",
    })


@dataclass
class OptimizerConfig:
    """Loop 优化器配置"""
    max_retries: int = 3  # 最大重试次数
    similarity_threshold: float = 0.7  # 模糊匹配阈值
    cache_ttl: int = 300  # 缓存过期时间(秒)
    enable_auto_correct: bool = True  # 启用自动纠错
    enable_feedback_learning: bool = True  # 启用反馈学习


@dataclass
class SkillConfig:
    """Skill 空间配置"""
    skills_dir: str = "skills"
    custom_skills_dir: str = "skills/custom"
    auto_discover: bool = True  # 自动发现新技能


@dataclass
class SemanticConfig:
    """语义层配置"""
    # 腾讯文档 Smartsheet 配置
    smartsheet_space_name: str = "桂中大药房-语义层配置"
    smartsheet_entry_name: str = "语义层智能表格"
    sync_enabled: bool = False  # 是否启用智能表格同步
    sync_interval: int = 300  # 同步间隔(秒)
    # 本地缓存
    local_cache_path: str = ".semantic_cache.json"


@dataclass
class AppConfig:
    """应用总配置"""
    db: DatabaseConfig = field(default_factory=DatabaseConfig)
    harness: HarnessConfig = field(default_factory=HarnessConfig)
    optimizer: OptimizerConfig = field(default_factory=OptimizerConfig)
    skill: SkillConfig = field(default_factory=SkillConfig)
    semantic: SemanticConfig = field(default_factory=SemanticConfig)
    # 应用设置
    app_title: str = "桂中大药房数据分析 Agent"
    app_port: int = 7860
    debug: bool = False
    log_level: str = "INFO"


# 全局配置实例
config = AppConfig()
