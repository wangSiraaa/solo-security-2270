"""旧签条档案与“同一件沙盘两次练习”的证据对照审计。

legacy/ 是题面给定的历史材料（只读见证）：
- slips/：两次练习对同一件沙盘 AID-SBX-07 的模拟领用旧签条；
- reinspect/：同一作业 ASG-SBX-07 下的复检哈希链台账与回条，
  其中既有 PASSED（已成功）也有 PENDING_PROOF（仍待证）；
- attendance/：导师到场记录（只能证明人在，不能证明动作达成）；
- manifest.json：全部旧档文件的 SHA-256 清单，归档后文件 0444。

审计结论按“动作”认源，而不是按“哪次领用最新/签条最齐”笼统认一次：
任何动作只有在该次练习的复检 PASSED、且具名证明签认范围覆盖时才被登记。
"""
from __future__ import annotations

import os

from .codec import (
    append_chained,
    atomic_write,
    ensure_dir,
    now_ts,
    read_json,
    read_jsonl,
    sha256_file,
    verify_chain,
)
from .domain import (
    ACT_BASIC,
    ACT_ADV,
    ACTION_CATALOG,
    AIDS,
    MENTORS,
    LEGACY_AID,
    LEGACY_ASSIGNMENT,
    PRAC_JIA_1,
    PRAC_JIA_2,
    RegistrationRejected,
)
from .capability import ProofRegistry, build_proof


