"""楼层交接路由：按楼层/分区领取凭据、登记核验、补正同步、签认回执、区段开工。

注意：本路由必须在通用资源路由 resource 之前注册——/api/handover/... 的
两级路径会被 resource 的 /api/{module}/{entry_id} 模式抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.services.handover import handover_service

router = APIRouter(prefix="/api/handover", tags=["楼层交接"])


class ClaimBody(BaseModel):
    floor: str | None = None
    zone: str | None = None
    zone_key: str | None = None
    claimant: str | None = "监理工程师"
    process_name: str | None = None
    remark: str | None = None


class VerifyBody(BaseModel):
    code: str | None = None
    result: str | None = None
    detail: str | None = ""
    verifier: str | None = None
    items: list[dict[str, Any]] | None = None


class SignBody(BaseModel):
    signer: str | None = None
    result: str = "同意签认整道工序"


class CorrectionBody(BaseModel):
    credential_no: str
    replaces_code: str
    code: str | None = None
    values: dict[str, Any] = Field(default_factory=dict)
    submit: bool = False


class StartBody(BaseModel):
    zone_key: str | None = None
    floor: str | None = None
    zone: str | None = None
    segment: str
    process_name: str | None = None
    applicant: str | None = None
    decision: str | None = None
    note: str | None = None


class DecideBody(BaseModel):
    decision: str
    note: str | None = None


def _result(ok: bool, message: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"ok": ok, "message": message, **(payload or {})}


@router.get("/zones")
def list_zones() -> dict[str, Any]:
    """可选楼层/分区树（聚合砼浇筑记录的空间标注与在途凭据）。"""
    return {"ok": True, "items": handover_service.zone_summaries()}


@router.get("/view")
def handover_view(
    zone_key: str | None = Query(default=None),
    floor: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    credential_no: str | None = Query(default=None),
) -> dict[str, Any]:
    """楼层交接视图：分区范围、凭据清单（含逐项核验/依据状态）、回执与开工申请。"""
    return handover_service.view(
        zone_key=zone_key, floor=floor, zone=zone, credential_no=credential_no
    )


@router.get("/credentials")
def list_credentials(zone_key: str | None = Query(default=None)) -> dict[str, Any]:
    """凭据清单（用于核对同一分区的凭据数量）。"""
    return handover_service.list_credentials(zone_key=zone_key)


@router.get("/receipts")
def list_receipts(zone_key: str | None = Query(default=None)) -> dict[str, Any]:
    """签认回执清单。"""
    return handover_service.list_receipts(zone_key=zone_key)


@router.get("/start-eligibility")
def start_eligibility(
    segment: str = Query(...),
    zone_key: str | None = Query(default=None),
    floor: str | None = Query(default=None),
    zone: str | None = Query(default=None),
) -> dict[str, Any]:
    """核查某区段下一道工序当前可否开工，以及将使用哪份凭据/哪些核验依据。"""
    return handover_service.evaluate_start(
        zone_key=zone_key, floor=floor, zone=zone, segment=segment
    )


@router.get("/start-requests")
def list_start_requests(zone_key: str | None = Query(default=None)) -> dict[str, Any]:
    return handover_service.list_start_requests(zone_key=zone_key)


@router.post("/credentials")
def claim_credential(body: ClaimBody) -> dict[str, Any]:
    """监理按楼层/分区领取待验工序，生成或复用分区交接凭据。"""
    ok, message, payload = handover_service.claim(
        floor=body.floor,
        zone=body.zone,
        zone_key=body.zone_key,
        claimant=body.claimant,
        process_name=body.process_name,
        remark=body.remark,
    )
    return _result(ok, message, payload)


@router.post("/credentials/{no}/verifications")
def register_verification(no: str, body: VerifyBody) -> dict[str, Any]:
    """出场检查：按浇筑编号登记核验结果（可单条或批量 items）。"""
    ok, message, payload = handover_service.register_verification(
        no,
        code=body.code,
        result=body.result,
        detail=body.detail or "",
        verifier=body.verifier,
        items=body.items,
    )
    return _result(ok, message, payload)


@router.post("/credentials/{no}/sync")
def sync_credential(no: str) -> dict[str, Any]:
    """把砼侧补正/替代链路同步进交接视图（刷新前可显式调用）。"""
    ok, message, payload = handover_service.sync_credential(no)
    return _result(ok, message, payload)


@router.post("/credentials/{no}/sign")
def sign_credential(no: str, body: SignBody) -> dict[str, Any]:
    """整道工序签认：全部有效依据核验通过后生成固化的签认回执。"""
    ok, message, payload = handover_service.sign(
        no, signer=body.signer, result=body.result
    )
    return _result(ok, message, payload)


@router.post("/corrections")
def register_correction(body: CorrectionBody) -> dict[str, Any]:
    """砼浇筑凭分区交接凭据接收被退回条目并登记补正（如 C17 → C20）。"""
    ok, message, payload = handover_service.register_correction(
        credential_no=body.credential_no,
        replaces_code=body.replaces_code,
        code=body.code,
        values=body.values,
        submit=body.submit,
    )
    return _result(ok, message, payload)


@router.post("/start-requests")
def create_start_request(body: StartBody) -> dict[str, Any]:
    """提交区段开工申请，并立即给出可行性核查；可同时决定先行/等待整区。"""
    ok, message, payload = handover_service.create_start_request(
        zone_key=body.zone_key,
        floor=body.floor,
        zone=body.zone,
        segment=body.segment,
        process_name=body.process_name,
        applicant=body.applicant,
        decision=body.decision,
        note=body.note,
    )
    return _result(ok, message, payload)


@router.post("/start-requests/{no}/decide")
def decide_start_request(no: str, body: DecideBody) -> dict[str, Any]:
    """对已提交的区段开工申请作出办理决定：先行开工或等待整区材料。"""
    ok, message, payload = handover_service.decide_start_request(
        no, decision=body.decision, note=body.note
    )
    return _result(ok, message, payload)


@router.get("/credentials/{no}")
def get_credential(no: str) -> dict[str, Any]:
    credential = handover_service.get_credential(no)
    if credential is None:
        return _result(False, f"分区交接凭据 {no} 不存在")
    return {"ok": True, "credential": credential}


@router.get("/receipts/{receipt_no}")
def get_receipt(receipt_no: str) -> dict[str, Any]:
    receipt = handover_service.get_receipt(receipt_no)
    if receipt is None:
        return _result(False, f"签认回执 {receipt_no} 不存在")
    return {"ok": True, "receipt": receipt}
