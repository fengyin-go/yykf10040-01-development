"""材料进场领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MaterialInService(BaseModuleService):
    MODULE = "material_in"
    ENTITY = "材料进场"
    OPERATION_TERM = "确认进场"
    ACTION_HOLD = None
    LIST_FIELDS = ["材料名称", "规格型号", "进场数量", "供应商", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["材料名称", "规格型号", "进场数量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认进场": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