class LegacyArchive:
    """旧签条 / 旧复检站 / 到场记录的本地只读档案。"""

    def __init__(self, root: str):
        self.root = root
        self.dir = os.path.join(root, "legacy")
        self.slips_dir = ensure_dir(os.path.join(self.dir, "slips"))
        self.recheck_dir = ensure_dir(os.path.join(self.dir, "reinspect"))
        self.receipts_dir = ensure_dir(os.path.join(self.recheck_dir, "receipts"))
        self.att_dir = ensure_dir(os.path.join(self.dir, "attendance"))
        self.recheck_chain = os.path.join(self.recheck_dir, "ledger.jsonl")
        self.att_chain = os.path.join(self.att_dir, "attendance.jsonl")
        self.manifest_path = os.path.join(self.dir, "manifest.json")

    # ---- 建档（题面起点材料） -----------------------------------------
    def seed(self) -> "LegacyArchive":
        slips = [
            {
                "slip_id": "SLIP-SBX07-JIA-1",
                "kind": "SIMULATED_REQUISITION",
                "domain": "legacy",
                "practice_id": PRAC_JIA_1,
                "assignment_id": LEGACY_ASSIGNMENT,
                "holder_id": "S-JIA",
                "aid_id": LEGACY_AID,
                "item_label": "沙盘 S7（两次练习领过的同一件）",
                "status": "REQUISITION_COMPLETED",
                "issued_at": "2026-11-20T10:05:00+08:00",
                "signed_by": "M-LIN",
                "signer_role": "领物签认（仅证明模拟领用完成）",
                "idempotency_key": "legacy-requisition-PRAC-0711",
                "note": "旧签条：模拟领用完成；签认只及领物，不及动作达成",
            },
            {
                "slip_id": "SLIP-SBX07-JIA-2",
                "kind": "SIMULATED_REQUISITION",
                "domain": "legacy",
                "practice_id": PRAC_JIA_2,
                "assignment_id": LEGACY_ASSIGNMENT,
                "holder_id": "S-JIA",
                "aid_id": LEGACY_AID,
                "item_label": "沙盘 S7（同一件，第二次练习再次领用）",
                "status": "REQUISITION_COMPLETED",
                "issued_at": "2026-11-21T10:02:00+08:00",
                "signed_by": "M-LIN",
                "signer_role": "领物签认（仅证明模拟领用完成）",
                "idempotency_key": "legacy-requisition-PRAC-0712",
                "note": "旧签条：同一作业、同一件沙盘的第二次完成的模拟领用",
            },
        ]
        for s in slips:
            path = os.path.join(self.slips_dir, f"{s['slip_id']}.json")
            atomic_write(path, s)
            os.chmod(path, 0o444)

        # 同作业复检：基础两次成功；进阶第一次仍待证、第二次成功
        rechecks = [
            {"recheck_id": "RC-0711-SETUP", "seq": 1,
             "practice_id": PRAC_JIA_1, "assignment_id": LEGACY_ASSIGNMENT,
             "holder_id": "S-JIA", "aid_id": LEGACY_AID, "action": ACT_BASIC,
             "result": "PASSED", "signed_by": "M-LIN",
             "ts": "2026-11-20T11:20:00+08:00",
             "note": "布设校准复检成功并签认"},
            {"recheck_id": "RC-0711-ADV", "seq": 2,
             "practice_id": PRAC_JIA_1, "assignment_id": LEGACY_ASSIGNMENT,
             "holder_id": "S-JIA", "aid_id": LEGACY_AID, "action": ACT_ADV,
             "result": "PENDING_PROOF", "signed_by": None,
             "ts": "2026-11-20T12:05:00+08:00",
             "note": "进阶调度复检已发起，签认回条未回——仍待证"},
            {"recheck_id": "RC-0712-SETUP", "seq": 3,
             "practice_id": PRAC_JIA_2, "assignment_id": LEGACY_ASSIGNMENT,
             "holder_id": "S-JIA", "aid_id": LEGACY_AID, "action": ACT_BASIC,
             "result": "PASSED", "signed_by": "M-LIN",
             "ts": "2026-11-21T10:40:00+08:00",
             "note": "第二次练习基础复检成功"},
            {"recheck_id": "RC-0712-ADV", "seq": 4,
             "practice_id": PRAC_JIA_2, "assignment_id": LEGACY_ASSIGNMENT,
             "holder_id": "S-JIA", "aid_id": LEGACY_AID, "action": ACT_ADV,
             "result": "PASSED", "signed_by": "M-LIN",
             "ts": "2026-11-21T11:50:00+08:00",
             "note": "第二次练习进阶复检成功，林岚在签认范围内签认"},
        ]
        for rc in rechecks:
            receipt = dict(rc)
            receipt_file = f"{rc['seq']:06d}-recheck.json"
            rpath = os.path.join(self.receipts_dir, receipt_file)
            atomic_write(rpath, receipt)
            os.chmod(rpath, 0o444)
            entry = {k: v for k, v in rc.items()}
            entry["receipt_file"] = f"receipts/{receipt_file}"
            append_chained(self.recheck_chain, entry)

        attendance = [
            {"att_id": "ATT-0711-LIN", "practice_id": PRAC_JIA_1,
             "person_id": "M-LIN", "role": "mentor_present",
             "at": "2026-11-20T09:50:00+08:00",
             "note": "林岚第一次练习全程到场（到场事实，不签动作达成）"},
            {"att_id": "ATT-0712-LIN", "practice_id": PRAC_JIA_2,
             "person_id": "M-LIN", "role": "mentor_present",
             "at": "2026-11-21T09:55:00+08:00",
             "note": "林岚第二次练习全程到场"},
        ]
        for a in attendance:
            append_chained(self.att_chain, {"kind": "ATTENDANCE", **a})

        self._write_manifest()
        return self

    def _write_manifest(self) -> None:
        entries = []
        for base, _dirs, files in os.walk(self.dir):
            for fname in sorted(files):
                path = os.path.join(base, fname)
                rel = os.path.relpath(path, self.dir)
                if rel == "manifest.json":
                    continue
                entries.append({"path": rel, "sha256": sha256_file(path),
                                "role": "历史旧档（只读见证）"})
        atomic_write(self.manifest_path,
                     {"created_for": "沙盘两次练习领用对照",
                      "entries": sorted(entries, key=lambda e: e["path"])})

    # ---- 查询 ---------------------------------------------------------
    def slips(self) -> list[dict]:
        out = []
        for fname in sorted(os.listdir(self.slips_dir)):
            if fname.endswith(".json"):
                out.append(read_json(os.path.join(self.slips_dir, fname)))
        return out

    def rechecks(self) -> list[dict]:
        return read_jsonl(self.recheck_chain)

    def attendance(self) -> list[dict]:
        return [e for e in read_jsonl(self.att_chain) if e.get("kind") == "ATTENDANCE"]

    def verify_chains(self) -> list[str]:
        return verify_chain(read_jsonl(self.recheck_chain)) + \
            verify_chain(read_jsonl(self.att_chain))

    def verify_manifest(self) -> list[str]:
        manifest = read_json(self.manifest_path)
        problems = []
        for e in manifest["entries"]:
            path = os.path.join(self.dir, e["path"])
            if not os.path.exists(path):
                problems.append(f"旧档缺失：{e['path']}")
            elif sha256_file(path) != e["sha256"]:
                problems.append(f"旧档哈希不符（疑似被改）：{e['path']}")
        return problems


