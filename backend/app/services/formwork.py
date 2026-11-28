"""模板拆除领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FormworkService(BaseModuleService):
    MODULE = "formwork"
    ENTITY = "模板拆除"
    OPERATION_TERM = "确认拆除"
    ACTION_HOLD = None
    LIST_FIELDS = ["拆除部位", "浇筑日期", "养护天数", "拆除结果", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["拆除部位", "浇筑日期", "养护天数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认拆除": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
