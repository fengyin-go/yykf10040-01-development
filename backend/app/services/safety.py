"""安全检查领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SafetyService(BaseModuleService):
    MODULE = "safety"
    ENTITY = "安全检查"
    OPERATION_TERM = "确认检查"
    ACTION_HOLD = None
    LIST_FIELDS = ["检查日期", "检查部位", "隐患描述", "整改期限", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["检查日期", "检查部位", "隐患描述"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认检查": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
