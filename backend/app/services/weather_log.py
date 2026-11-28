"""气象观测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WeatherLogService(BaseModuleService):
    MODULE = "weather_log"
    ENTITY = "气象观测"
    OPERATION_TERM = "记录气象"
    ACTION_HOLD = None
    LIST_FIELDS = ["观测时间", "温度读数", "风速等级", "降水量", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["观测时间", "温度读数", "风速等级"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录气象": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
