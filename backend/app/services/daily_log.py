"""作业日志领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DailyLogService(BaseModuleService):
    MODULE = "daily_log"
    ENTITY = "日志"
    OPERATION_TERM = "提交日志"
    ACTION_HOLD = None
    LIST_FIELDS = ["施工日期", "施工部位", "作业内容", "施工条件", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["施工日期", "施工部位", "作业内容"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交日志": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
