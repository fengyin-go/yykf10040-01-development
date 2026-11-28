"""节点计划领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MilestoneService(BaseModuleService):
    MODULE = "milestone"
    ENTITY = "节点计划"
    OPERATION_TERM = "确认节点"
    ACTION_HOLD = None
    LIST_FIELDS = ["节点名称", "计划日期", "实际日期", "偏差天数", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["节点名称", "计划日期", "实际日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认节点": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
