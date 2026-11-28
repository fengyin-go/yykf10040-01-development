"""现场影像领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PhotoLogService(BaseModuleService):
    MODULE = "photo_log"
    ENTITY = "现场影像"
    OPERATION_TERM = "确认影像"
    ACTION_HOLD = None
    LIST_FIELDS = ["拍摄日期", "拍摄部位", "影像描述", "存储位置", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["拍摄日期", "拍摄部位", "影像描述"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认影像": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