# ---- 审计：该认哪一次 ------------------------------------------------------
def audit_sandbox_claim(archive: LegacyArchive,
                        aid_id: str = LEGACY_AID,
                        assignment_id: str = LEGACY_ASSIGNMENT) -> dict:
    slips = [s for s in archive.slips()
             if s.get("aid_id") == aid_id and s.get("assignment_id") == assignment_id
             and s.get("status") == "REQUISITION_COMPLETED"]
    rechecks = [r for r in archive.rechecks()
                if r.get("aid_id") == aid_id and r.get("assignment_id") == assignment_id]
    rc_index = {(r["practice_id"], r["action"]): r for r in rechecks}
    attendance = archive.attendance()

    recognition = []
    for action in (ACT_BASIC, ACT_ADV):
        per_practice = []
        for pid in (PRAC_JIA_1, PRAC_JIA_2):
            rc = rc_index.get((pid, action))
            if rc is not None and rc.get("result") == "PASSED":
                per_practice.append({
                    "practice_id": pid, "recheck_id": rc["recheck_id"],
                    "signed_by": rc.get("signed_by"),
                    "status": "RECOGNIZED",
                    "basis": "完成模拟领用签条 + 同作业该动作复检 PASSED + 签认范围覆盖",
                })
            else:
                per_practice.append({
                    "practice_id": pid,
                    "recheck_id": rc.get("recheck_id") if rc else None,
                    "status": "PENDING_PROOF" if rc and rc.get("result") == "PENDING_PROOF"
                    else "MISSING",
                    "reason": ("同作业复检仍待证，不能登记为动作达成"
                               if rc and rc.get("result") == "PENDING_PROOF"
                               else "无该动作复检记录"),
                })
        recognized = [x["practice_id"] for x in per_practice
                      if x["status"] == "RECOGNIZED"]
        if action == ACT_ADV and recognized == [PRAC_JIA_2]:
            decision = "RECOGNIZE_PRAC_0712_ONLY"
            answer = ("进阶调度动作只认 PRAC-0712：PRAC-0711 的进阶复检 RC-0711-ADV "
                     "仍待证，其领用签条与林岚到场都不能把该动作补成已达成")
        elif action == ACT_BASIC and len(recognized) == 2:
            decision = "RECOGNIZE_BOTH_WITH_TRACE"
            answer = "基础布设动作两次练习复检均成功，两次都可追；登记锚定完整链的 PRAC-0712"
        else:
            decision = "REVIEW"
            answer = "证据组合不足以自动认源，转人工核查"
        recognition.append({
            "action": action, "action_name": ACTION_CATALOG[action]["name"],
            "per_practice": per_practice,
            "recognized_practice_ids": recognized,
            "decision": decision, "answer": answer,
        })

    answer_summary = (
        "两次练习确实都领过同一件沙盘 SBX-07（两张完成的模拟领用旧签条均真实）；"
        "但带教登记不能按‘哪一次’笼统认整条经历，必须逐动作认源："
        "基础布设认 PRAC-0711/PRAC-0712（复检均成功）；"
        "进阶调度只认 PRAC-0712（RC-0712-ADV 成功且林岚签认范围覆盖），"
        "PRAC-0711 的进阶复检仍待证，不得登记为已达成。"
    )
    return {
        "aid_id": aid_id,
        "assignment_id": assignment_id,
        "completed_requisitions": [
            {"slip_id": s["slip_id"], "practice_id": s["practice_id"],
             "issued_at": s["issued_at"], "signed_by": s["signed_by"]}
            for s in sorted(slips, key=lambda x: x["issued_at"])
        ],
        "anchor_slip_id": sorted(slips, key=lambda x: x["issued_at"])[0]["slip_id"]
        if slips else None,
        "attendance_mentions": [
            {"att_id": a["att_id"], "practice_id": a["practice_id"],
             "person_id": a["person_id"]} for a in attendance
        ],
        "recognition": recognition,
        "answer": answer_summary,
    }


# ---- 把审计结果落成带教登记 + 具名证明 -------------------------------------
def _signoff_from_recheck(rc: dict) -> list[dict]:
    mentor = MENTORS[rc["signed_by"]]
    scope = [s for s in mentor["signer_scope"] if s["aid_id"] == rc["aid_id"]]
    return [{
        "mentor_id": rc["signed_by"],
        "signed_at": rc["ts"],
        "role": "practice_recheck_signer",
        "scope": scope,
        "scope_note": f"签认者范围快照：{rc['signed_by']} 仅在其资格台账范围内签认",
    }]


