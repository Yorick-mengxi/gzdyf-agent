"""
技能注册中心 - 管理所有技能的生命周期
"""
import os
import importlib
import inspect
from typing import Dict, List, Type, Optional
from skills.base import BaseSkill, AnalysisResult


class SkillRegistry:
    """技能注册中心 - 单例模式"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._skills: Dict[str, BaseSkill] = {}
            cls._instance._initialized = False
        return cls._instance

    def register(self, skill: BaseSkill):
        """注册一个技能"""
        self._skills[skill.name] = skill

    def unregister(self, skill_name: str):
        """注销技能"""
        self._skills.pop(skill_name, None)

    def get(self, skill_name: str) -> Optional[BaseSkill]:
        """获取指定技能"""
        return self._skills.get(skill_name)

    def list_all(self) -> List[Dict]:
        """列出所有已注册技能"""
        return [skill.get_info() for skill in self._skills.values()]

    def find_handler(self, query: str) -> Optional[BaseSkill]:
        """查找能处理该查询的技能"""
        for skill in self._skills.values():
            if skill.can_handle(query):
                return skill
        return None

    def discover(self, skills_dir: str = None):
        """自动发现并加载技能目录下的所有技能"""
        if skills_dir is None:
            skills_dir = os.path.dirname(__file__)

        for filename in os.listdir(skills_dir):
            if filename.endswith('.py') and not filename.startswith('_'):
                module_name = filename[:-3]
                try:
                    module = importlib.import_module(f"skills.{module_name}")
                    for name, obj in inspect.getmembers(module):
                        if (inspect.isclass(obj) and
                            issubclass(obj, BaseSkill) and
                            obj is not BaseSkill):
                            self.register(obj())
                except Exception as e:
                    print(f"加载技能 {module_name} 失败: {e}")

        self._initialized = True

    @property
    def skill_count(self) -> int:
        return len(self._skills)
