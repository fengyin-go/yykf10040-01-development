"""变更签证领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ChangeOrderService(BaseModuleService):
    MODULE = "change_order"
    ENTITY = "变更签证"
    OPERATION_TERM = "确认变更"
    ACTION_HOLD = None
    LIST_FIELDS = ["变更内容", "变更原因", "工程量增减", "审批状态", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["变更内容", "变更原因", "工程量增减"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认变更": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