def register_from_audit(registry: ProofRegistry, archive: LegacyArchive,
                        audit: dict, registration_id: str = "REG-SBX07") -> dict:
    """按审计的逐动作认源结果建带教登记；待证项落 PENDING，不造证明。"""
    created_proofs: list[str] = []
    pending: list[str] = []

    for item in audit["recognition"]:
        action = item["action"]
        for pp in item["per_practice"]:
            pid = pp["practice_id"]
            rc = next(r for r in archive.rechecks()
                      if r["practice_id"] == pid and r["action"] == action)
            slip = next(s for s in archive.slips() if s["practice_id"] == pid)
            if pp["status"] == "RECOGNIZED":
                proof_id = f"PROOF-JIA-{action.replace('ACT-', '')}-{pid}"
                proof = build_proof(
                    proof_id=proof_id,
                    holder_id="S-JIA",
                    source={
                        "kind": "practice",
                        "practice_id": pid,
                        "assignment_id": LEGACY_ASSIGNMENT,
                        "slip_id": slip["slip_id"],
                        "recheck_id": rc["recheck_id"],
                        "archive": "legacy",
                    },
                    aids_used=[LEGACY_AID] + (["AID-METER-1"] if action == ACT_BASIC else ["AID-CARDS-3"]),
                    action_records=[{
                        "action": action, "status": "DONE",
                        "sandbox_aid": LEGACY_AID,
                        "recheck": {"recheck_id": rc["recheck_id"],
                                    "result": rc["result"], "ts": rc["ts"]},
                    }],
                    signoffs=_signoff_from_recheck(rc),
                    ingested_at=rc["ts"],
                    coverage_note="由旧签条审计对照后登记的具名操作证明",
                )
                registry.register_proof(proof, at=rc["ts"])
                created_proofs.append(proof_id)
            else:
                claim_id = f"PENDING-JIA-{action.replace('ACT-', '')}-{pid}"
                registry.register_pending_claim({
                    "claim_id": claim_id,
                    "holder_id": "S-JIA",
                    "practice_id": pid,
                    "action": action,
                    "aid_id": LEGACY_AID,
                    "recheck": {"recheck_id": rc.get("recheck_id"),
                                "result": rc.get("result")},
                    "reason": pp["reason"],
                    "at": rc["ts"],
                })
                pending.append(claim_id)

    record = {
        "registration_id": registration_id,
        "title": "沙盘 SBX-07 两次练习带教登记（按动作认源）",
        "holder_id": "S-JIA",
        "audit_answer": audit["answer"],
        "anchor_slip_id": audit["anchor_slip_id"],
        "created_proofs": created_proofs,
        "pending_claims": pending,
        "rule": "正式领物与导师到场不计动作达成；逐动作以成功复检+签认范围为准",
        "created_at": now_ts(),
    }
    registry.write_registration(record)
    return record


def submit_merged_claim(registry: ProofRegistry, archive: LegacyArchive,
                       claim: dict) -> dict:
    """反面路径：把两次练习合并成一条‘全动作达成’主张——必须被拒。

    claim 形如 {registration_id, holder_id, aid_id, practices:[...], actions:[...],
                basis_slip_ids:[...], basis_attendance:[...]}。
    它试图用两张领用签条 + 两次到场覆盖全部动作；审计对照后存在待证复检即拒绝。
    """
    problems: list[str] = []
    rechecks = archive.rechecks()
    for pid in claim.get("practices", []):
        for action in claim.get("actions", []):
            rc = next((r for r in rechecks
                       if r["practice_id"] == pid and r["action"] == action), None)
            if rc is None:
                problems.append(f"{pid}/{action} 无任何复检记录")
            elif rc["result"] != "PASSED":
                problems.append(
                    f"{pid}/{action} 复检 {rc['recheck_id']} 状态为 {rc['result']}，"
                    "仍待证，不能并入完成主张")
    if not claim.get("basis_slip_ids"):
        problems.append("主张未附旧签条")
    if problems:
        raise RegistrationRejected(
            "合并带教登记被拒：" + "；".join(problems)
            + "。领用签条与导师到场不能替代逐动作成功复检"
        )
    # 理论上不会走到：合法主张应走 register_from_audit 的逐动作路径
    record = {"registration_id": claim["registration_id"], "status": "ACCEPTED",
              "note": "合并主张全部动作均有成功复检"}
    registry.write_registration(record)
    return record
