"""砼浇筑记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

除通用状态流转外，这里支持「登记补正」带参动作：砼浇筑凭工序验收的分区交接凭据
接收被撤回（退回）的浇筑条目，登记替代记录（如 C17 撤回后另开 C20），
并把替代编号同步到工序验收的楼层交接视图。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ConcreteService(BaseModuleService):
    MODULE = "concrete"
    ENTITY = "砼浇筑"
    OPERATION_TERM = "确认浇筑"
    # 楼层/分区/区段用于楼层交接视图的按分区归集；替代编号记录补正链路。
    LIST_FIELDS = [
        "浇筑部位", "浇筑方量", "配合比编号",
        "楼层", "分区", "区段", "替代编号",
        "养护方式", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["浇筑部位", "浇筑方量", "配合比编号"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认浇筑": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    # 需要业务参数、不能走通用状态流转的动作。
    PARAM_ACTIONS = {"登记补正"}

    def run_action(
        self,
        entry_id: int,
        action: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action in self.PARAM_ACTIONS:
            return self.register_correction(entry_id, params or {})
        return super().run_action(entry_id, action, params)

    def register_correction(
        self, entry_id: int, params: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """凭分区交接凭据把被退回（已撤回）的浇筑条目登记为补正记录。

        编排顺序：校验原条目与凭据 → 创建替代浇筑记录（独立事务）→
        回写砼侧补正链接 → 同步交接凭据清单（独立事务）。
        各步使用顺序事务，避免跨模块嵌套写锁。
        """
        # 延迟导入：handover 服务会用到 ConcreteService，避免包初始化循环。
        from app.services.handover import handover_service

        old_entry = store.find(self.MODULE, entry_id)
        if old_entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        credential_no = str(params.get("credential_no") or params.get("凭据编号") or "").strip()
        if not credential_no:
            return None, "登记补正必须提供分区交接凭据编号（credential_no）"
        replaces_code = str(
            params.get("replaces_code")
            or params.get("replaces")
            or old_entry.get("登记编号")
            or ""
        ).strip()

        ok, message, payload = handover_service.register_correction(
            credential_no=credential_no,
            replaces_code=replaces_code or str(old_entry.get("登记编号") or ""),
            code=str(params.get("code") or params.get("新编号") or "").strip() or None,
            values=params.get("values") if isinstance(params.get("values"), dict) else params,
            submit=bool(params.get("submit", False)),
        )
        if not ok:
            return None, message
        replacement = (payload or {}).get("replacement")
        return replacement or old_entry, message
