"""砼浇筑记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ConcreteService(BaseModuleService):
    MODULE = "concrete"
    ENTITY = "砼浇筑"
    OPERATION_TERM = "确认浇筑"
    ACTION_HOLD = None
    LIST_FIELDS = ["浇筑部位", "浇筑方量", "配合比编号", "养护方式", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["浇筑部位", "浇筑方量", "配合比编号"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认浇筑": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
