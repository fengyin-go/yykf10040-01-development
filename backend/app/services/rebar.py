"""钢筋验收领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RebarService(BaseModuleService):
    MODULE = "rebar"
    ENTITY = "钢筋验收"
    OPERATION_TERM = "确认钢筋"
    ACTION_HOLD = None
    LIST_FIELDS = ["验收部位", "规格等级", "绑扎间距", "保护层厚", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["验收部位", "规格等级", "绑扎间距"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认钢筋": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
