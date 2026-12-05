#!/usr/bin/env python3
"""课程台 · 沙盘带教许可端到端演练（可重放，断言覆盖题面全部场景）。

叙事主线（对应题面）：
  L 旧签条公案：两次练习都领过同一件沙盘 SBX-07；从旧签条找到一次完成的
    模拟领用，与同作业 ASG-SBX-07 里已成功 / 仍待证的复检逐动作对照，
    回答“带教登记该认哪一次”。
  C 能力端：具名操作证明（实际教具 / 真正做完的动作 / 签认者范围 / 来源练习）；
    甲旧试用证一项动作确认转用新版、另一项进阶动作须再核；乙新版器材证明。
  P 课程台建账：家长同意、在班教师当前委托、实到名册、可上台教具；
    两门课 KC-2026-101（甲班）/ KC-2026-202（乙班）。
  D 臂一：只撤一项与进阶操作有关的练习完成证据 → 按课号核实 KC-2026-101
    真实开课、具名上手、观察者身份与撤证传播。
  E 臂二：全部经历保持成立，只收窄乙班当班导师委托；迟到局部证明 +
    唯一看教段验证换人 + 交接重叠 → 按课号核实 KC-2026-202 两次责任归因。
  F 全树验链、CLI、结论出单。
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from course_desk import cli as cd_cli
from course_desk import inspector
from course_desk.codec import read_json
from course_desk.capability import ProofRegistry, build_proof
from course_desk.course import CourseDesk
from course_desk.domain import (
    ACT_BASIC,
    ACT_ADV,
    BOUNDARY_RULES,
    COURSE_1,
    COURSE_2,
    SEG_1,
    SEG_2,
    WatchHoursExhausted,
    HandsOnDenied,
    ProofRejected,
    RegistrationRejected,
)
from course_desk.evidence import (
    LegacyArchive,
    audit_sandbox_claim,
    register_from_audit,
    submit_merged_claim,
)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime")

STEP = 0


def h1(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def h2(title: str) -> None:
    print(f"\n--- {title} ---")


def check(cond: bool, msg: str) -> None:
    global STEP
    STEP += 1
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {STEP:02d} {msg}")
    if not cond:
        raise AssertionError(msg)


def expect_denied(fn, code: str | None = None):
    """调用应被课程入口拒绝；返回异常对象。"""
    try:
        fn()
    except HandsOnDenied as e:
        if code is not None:
            check(e.code == code, f"拒绝原因码应为 {code}，实际 {e.code}（{e.message[:60]}）")
        else:
            check(True, f"调用如期被课程入口拒绝（{e.code}）")
        return e
    raise AssertionError(f"预期被拒绝（code={code}）但调用成功")


def expect_error(exc_type, fn, fragment: str | None = None):
    try:
        fn()
    except exc_type as e:
        if fragment is not None:
            check(fragment in str(e), f"错误信息应包含 {fragment!r}，实际：{str(e)[:120]}")
        else:
            check(True, f"如期抛出 {exc_type.__name__}：{str(e)[:80]}")
        return e
    raise AssertionError(f"预期抛出 {exc_type.__name__} 但调用成功")


def practice_proof(reg: ProofRegistry, *, proof_id, holder, practice_id, aids,
                   action, sandbox_aid, recheck_id, recheck_ts, signer,
                   signer_scope, ingested_at, note=""):
    proof = build_proof(
        proof_id=proof_id, holder_id=holder,
        source={"kind": "practice", "practice_id": practice_id,
                "assignment_id": "ASG-NEW-02", "slip_id": f"SLIP-{practice_id}",
                "recheck_id": recheck_id, "archive": "practice-ledger"},
        aids_used=aids,
        action_records=[{"action": action, "status": "DONE",
                         "sandbox_aid": sandbox_aid,
                         "recheck": {"recheck_id": recheck_id, "result": "PASSED",
                                     "ts": recheck_ts}}],
        signoffs=[{"mentor_id": signer, "signed_at": recheck_ts,
                   "role": "practice_action_signer", "scope": signer_scope,
                   "scope_note": "签认者范围以签认时资格台账快照为准"}],
        ingested_at=ingested_at, coverage_note=note,
    )
    return reg.register_proof(proof, at=ingested_at)


LIN_SCOPE = [
    {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
    {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
    {"aid_id": "AID-METER-1", "actions": [ACT_BASIC]},
]
ZHOU_SCOPE = [
    {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
    {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
    {"aid_id": "AID-METER-1", "actions": [ACT_BASIC]},
]

# 旧审计生成的甲证明 ID（与 evidence.register_from_audit 的命名一致）
JIA_BASIC_1 = "PROOF-JIA-BASIC-SETUP-PRAC-0711"
JIA_BASIC_2 = "PROOF-JIA-BASIC-SETUP-PRAC-0712"
JIA_ADV_2 = "PROOF-JIA-ADV-DISPATCH-PRAC-0712"


def main() -> int:
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)

    # ================================================================
    # L 旧签条公案：两次练习同一件沙盘，逐动作对照复检
    # ================================================================
    h1("L 起点旧档：两次练习都领过同一件沙盘 SBX-07")
    archive = LegacyArchive(ROOT).seed()
    check(archive.verify_manifest() == [], "旧档 SHA-256 清单完整、文件只读归档")
    check(archive.verify_chains() == [], "旧复检台账与到场台账哈希链完整")

    audit = audit_sandbox_claim(archive)
    reqs = audit["completed_requisitions"]
    check(len(reqs) == 2, "旧签条中找到两次完成的模拟领用（SLIP-SBX07-JIA-1/2）")
    check({r["slip_id"] for r in reqs} == {"SLIP-SBX07-JIA-1", "SLIP-SBX07-JIA-2"},
          "两张旧签条均在案")
    check(all(r["practice_id"] in ("PRAC-0711", "PRAC-0712") for r in reqs),
          "两次领用分别来自 PRAC-0711 / PRAC-0712，来源可追")
    check(audit["anchor_slip_id"] == "SLIP-SBX07-JIA-1",
          "从旧签条选定最早一次完成的模拟领用为对照锚点 SLIP-SBX07-JIA-1")

    rc = {(r["practice_id"], r["action"]): r for r in archive.rechecks()}
    check(rc[("PRAC-0711", ACT_ADV)]["result"] == "PENDING_PROOF"
          and rc[("PRAC-0711", ACT_ADV)]["recheck_id"] == "RC-0711-ADV",
          "同作业里仍待证的复检：RC-0711-ADV（PRAC-0711 进阶）PENDING_PROOF")
    for key in [("PRAC-0711", ACT_BASIC), ("PRAC-0712", ACT_BASIC),
                ("PRAC-0712", ACT_ADV)]:
        check(rc[key]["result"] == "PASSED", f"同作业已成功复检 {key[0]}/{key[1]} = PASSED")
    att = audit["attendance_mentions"]
    check(len(att) == 2 and all(a["person_id"] == "M-LIN" for a in att),
          "到场记录显示林岚两次练习均在场——但到场不是动作达成证据")

    adv_rec = next(x for x in audit["recognition"] if x["action"] == ACT_ADV)
    basic_rec = next(x for x in audit["recognition"] if x["action"] == ACT_BASIC)
    check(adv_rec["recognized_practice_ids"] == ["PRAC-0712"]
          and adv_rec["decision"] == "RECOGNIZE_PRAC_0712_ONLY",
          "带教登记认源结论（进阶）：只认 PRAC-0712，PRAC-0711 待证不认")
    check(basic_rec["recognized_practice_ids"] == ["PRAC-0711", "PRAC-0712"],
          "带教登记认源结论（基础）：两次复检均成功，两次都可追")
    check("PRAC-0712" in audit["answer"] and "待证" in audit["answer"],
          "审计结论明确回答“该认哪一次”：逐动作认源而非笼统认一次")
    print("\n审计结论：\n  " + audit["answer"])

    # 能力端登记：按审计结果落具名证明 + 待证主张
    reg = ProofRegistry(ROOT)
    reg_record = register_from_audit(reg, archive, audit)
    check(reg_record["registration_id"] == "REG-SBX07", "带教登记 REG-SBX07 已建")
    check(set(reg_record["created_proofs"]) == {JIA_BASIC_1, JIA_BASIC_2, JIA_ADV_2},
          "只对复检成功的三个（练习×动作）组合出具名证明")
    check(reg_record["pending_claims"] == ["PENDING-JIA-ADV-DISPATCH-PRAC-0711"],
          "PRAC-0711 进阶待证项落 PENDING 主张，不生成完成证明")
    check(reg.integrity_problems() == [], "能力端登记哈希链与证明摘要完整")

    # 反面：把两次练习合并成一条“全动作达成”登记 -> 拒
    merged = {
        "registration_id": "REG-MERGED-BAD", "holder_id": "S-JIA",
        "aid_id": "AID-SBX-07", "assignment_id": "ASG-SBX-07",
        "practices": ["PRAC-0711", "PRAC-0712"],
        "actions": [ACT_BASIC, ACT_ADV],
        "basis_slip_ids": ["SLIP-SBX07-JIA-1", "SLIP-SBX07-JIA-2"],
        "basis_attendance": ["ATT-0711-LIN", "ATT-0712-LIN"],
    }
    expect_error(RegistrationRejected,
                 lambda: submit_merged_claim(reg, archive, merged),
                 fragment="RC-0711-ADV")
    check(not os.path.exists(os.path.join(reg.registrations_dir, "REG-MERGED-BAD.json")),
          "被拒的合并登记不落档")

    # 反面：签认者范围不覆盖的证明 -> 拒
    bad_scope = build_proof(
        proof_id="PROOF-FORGE-SCOPE", holder_id="S-JIA",
        source={"kind": "practice", "practice_id": "PRAC-X"},
        aids_used=["AID-SBX-07"],
        action_records=[{"action": ACT_ADV, "status": "DONE", "sandbox_aid": "AID-SBX-07",
                         "recheck": {"recheck_id": "RC-X", "result": "PASSED"}}],
        signoffs=[{"mentor_id": "M-CHEN",
                   "scope": [{"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC]}]}])
    expect_error(ProofRejected, lambda: reg.register_proof(bad_scope), fragment="签认范围")

    # 反面：来源练习不可追 -> 拒
    bad_source = build_proof(
        proof_id="PROOF-NO-SOURCE", holder_id="S-JIA",
        source={"kind": "practice"},  # 缺 practice_id
        aids_used=["AID-SBX-07"],
        action_records=[{"action": ACT_BASIC, "status": "DONE", "sandbox_aid": "AID-SBX-07",
                         "recheck": {"recheck_id": "RC-Y", "result": "PASSED"}}],
        signoffs=[{"mentor_id": "M-LIN",
                   "scope": [{"aid_id": "AID-SBX-07", "actions": [ACT_BASIC]}]}])
    expect_error(ProofRejected, lambda: reg.register_proof(bad_source), fragment="practice_id")

    # ================================================================
    # C 能力端：甲的转用/续签；乙、戊、己的新版器材证明
    # ================================================================
    h1("C 能力端：具名操作证明、转用确认与续签资格")
    xfer = reg.confirm_transfer(
        transfer_id="XFER-JIA-BASIC-N2", holder_id="S-JIA",
        cert_id="CERT-OLD-TRIAL-JIA", action=ACT_BASIC,
        from_aid="AID-SBX-07", to_aid="AID-SBX-N2", confirmed_by="CAP-BOARD",
        mapping_note="旧式试用合格证的‘沙盘布设与校准’与新版沙盘动作等价，逐动作确认转用",
        valid_until="2027-06-01T00:00:00+08:00", at="2026-12-01T10:00:00+08:00")
    check(xfer["status"] == "CONFIRMED" and xfer["action"] == ACT_BASIC,
          "甲的基础动作经能力委员会确认可转用新版沙盘（XFER-JIA-BASIC-N2）")
    expect_error(ProofRejected, lambda: reg.confirm_transfer(
        transfer_id="XFER-JIA-ADV-BAD", holder_id="S-JIA",
        cert_id="CERT-OLD-TRIAL-JIA", action=ACT_ADV,
        from_aid="AID-SBX-07", to_aid="AID-SBX-N2", confirmed_by="CAP-BOARD",
        mapping_note="试图把进阶动作也转用", valid_until="2027-06-01T00:00:00+08:00",
        at="2026-12-01T10:02:00+08:00"), fragment="不能办理转用")

    qual = reg.renew_qualification(
        qualification_id="QUAL-JIA-BASIC-N2", holder_id="S-JIA", action=ACT_BASIC,
        via_transfer_id="XFER-JIA-BASIC-N2", new_aid="AID-SBX-N2",
        valid_until="2027-06-01T00:00:00+08:00", at="2026-12-01T10:05:00+08:00")
    check(qual["status"] == "ACTIVE" and qual["version"] == "new",
          "转用同时续签出新版本资格 QUAL-JIA-BASIC-N2，旧合格证留史不删")

    eb = reg.eligibility("S-JIA", ACT_BASIC, "AID-SBX-N2")
    check(eb["cleared"] and any(b["kind"] == "transfer_renewal" for b in eb["basis"]),
          "甲在新版沙盘上的基础动作资格经‘旧证明+转用+续签’成立")
    ea = reg.eligibility("S-JIA", ACT_ADV, "AID-SBX-N2")
    check(not ea["cleared"] and any("不可转用" in r or "再核" in r for r in ea["reasons"]),
          "甲的进阶动作不可转用，新版资格不成立，须再核")

    # 戊（甲班另一上手学员）：新版器材两项动作的完整具名证明
    practice_proof(
        reg, proof_id="PROOF-WU-NEW", holder="S-WU", practice_id="PRAC-WU-NEW-1",
        aids=["AID-SBX-N2", "AID-METER-1", "AID-CARDS-3"], action=ACT_BASIC,
        sandbox_aid="AID-SBX-N2", recheck_id="RC-WU-BASIC-OK",
        recheck_ts="2026-11-25T10:20:00+08:00", signer="M-ZHOU", signer_scope=ZHOU_SCOPE,
        ingested_at="2026-11-25T18:00:00+08:00",
        note="戊新版练习基础动作证明（进阶另出 PROOF-WU-ADV-NEW）")
    # 同一证明含两个动作 -> 再补登进阶动作记录到同一证明不合适（已登记不可改），
    # 因此进阶单独出一份证明。
    practice_proof(
        reg, proof_id="PROOF-WU-ADV-NEW", holder="S-WU", practice_id="PRAC-WU-NEW-1",
        aids=["AID-SBX-N2", "AID-CARDS-3"], action=ACT_ADV,
        sandbox_aid="AID-SBX-N2", recheck_id="RC-WU-ADV-OK",
        recheck_ts="2026-11-25T11:30:00+08:00", signer="M-ZHOU", signer_scope=ZHOU_SCOPE,
        ingested_at="2026-11-25T18:05:00+08:00")
    check(reg.eligibility("S-WU", ACT_BASIC, "AID-SBX-N2")["cleared"]
          and reg.eligibility("S-WU", ACT_ADV, "AID-SBX-N2")["cleared"],
          "戊持新版器材两项动作的有效具名证明")

    # 己（乙班上手学员）
    practice_proof(
        reg, proof_id="PROOF-JI-NEW", holder="S-JI", practice_id="PRAC-JI-NEW-1",
        aids=["AID-SBX-N2", "AID-CARDS-3"], action=ACT_ADV,
        sandbox_aid="AID-SBX-N2", recheck_id="RC-JI-ADV-OK",
        recheck_ts="2026-11-26T11:00:00+08:00", signer="M-LIN", signer_scope=LIN_SCOPE,
        ingested_at="2026-11-26T17:00:00+08:00")
    practice_proof(
        reg, proof_id="PROOF-JI-BASIC-NEW", holder="S-JI", practice_id="PRAC-JI-NEW-1",
        aids=["AID-SBX-N2"], action=ACT_BASIC, sandbox_aid="AID-SBX-N2",
        recheck_id="RC-JI-BASIC-OK", recheck_ts="2026-11-26T10:20:00+08:00",
        signer="M-LIN", signer_scope=LIN_SCOPE, ingested_at="2026-11-26T17:05:00+08:00")
    check(reg.eligibility("S-JI", ACT_ADV, "AID-SBX-N2")["cleared"],
          "己的新版进阶证明有效（乙班后段可上手）")

    # 乙：新版器材基础证明先行；进阶局部证明迟到（E 段才入库）
    practice_proof(
        reg, proof_id="PROOF-YI-BASIC", holder="S-YI", practice_id="PRAC-YI-NEW-1",
        aids=["AID-SBX-N2", "AID-METER-1"], action=ACT_BASIC,
        sandbox_aid="AID-SBX-N2", recheck_id="RC-YI-BASIC-OK",
        recheck_ts="2026-11-24T10:30:00+08:00", signer="M-LIN", signer_scope=LIN_SCOPE,
        ingested_at="2026-11-24T18:00:00+08:00",
        note="乙用新版器材练过；原导师林岚签认")
    check(reg.eligibility("S-YI", ACT_BASIC, "AID-SBX-N2")["cleared"],
          "乙的基础动作新版证明有效")
    check(not reg.eligibility("S-YI", ACT_ADV, "AID-SBX-N2")["cleared"],
          "乙的进阶局部证明尚未到馆：开课快照前进阶资格不成立")
    check(reg.integrity_problems() == [] and len(reg.revocation_events()) == 0,
          "能力端全链完整，此刻撤证事件数为 0")

    # ================================================================
    # P 课程台建账：两门课的同意/名册/教具/委托
    # ================================================================
    h1("P 课程台建账：家长同意 · 当前委托 · 实到名册 · 可上台教具")
    desk = CourseDesk(ROOT)
    desk.seed_domain_course(COURSE_1)
    desk.seed_domain_course(COURSE_2)
    check(desk.get_course(COURSE_1)["status"] == "SEEDED"
          and desk.get_course(COURSE_2)["status"] == "SEEDED",
          "两门课 KC-2026-101 / KC-2026-202 已在课程台建档")

    aids_reg = read_json(os.path.join(ROOT, "course", "aids_registry.json"))["aids"]
    check(aids_reg["AID-SBX-BROKEN"]["stage_ready"] is False,
          "教具台账保留‘送检中不可上台’的沙盘 N3（stage_ready=false）")
    c1 = desk.get_course(COURSE_1)
    check(set(c1["staged_aids"]) == {"AID-SBX-N2", "AID-METER-1", "AID-CARDS-3"}
          and "AID-SBX-07" not in c1["staged_aids"],
          "KC-2026-101 上台教具为新版 N2+校准仪+卡组；旧沙盘 SBX-07 只在旧档")
    c2 = desk.get_course(COURSE_2)
    check(set(c2["staged_aids"]) == {"AID-SBX-N2", "AID-CARDS-3"},
          "KC-2026-202 上台教具与乙的新版练习器材一致（N2+卡组）")

    r1 = {e["student_id"]: e for e in desk.roster(COURSE_1)}
    check(r1["S-JIA"]["role_planned"] == "PRACTITIONER" and r1["S-WU"]["role_planned"] == "PRACTITIONER"
          and r1["S-BING"]["role_planned"] == "OBSERVER"
          and all(e["attended"] for e in r1.values()),
          "KC-2026-101 实到名册：甲/戊为上手学员，丙为观察者，全部签到")
    r2 = {e["student_id"]: e for e in desk.roster(COURSE_2)}
    check(r2["S-YI"]["role_planned"] == "PRACTITIONER" and r2["S-JI"]["role_planned"] == "PRACTITIONER"
          and r2["S-GENG"]["role_planned"] == "OBSERVER"
          and all(e["attended"] for e in r2.values()),
          "KC-2026-202 实到名册：乙/己为上手学员，庚为观察者，全部签到")

    cons1 = desk.consents(COURSE_1)
    check(set(cons1["S-JIA"]["granted_actions"]) == {ACT_BASIC, ACT_ADV}
          and cons1["S-BING"]["granted_actions"] == [],
          "家长同意按操作内容登记：甲同意两项；丙家长仅同意旁听（操作范围为空）")
    cons2 = desk.consents(COURSE_2)
    check(set(cons2["S-YI"]["granted_actions"]) == {ACT_BASIC, ACT_ADV}
          and cons2["S-GENG"]["granted_actions"] == [],
          "乙的家长同意覆盖两项操作；庚仅旁听")

    d1 = {d["delegation_id"]: d for d in desk._delegations_for(COURSE_1)}
    check(d1["DELEG-101-CHEN-S1"]["mentor_id"] == "M-CHEN"
          and d1["DELEG-101-CHEN-S1"]["segments"] == [SEG_1]
          and d1["DELEG-101-ZHOU-S2"]["mentor_id"] == "M-ZHOU"
          and d1["DELEG-101-ZHOU-S2"]["segments"] == [SEG_2],
          "KC-2026-101 委托按课段签发：陈砚首段（仅基础范围）、周衡后段（含进阶）")
    d2 = {d["delegation_id"]: d for d in desk._delegations_for(COURSE_2)}
    check(d2["DELEG-202-LIN"]["mentor_id"] == "M-LIN"
          and d2["DELEG-202-LIN"]["segments"] == [SEG_1, SEG_2],
          "KC-2026-202 初始委托：原导师林岚覆盖首后两段")
    check(desk.verify_deleg_chain() == [], "委托事件哈希链完整")

    pre = inspector.verify_runtime(ROOT)
    check(pre["sound"], f"建账后整树验链通过（{pre['problems']}）")

    # ================================================================
    # D 臂一：只撤一项进阶练习完成证据 → 核实 KC-2026-101 真实开课
    # ================================================================
    h1("D 臂一 · KC-2026-101：只撤一项与进阶操作有关的练习完成证据")
    rev = reg.revoke_proof(
        JIA_ADV_2,
        reason="题设分支：仅撤销甲这项进阶操作（PRAC-0712）的练习完成证据",
        operator="COURSE-AUDIT", at="2026-12-06T18:00:00+08:00")
    check(rev["revoked"] is True, f"撤证墓碑已追加：{JIA_ADV_2}")
    rev_events = reg.revocation_events()
    check(len(rev_events) == 1 and rev_events[0]["proof_id"] == JIA_ADV_2,
          "全树撤证事件恰好 1 条——‘只撤一项’可在链上计数核对")
    jia_valid = {p["proof_id"] for p in reg.valid_proofs("S-JIA")}
    check(jia_valid == {JIA_BASIC_1, JIA_BASIC_2},
          "甲的两份基础动作证明仍然有效，被撤的只有进阶那一项")
    ea2 = reg.eligibility("S-JIA", ACT_ADV, "AID-SBX-N2")
    check(not ea2["cleared"] and any("已撤" in r for r in ea2["reasons"]),
          "撤证后甲的进阶资格投影实时失效，原因链指向被撤证明")
    check(reg.integrity_problems() == [], "撤证为追加事件，能力链仍可验")

    permit1 = desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)
    check(permit1["status"] == "ISSUED" and permit1["permit_id"] == "PERMIT-KC-2026-101",
          "KC-2026-101 四道闸门通过，办出真实开课许可")
    sr1 = permit1["segment_responsibility"]
    check(sr1[SEG_1]["actions"][ACT_BASIC] ==
          {"mentor_id": "M-CHEN", "delegation_id": "DELEG-101-CHEN-S1"},
          "许可写明首段基础动作实际担责导师：陈砚（DELEG-101-CHEN-S1）")
    check(sr1[SEG_2]["actions"][ACT_ADV] ==
          {"mentor_id": "M-ZHOU", "delegation_id": "DELEG-101-ZHOU-S2"},
          "许可写明后段进阶动作实际担责导师：周衡（DELEG-101-ZHOU-S2）")
    cl1 = permit1["student_clearance"]
    check(cl1["S-JIA"]["actions"][ACT_BASIC]["cleared"] is True
          and cl1["S-JIA"]["actions"][ACT_ADV]["cleared"] is False,
          "许可资格快照：甲基础经转用成立、进阶因撤证+不可转用不成立")
    check(any("已撤" in r for r in cl1["S-JIA"]["actions"][ACT_ADV]["reasons"]),
          "许可快照保留甲进阶被撤证的原因")
    check(cl1["S-WU"]["actions"][ACT_ADV]["cleared"] is True
          and cl1["S-BING"]["role"] == "OBSERVER",
          "戊两项资格齐备；丙在许可中即为观察者身份")

    desk.start_segment(COURSE_1, SEG_1, "2026-12-07T09:00:00+08:00")

    # 观察者走课程入口 -> 拒绝且身份不变
    expect_denied(lambda: desk.register_hands_on(
        COURSE_1, "S-BING", SEG_1, ACT_BASIC, ["AID-SBX-N2"],
        "2026-12-07T09:05:00+08:00", responsible_mentor_id="M-CHEN", registry=reg),
        code="OBSERVER_IDENTITY")
    check(desk.roster(COURSE_1)[2]["role_planned"] == "OBSERVER",
          "观察者丙的名册本来身份未被改写")

    ho_jia_basic = desk.register_hands_on(
        COURSE_1, "S-JIA", SEG_1, ACT_BASIC, ["AID-SBX-N2", "AID-METER-1"],
        "2026-12-07T09:20:00+08:00", responsible_mentor_id="M-CHEN", registry=reg,
        cited_proof_ids=[JIA_BASIC_2],
        note="甲凭转用资格在新版沙盘上真实完成布设校准，课程入口具名登记")
    check(ho_jia_basic["status"] == "REGISTERED"
          and ho_jia_basic["responsible_mentor_id"] == "M-CHEN"
          and ho_jia_basic["responsible_delegation_id"] == "DELEG-101-CHEN-S1",
          "甲的具名上手办成：首段、陈砚担责、委托号可追")
    check(ho_jia_basic["source_practice_ids"] == ["PRAC-0712"],
          "甲这次上手的经历来源追溯到 PRAC-0712（不是含糊的‘两次练习’）")
    check(any(b["kind"] == "transfer_renewal" for b in (ho_jia_basic["eligibility_basis"] or [])),
          "甲的上手资格依据含转用续签链（XFER-JIA-BASIC-N2 + QUAL-JIA-BASIC-N2）")

    ho_wu_basic = desk.register_hands_on(
        COURSE_1, "S-WU", SEG_1, ACT_BASIC, ["AID-SBX-N2", "AID-METER-1"],
        "2026-12-07T09:40:00+08:00", responsible_mentor_id="M-CHEN", registry=reg,
        cited_proof_ids=["PROOF-WU-NEW"])
    check(ho_wu_basic["record_id"].startswith("HO-101-") and ho_wu_basic["responsible_mentor_id"] == "M-CHEN",
          "戊首段基础动作具名上手（陈砚）")

    desk.close_segment(COURSE_1, SEG_1, "2026-12-07T10:30:00+08:00")
    desk.handover(COURSE_1, "M-CHEN", "M-ZHOU", "2026-12-07T10:30:00+08:00",
                  transferred_segments=[SEG_2],
                  open_items=[{"student": "S-JIA", "action": ACT_ADV, "status": "blocked-revoked"}],
                  note="KC-101 常规段间轮换：陈砚委托到期，周衡新委托接后段")
    desk.start_segment(COURSE_1, SEG_2, "2026-12-07T10:45:00+08:00")

    ho_wu_adv = desk.register_hands_on(
        COURSE_1, "S-WU", SEG_2, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-07T11:00:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
        cited_proof_ids=["PROOF-WU-ADV-NEW"])
    check(ho_wu_adv["responsible_mentor_id"] == "M-ZHOU"
          and ho_wu_adv["aids_used"] == ["AID-SBX-N2", "AID-CARDS-3"],
          "戊后段进阶动作具名上手：周衡担责，实际使用新版沙盘+卡组")

    # 甲在后段申请进阶上手：撤证臂的直接后果
    denied_jia_adv = expect_denied(lambda: desk.register_hands_on(
        COURSE_1, "S-JIA", SEG_2, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-07T11:20:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
        cited_proof_ids=[JIA_ADV_2]), code="ELIGIBILITY_DENIED")
    check(JIA_ADV_2 in denied_jia_adv.message or "已撤" in denied_jia_adv.message,
          "甲进阶上手被课程入口拦截，原因直指被撤证据")
    jia_adv_records = [r for r in desk.list_hands_on(COURSE_1)
                       if r["student_id"] == "S-JIA" and r["action"] == ACT_ADV]
    check(jia_adv_records == [], "甲没有任何进阶具名上手记录（尝试只留拒绝事件）")

    desk.complete_course(COURSE_1, "2026-12-07T12:15:00+08:00")
    report1 = inspector.course_result(ROOT, COURSE_1)
    check(report1["status"] == "COMPLETED" and report1["permit_status"] == "ISSUED"
          and report1["chain_problems"] == [],
          "按课号 KC-2026-101 核实：普通实课走成（许可→两段→结课），事件链完整")
    identity1 = {r["student_id"]: r for r in report1["final_roster"]}
    check(identity1["S-JIA"]["final_identity"] == "PRACTITIONER"
          and identity1["S-JIA"]["hands_on_actions"] == [ACT_BASIC],
          "KC-2026-101 登记结果：甲确实上手的只有转用成立的基础动作（部分上手仍为学员，不冒进阶）")
    check(identity1["S-WU"]["final_identity"] == "PRACTITIONER"
          and set(identity1["S-WU"]["hands_on_actions"]) == {ACT_BASIC, ACT_ADV},
          "KC-2026-101：戊两项动作均确实上手")
    check(identity1["S-BING"]["final_identity"] == "OBSERVER"
          and identity1["S-BING"]["hands_on_records"] == [],
          "KC-2026-101：未上手的观察者丙保持 OBSERVER 本来身份")
    resp_records = {(r["student_id"], r["action"]): r["responsible_mentor_id"]
                    for r in report1["hands_on"]}
    check(resp_records[("S-JIA", ACT_BASIC)] == "M-CHEN"
          and resp_records[("S-WU", ACT_ADV)] == "M-ZHOU",
          "KC-2026-101 实际担责导师按段落名：基础陈砚、进阶周衡")
    deny_codes_1 = {d["code"] for d in report1["denials"]}
    check({"OBSERVER_IDENTITY", "ELIGIBILITY_DENIED"} <= deny_codes_1,
          "KC-2026-101 拒绝台账含观察者拦截与撤证资格拦截")
    cited_revoked = [r["record_id"] for r in report1["hands_on"]
                     if JIA_ADV_2 in (r["basis_proof_ids"] or [])]
    check(cited_revoked == [], "没有任何 KC-2026-101 具名上手记录引用被撤的进阶证据")

    # ================================================================
    # E 臂二：经历全部成立，收窄乙班当班委托；迟到局部证明 + 看教换人
    # ================================================================
    h1("E 臂二 · KC-2026-202：全部经历保持成立，仅收窄当班导师委托")
    narrow = desk.narrow_delegation(
        "DELEG-202-LIN", [SEG_1],
        reason="原导师林岚临时退课：全程委托收窄至首段看教段，后段交由换人导师",
        at="2026-12-08T08:10:00+08:00")
    check(narrow["status"] == "NARROWED" and narrow["segments"] == [SEG_1]
          and narrow["narrowing"]["from_segments"] == [SEG_1, SEG_2],
          "DELEG-202-LIN 收窄到首段；原两段范围在收窄记录与哈希链中可追")
    desk.add_delegation({
        "delegation_id": "DELEG-202-ZHOU-S2", "course_id": COURSE_2,
        "mentor_id": "M-ZHOU", "segments": [SEG_2],
        "action_scope": [ACT_BASIC, ACT_ADV], "aid_scope": ["AID-SBX-N2", "AID-CARDS-3"],
        "valid_from": "2026-12-08T10:45:00+08:00", "valid_to": "2026-12-08T12:15:00+08:00",
        "kind": "replacement",
        "note": "林岚退课后的换人导师：首段以看教工时复验，段边界正式接后段",
    })
    watch_assign = desk.assign_watch(
        COURSE_2, SEG_1, "M-ZHOU", hours=1.0,
        purpose="唯一看教段：复验乙迟到的进阶局部证明 + 完成换人交接",
        assignment_id="WATCH-202-ZHOU", at="2026-12-08T08:20:00+08:00")
    check(watch_assign["hours"] == 1.0, "本班唯一一段看教工时（1 段=1 工时）登记给周衡")

    r_s1 = desk.resolve_mentor(COURSE_2, SEG_1, ACT_ADV, "AID-SBX-N2",
                                "2026-12-08T08:58:00+08:00")
    r_s2 = desk.resolve_mentor(COURSE_2, SEG_2, ACT_ADV, "AID-SBX-N2",
                                "2026-12-08T11:00:00+08:00")
    check(r_s1["mentor_id"] == "M-LIN" and r_s1["delegation_id"] == "DELEG-202-LIN",
          "收窄后首段担责仍为林岚（委托仅收到首段，不是一刀切撤销）")
    check(r_s2["mentor_id"] == "M-ZHOU" and r_s2["delegation_id"] == "DELEG-202-ZHOU-S2",
          "后段担责为换人导师周衡")
    expect_denied(lambda: desk.resolve_mentor(
        COURSE_2, SEG_2, ACT_ADV, "AID-SBX-N2", "2026-12-08T11:00:00+08:00",
        preferred_mentor_id="M-LIN"), code="DELEGATION_NOT_CURRENT")

    permit2 = desk.issue_permit(COURSE_2, at="2026-12-08T08:58:00+08:00", registry=reg)
    check(permit2["status"] == "ISSUED" and permit2["permit_id"] == "PERMIT-KC-2026-202",
          "KC-2026-202 在委托收窄+换人后仍办出真实开课许可")
    sr2 = permit2["segment_responsibility"]
    check(sr2[SEG_1]["actions"][ACT_ADV]["mentor_id"] == "M-LIN"
          and sr2[SEG_2]["actions"][ACT_ADV]["mentor_id"] == "M-ZHOU",
          "许可按课号写明两段不同担责导师（交接责任边界）")
    cl2 = permit2["student_clearance"]
    check(cl2["S-YI"]["actions"][ACT_BASIC]["cleared"] is True
          and cl2["S-YI"]["actions"][ACT_ADV]["cleared"] is False,
          "许可快照时刻：乙基础已证、进阶局部证明尚未到馆（快照不臆测）")
    check(cl2["S-JI"]["actions"][ACT_ADV]["cleared"] is True
          and cl2["S-GENG"]["role"] == "OBSERVER",
          "己资格齐备；庚为观察者")

    desk.start_segment(COURSE_2, SEG_1, "2026-12-08T09:00:00+08:00")
    ho_yi_basic = desk.register_hands_on(
        COURSE_2, "S-YI", SEG_1, ACT_BASIC, ["AID-SBX-N2"],
        "2026-12-08T09:35:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
        cited_proof_ids=["PROOF-YI-BASIC"])
    check(ho_yi_basic["responsible_mentor_id"] == "M-LIN"
          and ho_yi_basic["source_practice_ids"] == ["PRAC-YI-NEW-1"],
          "乙首段基础具名上手：林岚担责，来源追至新版练习 PRAC-YI-NEW-1")
    ho_ji_basic = desk.register_hands_on(
        COURSE_2, "S-JI", SEG_1, ACT_BASIC, ["AID-SBX-N2"],
        "2026-12-08T09:50:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
        cited_proof_ids=["PROOF-JI-BASIC-NEW"])
    check(ho_ji_basic["responsible_mentor_id"] == "M-LIN", "己首段基础具名上手（林岚）")

    # 迟到的局部动作证明：10:31（名义段末 10:30 之后、正式交接 10:45 之前的重叠窗）到馆
    late_adv = practice_proof(
        reg, proof_id="PROOF-YI-ADV-LATE", holder="S-YI", practice_id="PRAC-YI-NEW-1",
        aids=["AID-SBX-N2", "AID-CARDS-3"], action=ACT_ADV,
        sandbox_aid="AID-SBX-N2", recheck_id="RC-YI-ADV-OK",
        recheck_ts="2026-11-24T11:40:00+08:00", signer="M-LIN", signer_scope=LIN_SCOPE,
        ingested_at="2026-12-08T10:31:00+08:00",
        note="迟到的单动作（局部）具名证明：练习时进阶确已做完并复检成功，证明文书晚到")
    check(late_adv["proof_id"] == "PROOF-YI-ADV-LATE"
          and reg.eligibility("S-YI", ACT_ADV, "AID-SBX-N2")["cleared"],
          "迟到局部证明入库后乙的进阶资格成立，来源仍追 PRAC-YI-NEW-1")

    # 重叠窗里让换人导师周衡直接当首段担责人 -> 委托范围拒绝
    expect_denied(lambda: desk.register_hands_on(
        COURSE_2, "S-YI", SEG_1, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T10:33:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
        cited_proof_ids=["PROOF-YI-ADV-LATE"]), code="DELEGATION_NOT_CURRENT")

    # 迟到证明无看教复验 -> 课程入口拒绝
    expect_denied(lambda: desk.register_hands_on(
        COURSE_2, "S-YI", SEG_1, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T10:32:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
        cited_proof_ids=["PROOF-YI-ADV-LATE"]), code="WATCH_REQUIRED_FOR_LATE_PROOF")

    # 唯一看教工时：周衡看教复验乙的进阶动作（重叠窗内），工时一次性用尽
    wv = desk.verify_watch(
        COURSE_2, SEG_1, "M-ZHOU", "S-YI", ACT_ADV,
        at="2026-12-08T10:33:00+08:00", hours=1.0,
        note="交接重叠：换人导师在唯一看教段亲眼复验乙的迟到进阶动作并完成交接对接")
    wstate = desk.watch_state(COURSE_2)["segments"][SEG_1]
    check(wv["wv_id"].startswith("WV-202-") and wstate["consumed_hours"] == 1.0
          and wstate["allocated_hours"] == 1.0,
          "周衡完成看教复验并占用唯一 1 工时（验证+换人同段完成）")
    expect_error(WatchHoursExhausted, lambda: desk.verify_watch(
        COURSE_2, SEG_1, "M-ZHOU", "S-JI", ACT_ADV,
        at="2026-12-08T10:34:00+08:00", hours=1.0))

    # 复验通过后，乙在首段重叠窗内的进阶“看教上手”才经课程入口办成
    ho_yi_adv_s1 = desk.register_hands_on(
        COURSE_2, "S-YI", SEG_1, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T10:38:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
        cited_proof_ids=["PROOF-YI-ADV-LATE"], watch_verification_id=wv["wv_id"],
        note="迟到证明经看教复验后的首段具名上手（责任仍归首段当班林岚）")
    check(ho_yi_adv_s1["responsible_mentor_id"] == "M-LIN"
          and ho_yi_adv_s1["verifying_mentor_id"] == "M-ZHOU"
          and ho_yi_adv_s1["watch_verification_id"] == wv["wv_id"]
          and ho_yi_adv_s1["late_proof_handled"] is True,
          "乙首段进阶上手办成：林岚担责、周衡看教复验署名，迟到证明边界闭环")

    # 段边界正式交接：重叠窗结束，后段归周衡
    handover2 = desk.handover(
        COURSE_2, "M-LIN", "M-ZHOU", "2026-12-08T10:45:00+08:00",
        transferred_segments=[SEG_2],
        open_items=[{"student": "S-YI", "action": ACT_ADV,
                     "record": ho_yi_adv_s1["record_id"], "watch": wv["wv_id"]}],
        note="交接重叠以 HANDOVER 事件收口：首段（含重叠窗动作）归林岚，后段归周衡")
    desk.close_segment(COURSE_2, SEG_1, "2026-12-08T10:45:00+08:00")
    desk.start_segment(COURSE_2, SEG_2, "2026-12-08T10:45:00+08:00")
    check(handover2["handover_id"] == "HANDOVER-202", "KC-2026-202 交接记录 HANDOVER-202 落档")

    # 交接后林岚再签后段动作 -> 委托边界拒绝
    expect_denied(lambda: desk.register_hands_on(
        COURSE_2, "S-JI", SEG_2, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T11:00:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
        cited_proof_ids=["PROOF-JI-NEW"]), code="DELEGATION_NOT_CURRENT")

    ho_ji_adv = desk.register_hands_on(
        COURSE_2, "S-JI", SEG_2, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T11:05:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
        cited_proof_ids=["PROOF-JI-NEW"])
    check(ho_ji_adv["responsible_mentor_id"] == "M-ZHOU",
          "己后段进阶具名上手：交接后由周衡担责")

    # 乙首段之后接不同导师：后段进阶正式实做，责任导师变为周衡
    ho_yi_adv_s2 = desk.register_hands_on(
        COURSE_2, "S-YI", SEG_2, ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
        "2026-12-08T11:25:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
        cited_proof_ids=["PROOF-YI-ADV-LATE"], watch_verification_id=wv["wv_id"],
        note="乙首段之后接周衡，在后段完成进阶正式实做")
    check(ho_yi_adv_s2["responsible_mentor_id"] == "M-ZHOU"
          and ho_yi_adv_s1["responsible_mentor_id"] == "M-LIN",
          "乙同一进阶动作两段具名上手、责任导师随段切换（林岚→周衡），无重叠双担")

    # 观察者庚
    expect_denied(lambda: desk.register_hands_on(
        COURSE_2, "S-GENG", SEG_2, ACT_BASIC, ["AID-SBX-N2"],
        "2026-12-08T11:30:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg),
        code="OBSERVER_IDENTITY")

    desk.complete_course(COURSE_2, "2026-12-08T12:15:00+08:00")
    report2 = inspector.course_result(ROOT, COURSE_2)
    check(report2["status"] == "COMPLETED" and report2["permit_status"] == "ISSUED"
          and report2["chain_problems"] == [],
          "按课号 KC-2026-202 核实：收窄委托+换人后普通实课走成，事件链完整")
    identity2 = {r["student_id"]: r for r in report2["final_roster"]}
    yi_records = identity2["S-YI"]["hands_on_records"]
    check(identity2["S-YI"]["final_identity"] == "PRACTITIONER"
          and set(identity2["S-YI"]["hands_on_actions"]) == {ACT_BASIC, ACT_ADV}
          and len(yi_records) == 3,
          "KC-2026-202：乙确实上手两项动作（基础首段 + 进阶看教段 + 进阶后段，共 3 条具名记录）")
    yi_mentors = {(r["segment_id"], r["responsible_mentor_id"]) for r in yi_records}
    check((SEG_1, "M-LIN") in yi_mentors and (SEG_2, "M-ZHOU") in yi_mentors,
          "乙的上手责任按课段分别落林岚（首段）与周衡（后段）")
    check(identity2["S-JI"]["final_identity"] == "PRACTITIONER"
          and set(identity2["S-JI"]["hands_on_actions"]) == {ACT_BASIC, ACT_ADV},
          "KC-2026-202：己两项动作均上手")
    check(identity2["S-GENG"]["final_identity"] == "OBSERVER"
          and identity2["S-GENG"]["hands_on_records"] == [],
          "KC-2026-202：未上手的观察者庚保持 OBSERVER 本来身份")
    dc2 = {d["code"] for d in report2["denials"]}
    check({"DELEGATION_NOT_CURRENT", "WATCH_REQUIRED_FOR_LATE_PROOF",
           "OBSERVER_IDENTITY"} <= dc2,
          "KC-2026-202 拒绝台账含越段委托、迟到证明缺看教、观察者三类拦截")
    check(report2["watch"]["segments"][SEG_1]["consumed_hours"] == 1.0,
          "唯一看教工时在 KC-2026-202 恰好消耗 1 段")
    check(report2["handover"] is not None
          and report2["handover"]["from_mentor_id"] == "M-LIN"
          and report2["handover"]["to_mentor_id"] == "M-ZHOU",
          "KC-2026-202 交接单载明林岚→周衡及移交事项")

    # 臂二不变量：所有经历保持成立（撤证总数仍为 1，且唯一被撤的是臂一甲的证据）
    check(len(reg.revocation_events()) == 1
          and reg.revocation_events()[0]["proof_id"] == JIA_ADV_2,
          "臂二没有撤任何证据：乙/己/林岚相关经历全部保持成立")
    yi_trace = {pid for r in report2["hands_on"] if r["student_id"] == "S-YI"
                for pid in r["basis_proof_ids"]}
    check(yi_trace == {"PROOF-YI-BASIC", "PROOF-YI-ADV-LATE"},
          "乙课程上手记录只引用乙自己的两份证明")
    check(all("PRAC-YI-NEW-1" in r["source_practice_ids"]
              for r in report2["hands_on"] if r["student_id"] == "S-YI"),
          "乙每条具名上手都能追到新版练习 PRAC-YI-NEW-1")
    check(all(JIA_ADV_2 not in (r["basis_proof_ids"] or [])
              for r in report2["hands_on"]),
          "乙班记录与臂一被撤的甲进阶证据完全隔离")

    # ================================================================
    # F 全树核验、CLI、结论
    # ================================================================
    h1("F 终检：整树验链、按课号复核、CLI、结论出单")
    verification = inspector.verify_runtime(ROOT)
    check(verification["sound"], f"整棵工作树（旧档/能力/委托/两课事件）验链无问题：{verification['problems']}")

    # 用全新对象从磁盘重读两份课报，模拟验收员另起进程核对
    report1_disk = inspector.course_result(ROOT, COURSE_1)
    report2_disk = inspector.course_result(ROOT, COURSE_2)
    check(report1_disk["status"] == "COMPLETED" and report2_disk["status"] == "COMPLETED",
          "从磁盘按课号复核两次实际开课结果均为 COMPLETED")
    check(report1_disk["permit_id"] == "PERMIT-KC-2026-101"
          and report2_disk["permit_id"] == "PERMIT-KC-2026-202",
          "两次开课许可号与课号一一对应")

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli_rc = cd_cli.main(["--root", ROOT, "courses"])
    cli_out = buf.getvalue()
    check(cli_rc == 0 and "KC-2026-101" in cli_out and "KC-2026-202" in cli_out,
          "验收员 CLI `courses` 可按课号列出两次开课")

    overview = inspector.capability_overview(ROOT)
    check(overview["revocation_count"] == 1
          and any(p["proof_id"] == JIA_ADV_2 and p["revoked"] for p in overview["proofs"]),
          "能力总览中被撤证明带 revoked 标记且仍可查（墓碑不删除）")

    conclusion_path = os.path.join(ROOT, "course_conclusion.md")
    inspector.write_conclusion(conclusion_path, "沙盘带教许可 · 两次实课核验结论", [
        ("开篇公案：两次练习领同一件沙盘，带教登记认哪一次", audit["answer"]),
        ("自定义责任边界（转用/续签/已开课/迟到证明/交接重叠/观察者）", BOUNDARY_RULES),
        ("按课号核实的两次实际开课结果", {
            COURSE_1: {
                "臂": "只撤一项进阶练习完成证据",
                "permit": report1_disk["permit_id"], "status": report1_disk["status"],
                "segment_responsibility": report1_disk["segment_responsibility"],
                "final_roster": report1_disk["final_roster"],
                "denial_codes": sorted({d["code"] for d in report1_disk["denials"]}),
            },
            COURSE_2: {
                "臂": "全部经历成立，仅收窄当班导师委托",
                "permit": report2_disk["permit_id"], "status": report2_disk["status"],
                "segment_responsibility": report2_disk["segment_responsibility"],
                "final_roster": report2_disk["final_roster"],
                "watch": report2_disk["watch"]["segments"][SEG_1],
                "handover": report2_disk["handover"],
                "denial_codes": sorted({d["code"] for d in report2_disk["denials"]}),
            },
        }),
        ("证据完整性", verification),
        ("可验证范围",
         "1) 旧签条只证明两次模拟领用真实；认源必须落到‘练习×动作×成功复检×签认范围’；\n"
         "2) 具名操作证明记录实际教具、真正做完的动作与签认者范围，来源练习可追；\n"
         "3) 转用逐动作生效，只给资格不替代课程内上手；撤证以追加墓碑表达，只影响后续登记；\n"
         "4) 开课许可由同意/名册/教具/委托四闸门产出；具名上手只走课程入口，"
         "观察者保持 OBSERVER；\n"
         "5) 导师责任按课段委托归因，交接重叠不双担不留空；迟到局部证明须看教复验；\n"
         "6) 本结论不把正式领物或导师到场计为动作达成，也不把历史练习证明冒充本次课上手。"),
    ])
    check(os.path.exists(conclusion_path), f"结论已写出：{conclusion_path}")
    with open(conclusion_path, encoding="utf-8") as f:
        concl_text = f.read()
    check(COURSE_1 in concl_text and COURSE_2 in concl_text and "PRAC-0712" in concl_text,
          "结论文件含两个课号与认源练习号")

    print("\n" + "=" * 78)
    print(f"全部断言通过：{STEP} 条。")
    print(f"运行树：{ROOT}")
    print(f"结论：{conclusion_path}")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
