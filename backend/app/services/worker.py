"""班组登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WorkerService(BaseModuleService):
    MODULE = "worker"
    ENTITY = "班组"
    OPERATION_TERM = "确认班组"
    ACTION_HOLD = None
    LIST_FIELDS = ["班组名称", "值班日期", "出勤人数", "工作内容", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["班组名称", "值班日期", "出勤人数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认班组": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
