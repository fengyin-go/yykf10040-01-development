"""业务路由汇总：楼层交接专用路由在前，统一资源路由在后按模块 key 分派。"""
from __future__ import annotations

from app.routers import handover, resource

# handover 的固定两级路径（如 /api/handover/credentials）必须先于
# resource 的 /api/{module}/{entry_id} 模式注册，否则会被动态路径吞掉。
ROUTERS = [handover, resource]
