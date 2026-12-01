"""楼层交接领域服务（工序验收的分区领取入口）。

业务主线（B2-北 场景）：

1. 监理按楼层 + 分区，从该分区「已确认」的砼浇筑记录中领取待验工序，
   生成唯一的「分区交接凭据」（同一分区同一未完成轮次只有一份可签认凭据，
   重复领取复用原凭据；B2-北夹层 C19 属于另一分区，不计入 B2-北）。
2. 监理在出场检查时按浇筑编号分别登记核验结果（如 C17、C18），此时不签认整道工序。
3. 砼浇筑撤回 C17 并凭凭据登记补正 C20；撤回使 C17 的现场核验失效，
   C20 必须重新补核、不能沿用 C17 的核验；未变的 C18 核验继续有效。
4. C18 覆盖独立西段：西段下一道工序可凭 C18 的有效核验先行开工，
   开工范围仅限已核验区段，不能代替 B2-北整区签认；C20 覆盖的东段在补核前不可开工。
5. 补核 C20 后用原凭据签认，签认回执固化实际采用的浇筑编号（C18、C20），
   事后补录不改变回执引用。

凭据与开工申请存放在同一 sqlite 库的独立表 handover_state（JSON 文档），
与 18 个业务模块的 modules 表互不干扰。
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from app.store import store

HANDOVER_TABLE = "handover_state"
EMPTY_STATE: dict[str, Any] = {"version": 1, "credentials": [], "start_requests": [], "seq": {}}

# 区段识别关键词（长词优先，避免「夹层」被「层」之类干扰）。
SEGMENT_KEYWORDS = ["西段", "东段", "中段", "南段", "北段", "夹层"]
FLOOR_CN_NUM = {
    "一": "B1", "二": "B2", "三": "B3", "四": "B4", "五": "B5",
    "六": "B6", "七": "B7", "八": "B8", "九": "B9", "十": "B10",
}


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_compact() -> str:
    return datetime.now().strftime("%Y%m%d")


def parse_scope(row: dict[str, Any]) -> dict[str, str]:
    """从浇筑记录的结构化字段（优先）或部位文本解析 楼层/分区/区段。"""
    floor = str(row.get("楼层") or "").strip()
    zone = str(row.get("分区") or "").strip()
    segment = str(row.get("区段") or "").strip()
    text = " ".join(
        str(row.get(field) or "")
        for field in ("浇筑部位", "附注", "养护方式", "工序名称", "验收部位")
    )

    if not floor:
        match = re.search(r"B\s*0*([0-9]+)", text, re.IGNORECASE)
        if match:
            floor = f"B{int(match.group(1))}"
        else:
            cn = re.search(r"地下\s*([一二三四五六七八九十]+)\s*层", text)
            if cn:
                floor = FLOOR_CN_NUM.get(cn.group(1), "")
    floor = re.sub(r"层$", "", floor).strip().upper()

    if not zone:
        if "夹层" in text:
            zone = "北夹层" if "北" in text else "夹层"
        else:
            match = re.search(r"B\s*[0-9]+\s*[-－—]\s*([东西南北中])", text)
            if match:
                zone = match.group(1)
    zone = re.sub(r"分区$", "", zone).strip()

    if not segment:
        for keyword in SEGMENT_KEYWORDS:
            if keyword in text:
                segment = keyword
                break

    zone_key = f"{floor}-{zone}" if floor and zone else (zone or floor)
    return {"floor": floor, "zone": zone, "zone_key": zone_key, "segment": segment}


def segment_matches(item_segment: Any, requested: str) -> bool:
    """区段覆盖匹配：精确/包含，或落到同一标准段关键词。"""
    a = str(item_segment or "").strip()
    b = str(requested or "").strip()
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    ka = next((s for s in SEGMENT_KEYWORDS if s in a), a)
    kb = next((s for s in SEGMENT_KEYWORDS if s in b), b)
    return bool(ka) and ka == kb


class HandoverRepository:
    """handover_state 单行 JSON 文档仓库，使用独立短事务。"""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else store.path
        self._ensure_table()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_table(self) -> None:
        with self._connect() as db:
            db.execute(
                f"CREATE TABLE IF NOT EXISTS {HANDOVER_TABLE} ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), "
                "payload TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            row = db.execute(
                f"SELECT payload FROM {HANDOVER_TABLE} WHERE id = 1"
            ).fetchone()
            if row is None:
                db.execute(
                    f"INSERT INTO {HANDOVER_TABLE}(id, payload, updated_at) VALUES (1, ?, ?)",
                    (json.dumps(EMPTY_STATE, ensure_ascii=False), now_text()),
                )
            db.commit()

    @staticmethod
    def _normalize(state: dict[str, Any] | None) -> dict[str, Any]:
        state = state or json.loads(json.dumps(EMPTY_STATE))
        state.setdefault("version", 1)
        state.setdefault("credentials", [])
        state.setdefault("start_requests", [])
        state.setdefault("seq", {})
        return state

    def load(self) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                f"SELECT payload FROM {HANDOVER_TABLE} WHERE id = 1"
            ).fetchone()
        return self._normalize(json.loads(row["payload"]) if row else None)

    def save(self, state: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute(
                f"UPDATE {HANDOVER_TABLE} SET payload = ?, updated_at = ? WHERE id = 1",
                (json.dumps(self._normalize(state), ensure_ascii=False), now_text()),
            )
            db.commit()

    @contextmanager
    def mutate(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                f"SELECT payload FROM {HANDOVER_TABLE} WHERE id = 1"
            ).fetchone()
            state = self._normalize(json.loads(row["payload"]) if row else None)
            yield state
            conn.execute(
                f"UPDATE {HANDOVER_TABLE} SET payload = ?, updated_at = ? WHERE id = 1",
                (json.dumps(state, ensure_ascii=False), now_text()),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


class HandoverService:
    """楼层交接的全部领域规则；路由层只做参数收发。"""

    def __init__(self) -> None:
        self.repo = HandoverRepository()

    # ------------------------------------------------------------------ 读取

    @staticmethod
    def _concrete_rows() -> list[dict[str, Any]]:
        return list(store.rows("concrete"))

    def _live_concrete(
        self, *, code: str | None = None, concrete_id: int | None = None
    ) -> dict[str, Any] | None:
        for row in self._concrete_rows():
            if concrete_id is not None and row.get("id") == concrete_id:
                return row
            if code is not None and str(row.get("登记编号") or "") == str(code):
                return row
        return None

    def resolve_zone_key(
        self,
        *,
        zone_key: str | None = None,
        floor: str | None = None,
        zone: str | None = None,
    ) -> str:
        if zone_key and str(zone_key).strip():
            return str(zone_key).strip()
        floor_norm = re.sub(r"层$", "", str(floor or "").strip()).upper()
        zone_norm = re.sub(r"分区$", "", str(zone or "").strip())
        if floor_norm and zone_norm:
            return f"{floor_norm}-{zone_norm}"
        if zone_norm:
            for row in self._concrete_rows():
                scope = parse_scope(row)
                if scope["zone"] == zone_norm and scope["zone_key"]:
                    return scope["zone_key"]
        if floor_norm:
            return floor_norm
        return ""

    def zone_summaries(self, state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """从砼浇筑记录聚合可选楼层/分区，附带确认数量与在途凭据。"""
        groups: dict[str, dict[str, Any]] = {}
        for row in self._concrete_rows():
            scope = parse_scope(row)
            key = scope["zone_key"]
            if not key:
                continue
            code = str(row.get("登记编号") or row.get("id"))
            group = groups.setdefault(
                key,
                {
                    "zone_key": key,
                    "floor": scope["floor"],
                    "zone": scope["zone"],
                    "label": key,
                    "segments": [],
                    "codes": [],
                    "confirmed_codes": [],
                    "total": 0,
                    "confirmed_count": 0,
                },
            )
            group["total"] += 1
            group["codes"].append(code)
            if scope["segment"] and scope["segment"] not in group["segments"]:
                group["segments"].append(scope["segment"])
            if row.get("status") == "已确认":
                group["confirmed_count"] += 1
                group["confirmed_codes"].append(code)

        state = state or self.repo.load()
        active = {
            c["zone_key"]: c["no"]
            for c in state["credentials"]
            if c.get("status") == "进行中"
        }
        for group in groups.values():
            group["active_credential_no"] = active.get(group["zone_key"])
            if group["confirmed_count"] <= 0:
                group["claimable"] = False
                group["blocked_reason"] = "该分区暂无已确认的砼浇筑记录"
            elif group["zone_key"] in active:
                group["claimable"] = False
                group["blocked_reason"] = f"已有进行中的交接凭据 {active[group['zone_key']]}"
            else:
                group["claimable"] = True
                group["blocked_reason"] = None
        return sorted(groups.values(), key=lambda g: g["zone_key"])

    @staticmethod
    def _find_credential(
        state: dict[str, Any], no: str
    ) -> dict[str, Any] | None:
        return next((c for c in state["credentials"] if c.get("no") == no), None)

    def _make_item(self, row: dict[str, Any], *, role: str) -> dict[str, Any]:
        scope = parse_scope(row)
        return {
            "uid": f"IT-{row.get('id')}",
            "code": str(row.get("登记编号") or row.get("id")),
            "concrete_id": row.get("id"),
            "segment": scope["segment"],
            "location": row.get("浇筑部位", ""),
            "volume": row.get("浇筑方量", ""),
            "mix": row.get("配合比编号", ""),
            "role": role,
            "replaces": None,
            "replaced_by": None,
            "verify": None,
            "verify_usable": False,
            "created_at": now_text(),
        }

    def project_item(self, item: dict[str, Any], credential: dict[str, Any]) -> dict[str, Any]:
        """结合砼记录当前状态，计算凭据清单项的展示状态与核验可用性。

        item_state 取值：已核验 / 待核验 / 待补核 / 依据撤回 / 依据缺失。
        """
        out = dict(item)
        code = item.get("code")
        live = self._live_concrete(code=code, concrete_id=item.get("concrete_id"))
        out["concrete_status"] = live.get("status") if live else "记录缺失"
        out["location"] = item.get("location") or (live or {}).get("浇筑部位", "")
        out["segment"] = item.get("segment") or parse_scope(live or {}).get("segment", "")
        out["volume"] = item.get("volume") or (live or {}).get("浇筑方量", "")
        out["mix"] = item.get("mix") or (live or {}).get("配合比编号", "")

        # 替换链路：凭据内显式链接 + 砼记录上的「替代编号」。
        replaces_map = {
            it.get("replaces"): it.get("code")
            for it in credential.get("items", [])
            if it.get("replaces")
        }
        replacement_code = item.get("replaced_by") or replaces_map.get(code)
        out["replaced_by"] = replacement_code
        replacement_item = next(
            (it for it in credential.get("items", []) if it.get("code") == replacement_code),
            None,
        )
        out["replacement_state"] = (
            (replacement_item or {}).get("item_state")
            if replacement_item is not None
            else None
        )

        verify = item.get("verify")
        basis_confirmed = bool(live and live.get("status") == "已确认")
        withdrawn = bool(live and live.get("status") == "已撤回")

        if item.get("retired") or (withdrawn and replacement_code):
            out["item_state"] = "依据撤回"
            out["verify_usable"] = False
            out["issue"] = (
                f"原浇筑依据 {code} 已撤回，现场核验随撤回失效"
                + (f"，由替代记录 {replacement_code} 补正，{replacement_code} 须重新核验"
                   if replacement_code else "，且暂无替代记录")
            )
            if verify:
                out["verify_state"] = "原核验已失效"
        elif withdrawn:
            out["item_state"] = "依据缺失"
            out["verify_usable"] = False
            out["issue"] = f"浇筑记录 {code} 已撤回，凭据缺少有效依据"
            if verify:
                out["verify_state"] = "原核验已失效"
        elif verify and verify.get("result"):
            out["item_state"] = "已核验"
            out["verify_usable"] = basis_confirmed
            out["issue"] = "" if basis_confirmed else (
                f"浇筑记录 {code} 当前为「{out['concrete_status']}」，原核验依据无效"
            )
            out["verify_state"] = "核验有效" if basis_confirmed else "核验失效"
        elif item.get("role") == "replacement" or item.get("replaces"):
            out["item_state"] = "待补核"
            out["verify_usable"] = False
            out["issue"] = (
                f"替代记录 {code} 须由监理从原工序重新核验，"
                f"不能沿用 {item.get('replaces')} 的现场核验"
            )
            out["verify_state"] = "未补核"
        else:
            out["item_state"] = "待核验"
            out["verify_usable"] = False
            out["issue"] = ""
            out["verify_state"] = "未核验"
        out["verify"] = verify
        return out

    def build_credential_view(
        self, credential: dict[str, Any], state: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        items = [self.project_item(it, credential) for it in credential.get("items", [])]
        view = dict(credential)
        view["items"] = items
        view["active_items"] = [
            i for i in items if i["item_state"] not in ("依据撤回",)
        ]
        view["verified_codes"] = [
            i["code"] for i in items if i["item_state"] == "已核验" and i.get("verify_usable")
        ]
        view["pending_codes"] = [
            i["code"] for i in items if i["item_state"] in ("待核验", "待补核", "依据缺失")
        ]
        view["retired_codes"] = [
            i["code"] for i in items if i["item_state"] in ("依据撤回", "依据缺失")
        ]
        view["sign_ready"] = bool(view["active_items"]) and all(
            i["item_state"] == "已核验" and i.get("verify_usable")
            for i in view["active_items"]
        )
        state = state or self.repo.load()
        view["start_requests"] = [
            dict(r) for r in state.get("start_requests", [])
            if r.get("credential_no") == credential.get("no")
        ]
        return view

    def credential_summary(self, cred: dict[str, Any]) -> dict[str, Any]:
        view = self.build_credential_view(cred)
        signoff = cred.get("signoff") or {}
        return {
            "no": cred["no"],
            "zone_key": cred["zone_key"],
            "floor": cred.get("floor", ""),
            "zone": cred.get("zone", ""),
            "round": cred.get("round", 1),
            "status": cred["status"],
            "claimant": cred.get("claimant", ""),
            "process_name": cred.get("process_name", ""),
            "claimed_at": cred.get("claimed_at", ""),
            "signed_at": cred.get("signed_at"),
            "item_count": len(view["items"]),
            "verified_codes": view["verified_codes"],
            "pending_codes": view["pending_codes"],
            "retired_codes": view["retired_codes"],
            "sign_ready": view["sign_ready"],
            "receipt_no": signoff.get("receipt_no"),
            "adopted_codes": signoff.get("adopted_codes", []),
        }

    def view(
        self,
        *,
        zone_key: str | None = None,
        floor: str | None = None,
        zone: str | None = None,
        credential_no: str | None = None,
    ) -> dict[str, Any]:
        state = self.repo.load()
        zones = self.zone_summaries(state)
        key = self.resolve_zone_key(zone_key=zone_key, floor=floor, zone=zone)
        if not key and zones:
            key = zones[0]["zone_key"]

        credential_view = None
        if credential_no:
            cred = self._find_credential(state, credential_no)
            if cred is not None:
                credential_view = self.build_credential_view(cred, state)
        else:
            active = next(
                (c for c in state["credentials"]
                 if c["zone_key"] == key and c.get("status") == "进行中"),
                None,
            )
            target = active
            if target is None:
                same_zone = [c for c in state["credentials"] if c["zone_key"] == key]
                target = same_zone[-1] if same_zone else None
            if target is not None:
                credential_view = self.build_credential_view(target, state)

        pool = [
            {
                "id": row.get("id"),
                "code": str(row.get("登记编号") or row.get("id")),
                "status": row.get("status"),
                "location": row.get("浇筑部位", ""),
                "segment": parse_scope(row).get("segment", ""),
                "volume": row.get("浇筑方量", ""),
                "mix": row.get("配合比编号", ""),
                "replaces": row.get("替代编号", ""),
                "owner": row.get("负责人", ""),
            }
            for row in self._concrete_rows()
            if parse_scope(row)["zone_key"] == key
        ]
        credentials = [
            self.credential_summary(c)
            for c in reversed([c for c in state["credentials"] if c["zone_key"] == key])
        ]
        requests = [
            dict(r) for r in reversed(state["start_requests"])
            if r["zone_key"] == key
        ]
        return {
            "ok": True,
            "zone_key": key,
            "zones": zones,
            "credential": credential_view,
            "credentials": credentials,
            "pool": pool,
            "start_requests": requests,
        }

    def list_credentials(self, zone_key: str | None = None) -> dict[str, Any]:
        state = self.repo.load()
        creds = state["credentials"]
        if zone_key:
            key = self.resolve_zone_key(zone_key=zone_key)
            creds = [c for c in creds if c["zone_key"] == key]
        items = [self.credential_summary(c) for c in reversed(creds)]
        return {"ok": True, "items": items, "total": len(items)}

    def get_credential(self, no: str) -> dict[str, Any] | None:
        state = self.repo.load()
        cred = self._find_credential(state, no)
        return self.build_credential_view(cred, state) if cred else None

    def list_receipts(self, zone_key: str | None = None) -> dict[str, Any]:
        state = self.repo.load()
        receipts = [
            c["signoff"] for c in state["credentials"]
            if c.get("signoff") and (not zone_key or c["zone_key"] == self.resolve_zone_key(zone_key=zone_key))
        ]
        return {"ok": True, "items": list(reversed(receipts)), "total": len(receipts)}

    def get_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        state = self.repo.load()
        for cred in state["credentials"]:
            if cred.get("signoff", {}).get("receipt_no") == receipt_no:
                return cred["signoff"]
        return None

    # ------------------------------------------------------------------ 领取

    def claim(
        self,
        *,
        floor: str | None = None,
        zone: str | None = None,
        zone_key: str | None = None,
        claimant: str | None = "监理工程师",
        process_name: str | None = None,
        remark: str | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        claimant = (claimant or "监理工程师").strip() or "监理工程师"
        key = self.resolve_zone_key(zone_key=zone_key, floor=floor, zone=zone)
        if not key:
            return False, "请指定楼层与分区（例如 floor=B2、zone=北，或 zone_key=B2-北）", None

        with self.repo.mutate() as state:
            active = next(
                (c for c in state["credentials"]
                 if c["zone_key"] == key and c.get("status") == "进行中"),
                None,
            )
            if active is not None:
                view = self.build_credential_view(active, state)
                return True, (
                    f"分区 {key} 已有进行中的交接凭据 {active['no']}（领取人：{active.get('claimant')}），"
                    "同一轮不重复发放，已继续使用原凭据"
                ), {"credential": view, "reused": True}

            confirmed = [
                row for row in self._concrete_rows()
                if row.get("status") == "已确认"
                and parse_scope(row)["zone_key"] == key
            ]
            if not confirmed:
                confirmed_elsewhere = sorted({
                    parse_scope(row)["zone_key"]
                    for row in self._concrete_rows()
                    if row.get("status") == "已确认" and parse_scope(row)["zone_key"]
                })
                hint = ""
                same_floor = [k for k in confirmed_elsewhere if key.split("-")[0] and k.startswith(key.split("-")[0]) and k != key]
                if same_floor:
                    hint = f"；同楼层的 {'、'.join(same_floor)} 记录属于其他分区，不计入 {key}"
                return False, f"分区 {key} 暂无已确认的砼浇筑记录，不能领取待验工序{hint}", None

            seq = int(state["seq"].get(key, 0)) + 1
            state["seq"][key] = seq
            floor_part, _, zone_part = key.partition("-")
            no = f"HJ-{key}-{seq:03d}"
            codes = [str(r.get("登记编号") or r.get("id")) for r in sorted(confirmed, key=lambda r: r.get("id", 0))]
            credential = {
                "no": no,
                "zone_key": key,
                "floor": floor_part or (confirmed[0].get("楼层") or ""),
                "zone": zone_part or (confirmed[0].get("分区") or ""),
                "round": seq,
                "status": "进行中",
                "claimant": claimant,
                "process_name": process_name or f"{key} 楼层分区工序交接验收",
                "remark": remark or "",
                "claimed_at": now_text(),
                "items": [
                    self._make_item(row, role="original")
                    for row in sorted(confirmed, key=lambda r: r.get("id", 0))
                ],
                "events": [
                    {
                        "at": now_text(),
                        "type": "claim",
                        "text": f"监理 {claimant} 按 {key} 领取待验工序，纳入 {len(codes)} 条已确认浇筑记录：{'、'.join(codes)}",
                    }
                ],
                "signoff": None,
            }
            state["credentials"].append(credential)
            view = self.build_credential_view(credential, state)
            return True, (
                f"已领取 {key} 待验工序，分区交接凭据 {no} 已生成，"
                f"纳入浇筑依据 {'、'.join(codes)}；请在出场检查时逐条登记核验"
            ), {"credential": view, "reused": False}

    # ------------------------------------------------------------------ 核验

    def register_verification(
        self,
        no: str,
        *,
        code: str | None = None,
        result: str | None = None,
        detail: str = "",
        verifier: str | None = None,
        items: list[dict[str, Any]] | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        targets = items if items else [{
            "code": code, "result": result, "detail": detail, "verifier": verifier,
        }]
        targets = [t for t in targets if isinstance(t, dict)]
        if not targets:
            return False, "请提供核验编号 code 与核验结果 result", None

        with self.repo.mutate() as state:
            credential = self._find_credential(state, no)
            if credential is None:
                return False, f"分区交接凭据 {no} 不存在", None
            if credential.get("status") != "进行中":
                return False, f"凭据 {no} 已签认归档（回执 {credential.get('signoff', {}).get('receipt_no')}），核验记录不可再改", None

            saved: list[str] = []
            for target in targets:
                target_code = str(target.get("code") or "").strip()
                item = next((i for i in credential["items"] if i.get("code") == target_code), None)
                if item is None:
                    return False, f"凭据 {no} 中没有浇筑编号 {target_code}，请先同步补正记录", None
                live = self._live_concrete(code=target_code, concrete_id=item.get("concrete_id"))
                if live is not None and live.get("status") == "已撤回":
                    return False, f"浇筑编号 {target_code} 已撤回，不能再登记核验；请对其替代记录重新补核", None
                if live is not None and live.get("status") != "已确认":
                    return False, f"浇筑编号 {target_code} 当前为「{live.get('status')}」，尚未确认，不能登记出场核验", None
                verdict = str(target.get("result") or "").strip()
                if not verdict:
                    return False, f"请填写 {target_code} 的出场核验结果", None
                who = str(
                    target.get("verifier") or verifier or credential.get("claimant") or "监理工程师"
                ).strip()
                item["verify"] = {
                    "stage": "出场检查",
                    "result": verdict,
                    "detail": str(target.get("detail") or "").strip(),
                    "verifier": who,
                    "at": now_text(),
                }
                item["verify_usable"] = True
                credential.setdefault("events", []).append({
                    "at": now_text(),
                    "type": "verify",
                    "text": f"出场检查登记 {target_code} 核验结果：{verdict}（{who}）",
                })
                saved.append(target_code)

            view = self.build_credential_view(credential, state)
            return True, f"已登记出场核验：{'、'.join(saved)}；未签认整道工序", {"credential": view}

    # ------------------------------------------------------------------ 补正同步

    def _append_replacement_locked(
        self,
        credential: dict[str, Any],
        *,
        old_code: str,
        new_row: dict[str, Any],
        event_text: str | None = None,
    ) -> dict[str, Any]:
        new_code = str(new_row.get("登记编号") or new_row.get("id"))
        existing = next((i for i in credential["items"] if i.get("code") == new_code), None)
        if existing is None:
            item = self._make_item(new_row, role="replacement")
            item["replaces"] = old_code
            item["source"] = "correction"
            credential["items"].append(item)
        for item in credential["items"]:
            if item.get("code") == old_code:
                item["replaced_by"] = new_code
        credential.setdefault("events", []).append({
            "at": now_text(),
            "type": "correction",
            "text": event_text
            or f"砼浇筑凭凭据接收退回条目 {old_code}，登记补正 {new_code} 并同步交接视图；{new_code} 待监理重新核验",
        })
        return credential

    def sync_credential(self, no: str) -> tuple[bool, str, dict[str, Any] | None]:
        """把砼记录侧的补正链路（替代编号） reconciliation 到凭据清单。"""
        with self.repo.mutate() as state:
            credential = self._find_credential(state, no)
            if credential is None:
                return False, f"分区交接凭据 {no} 不存在", None
            added: list[str] = []
            known_codes = {i.get("code") for i in credential["items"]}
            for row in self._concrete_rows():
                scope = parse_scope(row)
                if scope["zone_key"] != credential["zone_key"]:
                    continue
                new_code = str(row.get("登记编号") or row.get("id"))
                old_code = str(row.get("替代编号") or "").strip()
                if old_code and new_code not in known_codes and old_code in known_codes:
                    self._append_replacement_locked(
                        credential, old_code=old_code, new_row=row,
                        event_text=f"同步砼侧补正链路：{old_code} → {new_code} 已加入凭据待补核",
                    )
                    added.append(new_code)
                    known_codes.add(new_code)
            view = self.build_credential_view(credential, state)
            message = (
                f"凭据 {no} 已同步，新增替代记录：{'、'.join(added)}"
                if added else f"凭据 {no} 已是最新，没有待同步的补正记录"
            )
            return True, message, {"credential": view, "added": added}

    def register_correction(
        self,
        *,
        credential_no: str,
        replaces_code: str,
        code: str | None = None,
        values: dict[str, Any] | None = None,
        submit: bool = False,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """砼浇筑凭凭据接收被退回条目并登记补正（编排砼模块 + 交接文档）。"""
        # 延迟导入避免服务包初始化循环。
        from app.services.concrete import ConcreteService
        from app.store import store as active_store  # noqa: F401  (保持与全局同一 store)

        values = dict(values or {})
        state = self.repo.load()
        credential = self._find_credential(state, credential_no)
        if credential is None:
            return False, f"分区交接凭据 {credential_no} 不存在", None
        if credential.get("status") != "进行中":
            return False, f"凭据 {credential_no} 已签认归档，不能再登记补正", None
        old_code = str(replaces_code or "").strip()
        old_item = next((i for i in credential["items"] if i.get("code") == old_code), None)
        if old_item is None:
            return False, f"凭据 {credential_no} 的交接清单中没有被退回条目 {old_code}", None

        old_row = self._live_concrete(code=old_code, concrete_id=old_item.get("concrete_id"))
        if old_row is None:
            return False, f"被退回条目 {old_code} 的砼浇筑记录不存在", None
        if old_row.get("status") != "已撤回":
            return False, (
                f"被退回条目 {old_code} 当前状态为「{old_row.get('status')}」，"
                "需先在砼浇筑记录中执行「撤回记录」，再凭凭据登记补正"
            ), None

        new_code = str(code or values.get("登记编号") or "").strip()
        if not new_code:
            return False, "请填写补正浇筑编号（例如 C20）", None
        if self._live_concrete(code=new_code):
            return False, f"浇筑编号 {new_code} 已存在，不能重复登记", None

        scope = parse_scope(old_row)
        payload_values: dict[str, Any] = dict(values)
        payload_values["登记编号"] = new_code
        payload_values.setdefault("浇筑部位", old_row.get("浇筑部位", ""))
        payload_values.setdefault("浇筑方量", old_row.get("浇筑方量", ""))
        payload_values.setdefault("配合比编号", old_row.get("配合比编号", ""))
        payload_values.setdefault("楼层", scope["floor"] or credential.get("floor") or "")
        payload_values.setdefault("分区", scope["zone"] or credential.get("zone") or "")
        # 替代记录覆盖与被退回条目相同的区段（如 C17 在东段，则 C20 也覆盖东段）。
        payload_values.setdefault("区段", old_item.get("segment") or scope["segment"] or "")
        payload_values["替代编号"] = old_code

        concrete_service = ConcreteService()
        new_entry, missing = concrete_service.create_entry(payload_values)
        if missing or new_entry is None:
            return False, f"补正记录登记失败，缺少必填字段：{'、'.join(missing)}", None

        # 回写砼侧补正链接（额外键随 JSON 持久化，不影响通用列表字段）。
        with store.edit("concrete"):
            created = store.find("concrete", new_entry["id"])
            if created is not None:
                created["交接凭据"] = credential_no
                created["补正类型"] = "撤回补正"
            original = store.find("concrete", old_row["id"])
            if original is not None:
                original["补正编号"] = new_code
                original["退回凭据"] = credential_no

        if submit:
            concrete_service.run_action(new_entry["id"], "提交确认")
            concrete_service.run_action(new_entry["id"], "确认浇筑")
            new_entry = concrete_service.get_entry(new_entry["id"]) or new_entry

        with self.repo.mutate() as next_state:
            target = self._find_credential(next_state, credential_no)
            if target is None:  # 理论不可能
                return False, "凭据在同步时丢失", None
            self._append_replacement_locked(
                target,
                old_code=old_code,
                new_row=new_entry,
                event_text=(
                    f"砼浇筑凭凭据 {credential_no} 接收被退回条目 {old_code} 并登记补正 "
                    f"{new_code}（状态：{new_entry.get('status')}），替代编号已同步交接视图，待监理重新核验"
                ),
            )
            view = self.build_credential_view(target, next_state)

        return True, (
            f"砼浇筑已凭凭据 {credential_no} 接收退回条目 {old_code}，"
            f"登记补正 {new_code}（{new_entry.get('status')}）并同步到交接视图；"
            f"{new_code} 不得沿用 {old_code} 的现场核验，须重新补核"
        ), {"credential": view, "replacement": new_entry}

    # ------------------------------------------------------------------ 签认回执

    def _receipt_item(self, item: dict[str, Any]) -> dict[str, Any]:
        verify = item.get("verify") or {}
        return {
            "code": item.get("code"),
            "concrete_id": item.get("concrete_id"),
            "segment": item.get("segment", ""),
            "location": item.get("location", ""),
            "volume": item.get("volume", ""),
            "mix": item.get("mix", ""),
            "role": item.get("role", "original"),
            "replaces": item.get("replaces"),
            "concrete_status": item.get("concrete_status"),
            "verify_result": verify.get("result", ""),
            "verify_detail": verify.get("detail", ""),
            "verifier": verify.get("verifier", ""),
            "verified_at": verify.get("at", ""),
        }

    def sign(
        self,
        no: str,
        *,
        signer: str | None = None,
        result: str = "同意签认整道工序",
    ) -> tuple[bool, str, dict[str, Any] | None]:
        receipt: dict[str, Any] | None = None
        with self.repo.mutate() as state:
            credential = self._find_credential(state, no)
            if credential is None:
                return False, f"分区交接凭据 {no} 不存在", None
            if credential.get("status") != "进行中":
                existing = credential.get("signoff") or {}
                return False, (
                    f"凭据 {no} 已签认，回执 {existing.get('receipt_no')} "
                    f"固化采用 {'、'.join(existing.get('adopted_codes', []))}"
                ), {"receipt": existing}

            view = self.build_credential_view(credential, state)
            blockers: list[str] = []
            for item in view["items"]:
                if item["item_state"] == "依据撤回":
                    continue
                if item["item_state"] == "依据缺失":
                    blockers.append(f"{item['code']} 依据已撤回且无替代记录")
                elif item["item_state"] in ("待核验", "待补核"):
                    blockers.append(f"{item['code']} 尚未完成出场核验（{item['item_state']}）")
                elif item["item_state"] == "已核验" and not item.get("verify_usable"):
                    blockers.append(f"{item['code']} 的核验依据已失效")
            if blockers:
                return False, "整道工序暂不能签认：" + "；".join(blockers), {
                    "credential": view, "blockers": blockers,
                }

            adopted = [
                self._receipt_item(item)
                for item in view["items"]
                if item["item_state"] == "已核验" and item.get("verify_usable")
            ]
            adopted_codes = [entry["code"] for entry in adopted]
            retired = [
                {"code": item["code"], "issue": item.get("issue", "")}
                for item in view["items"]
                if item["item_state"] == "依据撤回"
            ]
            seq = int(state["seq"].get("receipt", 0)) + 1
            state["seq"]["receipt"] = seq
            receipt_no = f"QSR-{today_compact()}-{seq:04d}"
            partial_refs = [
                r["no"] for r in state["start_requests"]
                if r.get("credential_no") == no and r.get("status") == "已准予先行开工"
            ]
            receipt = {
                "receipt_no": receipt_no,
                "credential_no": no,
                "zone_key": credential["zone_key"],
                "floor": credential.get("floor", ""),
                "zone": credential.get("zone", ""),
                "process_name": credential.get("process_name", ""),
                "claimant": credential.get("claimant", ""),
                "signer": signer or credential.get("claimant") or "监理工程师",
                "result": result or "同意签认整道工序",
                "signed_at": now_text(),
                "adopted_codes": adopted_codes,
                "adopted": adopted,
                "retired": retired,
                "partial_start_requests": partial_refs,
                "immutable_note": (
                    "回执固化签认时实际采用的浇筑编号与核验引用；此后再补录浇筑记录或新增条目，"
                    "均不改变本回执已经签认的引用。区段先行开工只覆盖其已核验范围，不代替整区签认。"
                ),
            }
            credential["status"] = "已签认"
            credential["signed_at"] = receipt["signed_at"]
            credential["signoff"] = receipt
            credential.setdefault("events", []).append({
                "at": receipt["signed_at"],
                "type": "sign",
                "text": f"整道工序签认，回执 {receipt_no} 实际采用浇筑编号：{'、'.join(adopted_codes)}",
            })

        # 交接文档事务提交后，再向工序验收模块留痕一条已确认记录（顺序事务）。
        inspection_entry_id = self._record_inspection_signoff(receipt)
        if inspection_entry_id is not None and receipt is not None:
            receipt["inspection_entry_id"] = inspection_entry_id
            # 把留痕 id 补进已持久化的凭据回执（单独一次短事务）。
            with self.repo.mutate() as state:
                cred = self._find_credential(state, no)
                if cred is not None and cred.get("signoff"):
                    cred["signoff"]["inspection_entry_id"] = inspection_entry_id

        assert receipt is not None
        state_view = self.get_credential(no)
        return True, (
            f"整道工序已签认，签认回执 {receipt['receipt_no']} 可查；"
            f"实际采用浇筑编号：{'、'.join(receipt['adopted_codes'])}"
        ), {"receipt": receipt, "credential": state_view}

    def _record_inspection_signoff(self, receipt: dict[str, Any]) -> int | None:
        """在工序验收模块生成一条已确认的交接签认记录，失败不影响回执本身。"""
        try:
            from app.services.inspection import InspectionService

            service = InspectionService()
            entry, missing = service.create_entry({
                "工序名称": f"{receipt['zone_key']}楼层分区工序交接验收（{receipt['credential_no']}）",
                "验收日期": receipt["signed_at"][:10],
                "验收结果": f"签认通过；实际采用浇筑编号 {'、'.join(receipt['adopted_codes'])}",
                "验收人员": receipt["signer"],
                "登记编号": receipt["receipt_no"],
                "负责人": receipt["claimant"],
                "附注": (
                    f"交接凭据 {receipt['credential_no']}；"
                    f"撤回/替代：{'、'.join(r['code'] for r in receipt.get('retired', [])) or '无'}；"
                    f"区段先行开工：{'、'.join(receipt.get('partial_start_requests', [])) or '无'}"
                ),
            })
            if entry is None:
                return None
            with store.edit("inspection"):
                record = store.find("inspection", entry["id"])
                if record is not None:
                    record["status"] = "已确认"
                    record["pending"] = False
                    record["abnormal"] = False
                    record["交接凭据"] = receipt["credential_no"]
                    record["签认回执"] = receipt["receipt_no"]
                    record["采用浇筑编号"] = "、".join(receipt["adopted_codes"])
            return int(entry["id"])
        except Exception:  # 留痕属于旁路，不能让签认主流程失败
            return None

    # ------------------------------------------------------------------ 区段开工

    def evaluate_start(
        self, *, zone_key: str | None = None, floor: str | None = None,
        zone: str | None = None, segment: str = "",
    ) -> dict[str, Any]:
        key = self.resolve_zone_key(zone_key=zone_key, floor=floor, zone=zone)
        seg = str(segment or "").strip()
        evaluation: dict[str, Any] = {
            "zone_key": key,
            "segment": seg,
            "can_start": False,
            "credential_no": None,
            "credential_status": None,
            "basis_codes": [],
            "basis": [],
            "blockers": [],
            "scope_limit": "开工只可覆盖自身已经核验的区段范围，不能代替 B2-北 整区签认",
        }
        state = self.repo.load()
        credential = next(
            (c for c in state["credentials"]
             if c["zone_key"] == key and c.get("status") == "进行中"),
            None,
        )
        if credential is None:
            evaluation["blockers"].append(f"分区 {key} 暂无进行中的交接凭据，请监理先从本区领取待验工序")
            return evaluation

        evaluation["credential_no"] = credential["no"]
        evaluation["credential_status"] = credential.get("status")
        view = self.build_credential_view(credential, state)
        matched = [i for i in view["items"] if segment_matches(i.get("segment"), seg)]
        if not matched:
            evaluation["blockers"].append(
                f"凭据 {credential['no']} 的交接清单中没有覆盖「{seg or '未指定区段'}」的浇筑依据"
            )
            return evaluation

        matched_codes = {i["code"] for i in matched}
        for item in matched:
            state_name = item["item_state"]
            if state_name == "依据撤回":
                # 若其替代记录也在本次匹配范围内，则由替代记录承担依据要求。
                if item.get("replaced_by") and item["replaced_by"] in matched_codes:
                    continue
                evaluation["blockers"].append(
                    f"「{seg}」原依据 {item['code']} 已撤回且没有替代记录"
                )
            elif state_name == "已核验" and item.get("verify_usable"):
                verify = item.get("verify") or {}
                evaluation["basis_codes"].append(item["code"])
                evaluation["basis"].append({
                    "code": item["code"],
                    "segment": item.get("segment", ""),
                    "location": item.get("location", ""),
                    "concrete_status": item.get("concrete_status"),
                    "verify_result": verify.get("result", ""),
                    "verifier": verify.get("verifier", ""),
                    "verified_at": verify.get("at", ""),
                    "credential_no": credential["no"],
                })
            elif state_name == "依据缺失":
                evaluation["blockers"].append(
                    f"「{seg}」依据 {item['code']} 已撤回且缺少替代，无法开工"
                )
            else:
                evaluation["blockers"].append(
                    f"「{seg}」的浇筑依据 {item['code']} 状态为「{state_name}」，核验尚未完成"
                )

        evaluation["can_start"] = bool(evaluation["basis_codes"]) and not evaluation["blockers"]
        return evaluation

    def create_start_request(
        self,
        *,
        zone_key: str | None = None,
        floor: str | None = None,
        zone: str | None = None,
        segment: str,
        process_name: str | None = None,
        applicant: str | None = None,
        decision: str | None = None,
        note: str | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        evaluation = self.evaluate_start(
            zone_key=zone_key, floor=floor, zone=zone, segment=segment
        )
        with self.repo.mutate() as state:
            seq = int(state["seq"].get("start", 0)) + 1
            state["seq"]["start"] = seq
            req_no = f"KG-{evaluation['zone_key']}-{segment or 'SEG'}-{seq:03d}"
            request = {
                "no": req_no,
                "zone_key": evaluation["zone_key"],
                "segment": segment,
                "scope_label": f"{evaluation['zone_key']}{segment}",
                "process_name": process_name or f"{segment}下一道工序",
                "applicant": applicant or "下一道工序施工班组",
                "credential_no": evaluation["credential_no"],
                "evaluation": evaluation,
                "status": "待办理",
                "decision": None,
                "note": "",
                "created_at": now_text(),
                "decided_at": None,
            }
            state["start_requests"].append(request)

            decision_norm = (decision or "").strip().lower()
            if decision_norm in ("approve_partial", "approve", "先行", "先行开工"):
                if evaluation["can_start"]:
                    scope_clause = (
                        f"先行开工仅限 {segment} 自身已经核验的范围"
                        f"（依据 {'、'.join(evaluation['basis_codes'])}），不能代替 {evaluation['zone_key']} 整区签认"
                    )
                    request["status"] = "已准予先行开工"
                    request["decision"] = "approve_partial"
                    request["decided_at"] = now_text()
                    request["scope_limit"] = scope_clause
                    request["note"] = (
                        f"{note.strip()}；{scope_clause}" if note and note.strip() else scope_clause
                    )
                    message = (
                        f"{segment} 开工申请 {req_no} 核查通过：可凭凭据 {evaluation['credential_no']} "
                        f"与已核验依据 {'、'.join(evaluation['basis_codes'])} 先行开工（仅限 {segment}）"
                    )
                    return True, message, {"request": dict(request), "evaluation": evaluation}
                request["note"] = "核查不通过：" + "；".join(evaluation["blockers"])
                return False, f"{segment} 开工申请 {req_no} 暂不能办理：" + request["note"], {
                    "request": dict(request), "evaluation": evaluation,
                }
            if decision_norm in ("hold", "wait", "hold_whole_zone", "等待"):
                request["status"] = "已等待整区材料"
                request["decision"] = "hold_whole_zone"
                request["decided_at"] = now_text()
                request["note"] = note or "选择继续等待整区材料齐备与整区签认"
                return True, f"{segment} 开工申请 {req_no} 已登记为等待整区材料", {
                    "request": dict(request), "evaluation": evaluation,
                }
            return True, (
                f"{segment} 开工申请 {req_no} 已提交；可行性核查："
                + ("可先行开工" if evaluation["can_start"] else "暂不满足开工条件")
            ), {"request": dict(request), "evaluation": evaluation}

    def decide_start_request(
        self, no: str, *, decision: str, note: str | None = None
    ) -> tuple[bool, str, dict[str, Any] | None]:
        with self.repo.mutate() as state:
            request = next((r for r in state["start_requests"] if r.get("no") == no), None)
            if request is None:
                return False, f"开工申请 {no} 不存在", None
            decision_norm = decision.strip().lower()
            if decision_norm in ("approve_partial", "approve", "先行", "先行开工"):
                evaluation = self.evaluate_start(
                    zone_key=request["zone_key"], segment=request["segment"]
                )
                request["evaluation"] = evaluation
                if not evaluation["can_start"]:
                    request["status"] = "待办理"
                    request["note"] = "核查不通过：" + "；".join(evaluation["blockers"])
                    return False, f"开工申请 {no} 仍不满足先行开工条件：{request['note']}", {
                        "request": dict(request), "evaluation": evaluation,
                    }
                request["status"] = "已准予先行开工"
                request["decision"] = "approve_partial"
                request["decided_at"] = now_text()
                scope_clause = (
                    f"先行开工仅限 {request['segment']} 自身已经核验的范围"
                    f"（依据 {'、'.join(evaluation['basis_codes'])}），不能代替 {request['zone_key']} 整区签认"
                )
                request["scope_limit"] = scope_clause
                request["note"] = (
                    f"{note.strip()}；{scope_clause}" if note and note.strip() else scope_clause
                )
                return True, f"{request['segment']} 已准予先行开工，使用凭据 {evaluation['credential_no']}", {
                    "request": dict(request), "evaluation": evaluation,
                }
            if decision_norm in ("hold", "wait", "hold_whole_zone", "等待"):
                request["status"] = "已等待整区材料"
                request["decision"] = "hold_whole_zone"
                request["decided_at"] = now_text()
                request["note"] = note or "继续等待整区材料与整区签认"
                return True, f"开工申请 {no} 已改为等待整区材料", {"request": dict(request)}
            return False, f"未知办理决定：{decision}", None

    def list_start_requests(self, zone_key: str | None = None) -> dict[str, Any]:
        state = self.repo.load()
        requests = state["start_requests"]
        if zone_key:
            key = self.resolve_zone_key(zone_key=zone_key)
            requests = [r for r in requests if r["zone_key"] == key]
        return {"ok": True, "items": list(reversed(requests)), "total": len(requests)}


handover_service = HandoverService()
