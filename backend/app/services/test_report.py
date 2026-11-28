"""检测报告领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TestReportService(BaseModuleService):
    MODULE = "test_report"
    ENTITY = "检测报告"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告编号", "检测项目", "检测结果", "检测日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["报告编号", "检测项目", "检测结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交报告": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
