#!/usr/bin/env python3
"""楼层交接场景端到端验收脚本（仅用标准库）。

按任务给定的操作序列驱动 HTTP 接口：
  1. 只确认 C19（B2-北夹层），B2-北 应无法领取；
  2. 确认 C17、C18，从 B2-北 领取凭据，分别登记两项出场核验；
  3. 撤回 C17，凭凭据登记补正 C20 并确认；用原凭据签认应被拦截，
     视图中 C20 待补核、C18 核验继续有效、C17 依据撤回；
  4. 西段开工核查/办理（凭 C18 先行），C20 覆盖的东段开工应被拒；
  5. 补核 C20 后签认，回执采用 C18、C20，且事后补录不改回执；
  6. 同区重复领取核对凭据数；C19/夹层与 B2-北 隔离；
  7. 附带验证通用动作接口的「登记补正」带参路径（夹层 C19 链路）。

用法：python3 -I /workspace/scripts/e2e_handover.py [BASE_URL]
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

PASS = 0
FAIL = 0
FAILURES: list[str] = []


def check(name: str, condition: bool, detail: Any = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        FAILURES.append(f"{name} :: {detail}")
        print(f"  ❌ {name} -- {detail}")


def call(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    # 查询串里的中文分区名需要百分号编码（保留 : / ? & = % 等结构字符）。
    url = BASE + urllib.parse.quote(path, safe=":/?&=%")
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def must_ok(name: str, status: int, payload: dict[str, Any]) -> dict[str, Any]:
    ok = bool(payload.get("ok"))
    check(name, status == 200 and ok, f"HTTP {status} payload={json.dumps(payload, ensure_ascii=False)[:300]}")
    return payload


def concrete_by_code() -> dict[str, dict[str, Any]]:
    _, payload = call("GET", "/api/concrete?size=200")
    return {str(r.get("登记编号")): r for r in payload.get("items", [])}


def section(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def main() -> int:
    # 健康检查
    for _ in range(20):
        try:
            status, health = call("GET", "/api/health")
            if status == 200 and health.get("ok"):
                break
        except Exception:
            pass
    else:
        print("后端未就绪：", BASE)
        return 2
    print(f"后端就绪：{BASE}")

    rows = concrete_by_code()
    c17, c18, c19 = rows["C17"], rows["C18"], rows["C19"]
    print(f"初始种子：C17(id={c17['id']}, {c17['status']}) "
          f"C18(id={c18['id']}, {c18['status']}) C19(id={c19['id']}, {c19['status']})")

    # ------------------------------------------------------------ 步骤 1
    section("步骤1：只确认 C19（B2-北夹层），尝试领取 B2-北")
    st, r = call("POST", f"/api/concrete/{c19['id']}/actions", {"action": "确认浇筑"})
    must_ok("确认 C19 浇筑", st, r)
    rows = concrete_by_code()
    check("C19 状态为已确认", rows["C19"]["status"] == "已确认", rows["C19"]["status"])
    check("C17/C18 此时仍未确认", rows["C17"]["status"] == "待确认" and rows["C18"]["status"] == "待确认")

    st, r = call("POST", "/api/handover/credentials",
                 {"zone_key": "B2-北", "claimant": "监理·林澜"})
    check("仅 C19 确认时 B2-北 领取被拒绝", st == 200 and r.get("ok") is False,
          f"status={st} resp={json.dumps(r, ensure_ascii=False)[:300]}")
    print("   拒绝原因：", r.get("message"))
    check("拒绝信息说明 B2-北 无已确认记录且夹层不计入",
          "B2-北" in str(r.get("message")) and ("夹层" in str(r.get("message")) or "暂无" in str(r.get("message"))),
          r.get("message"))

    st, zones = call("GET", "/api/handover/zones")
    zmap = {z["zone_key"]: z for z in zones.get("items", [])}
    check("分区列表包含 B2-北 与 B2-北夹层", "B2-北" in zmap and "B2-北夹层" in zmap)
    check("B2-北夹层 因 C19 已确认而可领取", zmap["B2-北夹层"]["claimable"] is True, zmap["B2-北夹层"])
    check("B2-北 仍不可领取", zmap["B2-北"]["claimable"] is False, zmap["B2-北"])

    # ------------------------------------------------------------ 步骤 2
    section("步骤2：确认 C17、C18，从 B2-北 领取并保存两项核验")
    for code in ("C17", "C18"):
        st, r = call("POST", f"/api/concrete/{rows[code]['id']}/actions", {"action": "确认浇筑"})
        must_ok(f"确认 {code} 浇筑", st, r)
    rows = concrete_by_code()
    check("C17/C18 均已确认", rows["C17"]["status"] == "已确认" and rows["C18"]["status"] == "已确认")

    st, r = call("POST", "/api/handover/credentials",
                 {"floor": "B2", "zone": "北", "claimant": "监理·林澜",
                  "process_name": "B2-北底板/墙工序交接验收"})
    must_ok("按楼层 B2 + 分区 北 领取凭据", st, r)
    cred = r["credential"]
    no = cred["no"]
    print("   凭据编号：", no, " 领取人：", cred["claimant"])
    check("凭据编号形如 HJ-B2-北-001", no.startswith("HJ-B2-北-"), no)
    check("领取结果为新建（reused=False）", r.get("reused") is False, r)
    codes = [i["code"] for i in cred["items"]]
    check("凭据清单恰好包含 C17、C18（不含 C19）", codes == ["C17", "C18"], codes)
    check("凭据状态进行中", cred["status"] == "进行中")
    check("C17 覆盖东段、C18 覆盖西段",
          {i["code"]: i["segment"] for i in cred["items"]} == {"C17": "东段", "C18": "西段"})

    st, r2 = call("POST", "/api/handover/credentials",
                  {"zone_key": "B2-北", "claimant": "监理·林澜"})
    must_ok("重复领取仍返回 ok", st, r2)
    check("重复领取复用同一凭据（reused=True）", r2.get("reused") is True and r2["credential"]["no"] == no, r2)

    st, lst = call("GET", "/api/handover/credentials?zone_key=B2-北")
    check("此时 B2-北 凭据数为 1", lst["total"] == 1 and lst["items"][0]["no"] == no, lst)

    st, r = call("POST", f"/api/handover/credentials/{no}/verifications",
                 {"code": "C17", "result": "合格", "detail": "出场检查：标高、外观、养护符合要求", "verifier": "监理·林澜"})
    must_ok("登记 C17 出场核验（合格）", st, r)
    st, r = call("POST", f"/api/handover/credentials/{no}/verifications",
                 {"code": "C18", "result": "合格", "detail": "出场检查：西段剪力墙实测无缺陷", "verifier": "监理·林澜"})
    must_ok("登记 C18 出场核验（合格）", st, r)

    st, view = call("GET", f"/api/handover/view?zone_key=B2-北")
    c = view["credential"]
    imap = {i["code"]: i for i in c["items"]}
    check("C17 核验已保存且有效", imap["C17"]["item_state"] == "已核验" and imap["C17"]["verify_usable"] is True
          and imap["C17"]["verify"]["result"] == "合格", imap["C17"])
    check("C18 核验已保存且有效", imap["C18"]["item_state"] == "已核验" and imap["C18"]["verify_usable"] is True)
    check("两项核验后整区具备签认条件（但脚本刻意不签认）", c["sign_ready"] is True, c.get("sign_ready"))

    # ------------------------------------------------------------ 步骤 3
    section("步骤3：撤回 C17 → 凭凭据登记补正 C20 → 原凭据签认被拦截")
    st, r = call("POST", f"/api/concrete/{c17['id']}/actions", {"action": "撤回记录"})
    must_ok("砼浇筑撤回 C17", st, r)
    rows = concrete_by_code()
    check("C17 状态已撤回", rows["C17"]["status"] == "已撤回", rows["C17"]["status"])

    st, view = call("GET", "/api/handover/view?zone_key=B2-北")
    imap = {i["code"]: i for i in view["credential"]["items"]}
    check("撤回后 C17 原核验立即失效（缺依据提示）",
          imap["C17"]["verify_usable"] is False and imap["C17"]["item_state"] in ("依据缺失", "依据撤回"),
          {"state": imap["C17"]["item_state"], "issue": imap["C17"].get("issue")})
    print("   视图提示：", imap["C17"].get("issue"))
    check("C18 核验不受 C17 撤回影响",
          imap["C18"]["item_state"] == "已核验" and imap["C18"]["verify_usable"] is True
          and imap["C18"]["verify"]["result"] == "合格")

    # 砼浇筑凭分区交接凭据接收被退回条目并登记补正 C20
    st, r = call("POST", "/api/handover/corrections", {
        "credential_no": no,
        "replaces_code": "C17",
        "code": "C20",
        "values": {
            "浇筑方量": "128m³",
            "配合比编号": "C35-P8",
            "养护方式": "覆膜保湿养护 14 天（补正）",
            "负责人": "砼班组·赵磊",
            "附注": "C17 撤回后的补正浇筑，覆盖原东段范围",
        },
    })
    must_ok("凭凭据登记补正 C20 并同步视图", st, r)
    c20 = r["replacement"]
    check("C20 编号与替代链路正确", c20["登记编号"] == "C20" and c20.get("替代编号") == "C17"
          and c20.get("楼层") == "B2" and c20.get("分区") == "北" and c20.get("区段") == "东段", c20)
    c20_id = c20["id"]

    # 提交 C20 并确认（对应「C20 即使已确认」）
    st, r = call("POST", f"/api/concrete/{c20_id}/actions", {"action": "提交确认"})
    must_ok("C20 提交确认", st, r)
    st, r = call("POST", f"/api/concrete/{c20_id}/actions", {"action": "确认浇筑"})
    must_ok("C20 确认浇筑", st, r)
    rows = concrete_by_code()
    check("C20 已确认", rows["C20"]["status"] == "已确认", rows.get("C20"))

    # 用原凭据尝试签认 → 应被拦截，且只待补核 C20
    st, r = call("POST", f"/api/handover/credentials/{no}/sign",
                 {"signer": "监理·林澜", "result": "同意签认整道工序"})
    check("C20 未补核时原凭据签认被拒绝", st == 200 and r.get("ok") is False,
          json.dumps(r, ensure_ascii=False)[:400])
    print("   签认拦截原因：", r.get("message"))
    check("拦截信息点名 C20 待补核", "C20" in str(r.get("message")) and "核验" in str(r.get("message")), r.get("message"))

    st, view = call("GET", f"/api/handover/view?credential_no={no}")
    c = view["credential"]
    check("刷新后工序仍在原领取人名下", c["claimant"] == "监理·林澜" and c["no"] == no, c.get("claimant"))
    imap = {i["code"]: i for i in c["items"]}
    check("清单分列：C18 已核验可用", imap["C18"]["item_state"] == "已核验" and imap["C18"]["verify_usable"] is True)
    check("清单分列：C20 待补核且无继承核验",
          imap["C20"]["item_state"] == "待补核" and imap["C20"].get("verify") is None
          and "C17" in imap["C20"].get("issue", ""), imap["C20"])
    check("C20 不能沿用 C17 的现场核验（结果不复制）",
          imap["C20"].get("verify") is None and imap["C17"].get("verify") is not None)
    check("C17 标记依据撤回、旧核验保留但不可用",
          imap["C17"]["item_state"] == "依据撤回" and imap["C17"]["verify_usable"] is False
          and imap["C17"].get("verify", {}).get("result") == "合格", imap["C17"])
    check("视图 pending_codes 恰好只有 C20", c["pending_codes"] == ["C20"], c["pending_codes"])
    check("视图 verified_codes 只有 C18", c["verified_codes"] == ["C18"], c["verified_codes"])
    check("视图 retired_codes 为 C17", c["retired_codes"] == ["C17"], c["retired_codes"])
    check("B2-北 池内不含 C19", all(p["code"] != "C19" for p in view["pool"]), [p["code"] for p in view["pool"]])

    st, lst = call("GET", "/api/handover/credentials?zone_key=B2-北")
    check("撤回+补正没有额外开放领取：凭据数仍为 1", lst["total"] == 1, lst)

    # ------------------------------------------------------------ 步骤 4
    section("步骤4：西段开工申请（C18 独立依据）与 C20 覆盖区开工对照")
    st, ev_west = call("GET", "/api/handover/start-eligibility?zone_key=B2-北&segment=西段")
    check("西段核查：可开工", ev_west.get("can_start") is True, ev_west)
    check("西段核查读取到原凭据", ev_west.get("credential_no") == no, ev_west)
    check("西段用到的依据恰为 C18", ev_west.get("basis_codes") == ["C18"], ev_west.get("basis_codes"))
    check("依据带原核验结果", ev_west["basis"][0]["verify_result"] == "合格" and ev_west["basis"][0]["verifier"] == "监理·林澜")
    print("   西段依据：", json.dumps(ev_west.get("basis"), ensure_ascii=False))

    # 先选择「继续等待整区材料」，再改判「西段先行」，两条办理路径都验证
    st, r = call("POST", "/api/handover/start-requests", {
        "zone_key": "B2-北", "segment": "西段", "process_name": "西段砌筑工序",
        "applicant": "瓦工一班", "decision": "hold", "note": "班组先上报，等待整区材料"})
    must_ok("西段申请登记为等待整区", st, r)
    req_west = r["request"]
    check("申请状态=已等待整区材料", req_west["status"] == "已等待整区材料", req_west["status"])
    st, r = call("POST", f"/api/handover/start-requests/{req_west['no']}/decide",
                 {"decision": "approve_partial", "note": "C18 依据独立有效，西段先行"})
    must_ok("改判西段先行开工", st, r)
    req_west = r["request"]
    check("西段申请状态=已准予先行开工", req_west["status"] == "已准予先行开工" and req_west["decision"] == "approve_partial", req_west)
    check("先行开工记录引用凭据与 C18",
          req_west["credential_no"] == no and r["evaluation"]["basis_codes"] == ["C18"], req_west)
    check("先行开工附带范围限制声明", "仅限" in req_west["note"] and "整区签认" in req_west["note"], req_west.get("note"))

    # C20 覆盖的东段（即 C17 原覆盖区）申请开工 → 仍办不了
    st, ev_east = call("GET", "/api/handover/start-eligibility?zone_key=B2-北&segment=东段")
    check("东段核查：不可开工", ev_east.get("can_start") is False, ev_east)
    check("东段阻塞项恰为 C20 待补核（C17 已由 C20 替代，不再重复报错）",
          ev_east.get("blockers") == ["「东段」的浇筑依据 C20 状态为「待补核」，核验尚未完成"],
          ev_east.get("blockers"))
    check("东段核查同样读到原凭据（冲突发生在同一凭据）", ev_east.get("credential_no") == no, ev_east)
    print("   东段阻塞：", ev_east.get("blockers"))

    st, r = call("POST", "/api/handover/start-requests", {
        "zone_key": "B2-北", "segment": "东段", "process_name": "东段下一道工序",
        "applicant": "土建二班", "decision": "approve_partial"})
    check("东段强行申请先行被拒（ok=False）", st == 200 and r.get("ok") is False,
          json.dumps(r, ensure_ascii=False)[:400])
    check("东段申请已落库但保持待办理", r["request"]["status"] == "待办理", r["request"]["status"])
    check("东段拒绝原因含 C20", "C20" in str(r.get("message")), r.get("message"))

    st, reqs = call("GET", "/api/handover/start-requests?zone_key=B2-北")
    check("同一分区存在两条开工办理记录（西段先行/东段待办）", reqs["total"] == 2, reqs["total"])

    # 西段先行没有代替整区签认：凭据仍进行中、sign_ready 仍为 False
    st, view = call("GET", f"/api/handover/view?credential_no={no}")
    check("西段先行后整区凭据仍未签认、C20 仍待补",
          view["credential"]["status"] == "进行中" and view["credential"]["sign_ready"] is False
          and view["credential"]["pending_codes"] == ["C20"])

    # ------------------------------------------------------------ 步骤 5
    section("步骤5：补核 C20 → 原凭据签认 → 回执采用 C18、C20 且引用固化")
    st, r = call("POST", f"/api/handover/credentials/{no}/verifications",
                 {"code": "C20", "result": "合格",
                  "detail": "监理从原工序重新核验替代记录：补浇部位、方量、配合比与试块合格",
                  "verifier": "监理·林澜"})
    must_ok("对 C20 重新补核登记", st, r)
    imap = {i["code"]: i for i in r["credential"]["items"]}
    check("C20 补核后已核验可用", imap["C20"]["item_state"] == "已核验" and imap["C20"]["verify_usable"] is True
          and imap["C20"]["verify"]["result"] == "合格", imap["C20"])
    check("C18 原核验仍在", imap["C18"]["verify"]["result"] == "合格")

    st, r = call("POST", f"/api/handover/credentials/{no}/sign",
                 {"signer": "监理·林澜", "result": "同意签认整道工序"})
    must_ok("补核后用原凭据签认成功", st, r)
    receipt = r["receipt"]
    print("   签认回执：", receipt["receipt_no"], " 采用编号：", receipt["adopted_codes"])
    check("回执号格式 QSR-", receipt["receipt_no"].startswith("QSR-"), receipt.get("receipt_no"))
    check("回执实际采用 C18 和 C20（顺序一致）", receipt["adopted_codes"] == ["C18", "C20"], receipt["adopted_codes"])
    check("回执不采用已撤回的 C17", "C17" not in receipt["adopted_codes"])
    check("回执记录 C17 撤回/替代", [x["code"] for x in receipt["retired"]] == ["C17"], receipt.get("retired"))
    adopted_map = {a["code"]: a for a in receipt["adopted"]}
    check("回执快照含 C18 原核验人与结果",
          adopted_map["C18"]["verify_result"] == "合格" and adopted_map["C18"]["verifier"] == "监理·林澜")
    check("回执快照含 C20 补核结果与替代关系",
          adopted_map["C20"]["verify_result"] == "合格" and adopted_map["C20"]["replaces"] == "C17")
    check("回执关联西段先行开工申请", req_west["no"] in receipt["partial_start_requests"],
          receipt.get("partial_start_requests"))

    st, rr = call("GET", f"/api/handover/receipts/{receipt['receipt_no']}")
    check("可按回执号查到同一回执", rr.get("ok") and rr["receipt"]["adopted_codes"] == ["C18", "C20"])
    st, rl = call("GET", "/api/handover/receipts?zone_key=B2-北")
    check("回执清单含 1 条 B2-北 回执", rl["total"] == 1 and rl["items"][0]["receipt_no"] == receipt["receipt_no"])

    # 工序验收模块留痕
    st, insp = call("GET", "/api/inspection?size=200")
    linked = [x for x in insp.get("items", []) if str(x.get("登记编号")) == receipt["receipt_no"]]
    check("工序验收模块生成已确认的签认记录并登记回执号",
          len(linked) == 1 and linked[0]["status"] == "已确认"
          and "C18、C20" in str(linked[0].get("验收结果", "")), linked)

    # 签认后核验不可改
    st, r = call("POST", f"/api/handover/credentials/{no}/verifications",
                 {"code": "C18", "result": "不合格"})
    check("已签认凭据的核验不可再改", r.get("ok") is False, r)

    # 事后再补录一条浇筑记录，不改变已签认引用
    st, r = call("POST", "/api/concrete", {"values": {
        "浇筑部位": "B2-北西段附加坎", "浇筑方量": "6m³", "配合比编号": "C30",
        "楼层": "B2", "分区": "北", "区段": "西段", "登记编号": "C21", "负责人": "砼班组·孙倩"}})
    must_ok("事后补录 C21", st, r)
    st, rr2 = call("GET", f"/api/handover/receipts/{receipt['receipt_no']}")
    check("事后补录不改变回执引用（仍为 C18、C20）",
          rr2["receipt"]["adopted_codes"] == ["C18", "C20"], rr2["receipt"]["adopted_codes"])

    # ------------------------------------------------------------ 步骤 6
    section("步骤6：同区重复领取核对凭据数；夹层隔离与通用补正动作")
    st, r = call("POST", "/api/handover/credentials", {"zone_key": "B2-北", "claimant": "监理·林澜"})
    must_ok("签认后再次领取（开启新一轮）", st, r)
    new_no = r["credential"]["no"]
    check("新一轮凭据编号为 HJ-B2-北-002", new_no == "HJ-B2-北-002" and r.get("reused") is False, new_no)
    st, r2 = call("POST", "/api/handover/credentials", {"zone_key": "B2-北"})
    check("对新进行中凭据重复领取仍复用", r2.get("reused") is True and r2["credential"]["no"] == new_no)
    st, lst = call("GET", "/api/handover/credentials?zone_key=B2-北")
    check("B2-北 累计凭据数为 2（旧轮已签认、新轮进行中）",
          lst["total"] == 2 and {i["no"]: i["status"] for i in lst["items"]} == {no: "已签认", new_no: "进行中"},
          [(i["no"], i["status"]) for i in lst["items"]])
    active = [i for i in lst["items"] if i["status"] == "进行中"]
    check("同一区同时只有一份可签认（进行中）凭据", len(active) == 1 and active[0]["no"] == new_no)

    # C19 不能进入 B2-北 的补正清单（对新凭据尝试补 C19）
    st, r = call("POST", "/api/handover/corrections", {
        "credential_no": new_no, "replaces_code": "C19", "code": "C99",
        "values": {"浇筑部位": "x", "浇筑方量": "1", "配合比编号": "C1"}})
    check("C19 不能作为 B2-北 凭据的补正条目", r.get("ok") is False and "C19" in str(r.get("message")), r)

    # B2-北夹层：C19 独立领取，且走通用 concrete 动作「登记补正」带参路径
    st, r = call("POST", "/api/handover/credentials",
                 {"zone_key": "B2-北夹层", "claimant": "监理·沈括"})
    must_ok("B2-北夹层 可凭 C19 独立领取", st, r)
    jc_no = r["credential"]["no"]
    check("夹层凭据只含 C19", [i["code"] for i in r["credential"]["items"]] == ["C19"])

    st, r = call("POST", f"/api/concrete/{c19['id']}/actions", {"action": "撤回记录"})
    must_ok("夹层撤回 C19", st, r)
    st, r = call("POST", f"/api/concrete/{c19['id']}/actions", {
        "action": "登记补正",
        "params": {
            "credential_no": jc_no,
            "code": "C19B",
            "浇筑部位": "B2-北夹层顶板补浇",
            "浇筑方量": "43m³",
            "配合比编号": "C30",
            "养护方式": "覆膜养护 7 天",
        },
    })
    must_ok("通用动作接口凭夹层凭据登记 C19B 补正", st, r)
    check("通用动作返回的补正条目为 C19B", r.get("entry", {}).get("登记编号") == "C19B", r.get("entry"))
    st, view_jc = call("GET", f"/api/handover/view?credential_no={jc_no}")
    jmap = {i["code"]: i for i in view_jc["credential"]["items"]}
    check("夹层视图同步 C19 撤回 + C19B 待补核，且全程未混入 B2-北",
          "C19" in jmap and jmap["C19"]["item_state"] == "依据撤回"
          and "C19B" in jmap and jmap["C19B"]["item_state"] == "待补核"
          and all(i["code"] in ("C19", "C19B") for i in view_jc["credential"]["items"]),
          list(jmap.keys()))

    # 最终全局凭据数核对
    st, allc = call("GET", "/api/handover/credentials")
    by_zone: dict[str, list[str]] = {}
    for item in allc["items"]:
        by_zone.setdefault(item["zone_key"], []).append(f"{item['no']}:{item['status']}")
    print("\n   全部凭据：")
    for zone_key, items in sorted(by_zone.items()):
        print(f"     - {zone_key}: {items}")

    # ------------------------------------------------------------ 汇总
    section("验收汇总")
    print(f"通过 {PASS} 项，失败 {FAIL} 项")
    if FAILURES:
        print("失败明细：")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("🎉 楼层交接场景全部断言通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
