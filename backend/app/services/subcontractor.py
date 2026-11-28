"""分包管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SubcontractorService(BaseModuleService):
    MODULE = "subcontractor"
    ENTITY = "分包管理"
    OPERATION_TERM = "确认分包"
    ACTION_HOLD = None
    LIST_FIELDS = ["分包单位", "承包范围", "进场日期", "合同编号", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["分包单位", "承包范围", "进场日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认分包": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
