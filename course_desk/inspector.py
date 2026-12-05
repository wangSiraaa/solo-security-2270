"""验收员视角：跨存储验链、按课号出课程结果、写结论 Markdown。"""
from __future__ import annotations

import json
import os

from .codec import read_json
from .course import CourseDesk
from .capability import ProofRegistry
from .evidence import LegacyArchive


def verify_runtime(root: str) -> dict:
    """核验整棵运行树：旧档清单/链、能力链、委托链、各课事件链。"""
    problems: list[str] = []
    details: dict = {}

    legacy = LegacyArchive(root)
    if os.path.exists(legacy.manifest_path):
        p = legacy.verify_manifest()
        problems.extend(f"[legacy-manifest] {x}" for x in p)
        p2 = legacy.verify_chains()
        problems.extend(f"[legacy-chain] {x}" for x in p2)
        details["legacy"] = {"manifest_problems": p, "chain_problems": p2}

    registry = ProofRegistry(root)
    if os.path.exists(registry.chain_path):
        p = registry.integrity_problems()
        problems.extend(f"[capability] {x}" for x in p)
        details["capability"] = {"problems": p,
                                 "revocation_events": len(registry.revocation_events())}

    desk = CourseDesk(root)
    if os.path.exists(desk.deleg_chain_path):
        p = desk.verify_deleg_chain()
        problems.extend(f"[delegations] {x}" for x in p)
        details["delegations"] = {"chain_problems": p}

    courses_dir = os.path.join(root, "course", "courses")
    if os.path.isdir(courses_dir):
        for cid in sorted(os.listdir(courses_dir)):
            if not os.path.isdir(os.path.join(courses_dir, cid)):
                continue
            p = desk.verify_course_chain(cid)
            if p:
                problems.extend(f"[course:{cid}] {x}" for x in p)
            details.setdefault("courses", {})[cid] = {"chain_problems": p}

    return {"sound": not problems, "problems": problems, "details": details}


def course_result(root: str, course_id: str) -> dict:
    return CourseDesk(root).report(course_id)


def capability_overview(root: str, holder_id: str | None = None) -> dict:
    reg = ProofRegistry(root)
    proofs = [
        {"proof_id": p["proof_id"], "holder_id": p["holder_id"],
         "actions": [a["action"] for a in p["actions"]],
         "aids_used": p["aids_used"],
         "source_practice_id": p["source"].get("practice_id"),
         "revoked": reg.is_revoked(p["proof_id"])}
        for p in reg.valid_proofs(holder_id)
    ]
    # 被撤证明也要出现在总览里（带 revoked 标记）
    for pid, idx in reg.state["proofs"].items():
        if idx.get("revoked") and not any(p["proof_id"] == pid for p in proofs):
            p = reg.load_proof(pid)
            proofs.append({"proof_id": pid, "holder_id": p["holder_id"],
                           "actions": [a["action"] for a in p["actions"]],
                           "aids_used": p["aids_used"],
                           "source_practice_id": p["source"].get("practice_id"),
                           "revoked": True, "revoke_reason": idx.get("reason")})
    return {"proofs": proofs,
            "revocation_count": len(reg.revocation_events()),
            "pending_claims": reg.pending_claims(),
            "transfers": [read_json(os.path.join(reg.dir, i["file"]))
                          for i in reg.state["transfers"].values()]}


def write_conclusion(path: str, title: str, sections: list[tuple[str, object]]) -> None:
    """生成给馆员/验收员的 Markdown 结论（JSON 段自动美化）。"""
    lines = [f"# {title}", ""]
    for sec_title, body in sections:
        lines.append(f"## {sec_title}")
        lines.append("")
        if isinstance(body, str):
            lines.append(body)
        else:
            lines.append("```json")
            lines.append(json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True))
            lines.append("```")
        lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
