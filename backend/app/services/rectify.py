"""整改记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RectifyService(BaseModuleService):
    MODULE = "rectify"
    ENTITY = "整改记录"
    OPERATION_TERM = "确认整改"
    ACTION_HOLD = None
    LIST_FIELDS = ["整改事项", "责任班组", "整改期限", "复核结果", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["整改事项", "责任班组", "整改期限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认整改": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
