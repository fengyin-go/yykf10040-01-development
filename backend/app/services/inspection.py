"""工序验收领域服务：验收确认前检查前置工序（材料/砼/钢筋），整改联动回写。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class InspectionService(BaseModuleService):
    MODULE = "inspection"
    ENTITY = "工序验收"
    OPERATION_TERM = "确认验收"
    LIST_FIELDS = ["工序名称", "验收日期", "验收结果", "验收人员", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["工序名称", "验收日期", "验收结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认验收": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    # 楼层交接视图的带参动作也允许走统一动作通道（/api/inspection/{id}/actions），
    # 与 /api/handover/* 专用路由分派到同一个 HandoverService 领域规则。
    HANDOVER_ACTIONS = {
        "领取交接凭据": "claim",
        "领取待验工序": "claim",
        "按分区领取": "claim",
        "登记核验": "verify",
        "登记出场核验": "verify",
        "补核替代记录": "verify",
        "签认交接凭据": "sign",
        "整道工序签认": "sign",
        "区段开工核查": "eligibility",
        "提交区段开工": "start",
    }

    def run_action(
        self,
        entry_id: int,
        action: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action in self.HANDOVER_ACTIONS:
            return self._run_handover_action(self.HANDOVER_ACTIONS[action], params or {})
        return super().run_action(entry_id, action, params)

    def _run_handover_action(
        self, kind: str, p: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        # 延迟导入避免服务包初始化期的循环依赖。
        from app.services.handover import handover_service as handover

        zone_kwargs = {
            "floor": p.get("floor") or p.get("楼层"),
            "zone": p.get("zone") or p.get("分区"),
            "zone_key": p.get("zone_key") or p.get("分区编号"),
        }
        credential_no = p.get("credential_no") or p.get("凭据编号") or p.get("no")

        if kind == "claim":
            ok, message, payload = handover.claim(
                floor=zone_kwargs["floor"],
                zone=zone_kwargs["zone"],
                zone_key=zone_kwargs["zone_key"],
                claimant=p.get("claimant") or p.get("监理") or "监理工程师",
                process_name=p.get("process_name"),
            )
            return ((payload or {}).get("credential") if ok else None), message

        if kind == "verify":
            ok, message, payload = handover.register_verification(
                str(credential_no or ""),
                code=p.get("code") or p.get("浇筑编号"),
                result=p.get("result") or p.get("核验结果"),
                detail=str(p.get("detail") or p.get("说明") or ""),
                verifier=p.get("verifier") or p.get("核验人"),
                items=p.get("items") if isinstance(p.get("items"), list) else None,
            )
            return ((payload or {}).get("credential") if ok else None), message

        if kind == "sign":
            ok, message, payload = handover.sign(
                str(credential_no or ""),
                signer=p.get("signer") or p.get("签认人"),
                result=p.get("result") or "同意签认整道工序",
            )
            if not ok:
                return None, message
            return (payload or {}).get("receipt") or (payload or {}).get("credential"), message

        if kind == "eligibility":
            evaluation = handover.evaluate_start(
                **zone_kwargs, segment=p.get("segment") or p.get("区段") or ""
            )
            message = (
                f"{evaluation.get('segment')} 可开工，依据 {'、'.join(evaluation.get('basis_codes', []))}"
                if evaluation.get("can_start")
                else "暂不能开工：" + "；".join(evaluation.get("blockers", []))
            )
            return evaluation, message

        if kind == "start":
            ok, message, payload = handover.create_start_request(
                floor=zone_kwargs["floor"],
                zone=zone_kwargs["zone"],
                zone_key=zone_kwargs["zone_key"],
                segment=p.get("segment") or p.get("区段") or "",
                process_name=p.get("process_name"),
                applicant=p.get("applicant"),
                decision=p.get("decision"),
                note=p.get("note"),
            )
            return ((payload or {}).get("request") if ok else None), message

        return None, f"不支持的交接动作类型：{kind}"

    def _check_preconditions(self, entry: dict[str, Any]) -> tuple[bool, str]:
        """确认验收前检查：该施工部位的材料是否已进场确认、砼浇筑是否完成。"""
        site = entry.get("施工部位") or entry.get("验收部位") or entry.get("工序名称", "")
        issues = []
        # 材料进场检查
        in_rows = store.rows("material_in")
        if not any(
            r.get("status") == "已确认"
            for r in in_rows
        ):
            issues.append("暂无已确认进场材料")
        # 砼浇筑检查
        concrete_rows = store.rows("concrete")
        concrete_done = any(
            r.get("status") == "已确认" and site in str(r.get("浇筑部位", ""))
            for r in concrete_rows
        )
        if not concrete_done:
            issues.append("该部位砼浇筑未确认")
        # 钢筋验收检查
        rebar_rows = store.rows("rebar")
        rebar_done = any(
            r.get("status") == "已确认"
            for r in rebar_rows
        )
        if issues:
            return False, "；".join(issues)
        return True, "前置检查通过"

    def _run_action(
        self,
        entry_id: int,
        action: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if target == "已确认":
            ok, msg = self._check_preconditions(entry)
            if not ok:
                return None, f"前置条件不满足：{msg}"
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
