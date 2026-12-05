"""验收员 CLI：

python3 -m course_desk.cli --root course_desk/runtime verify
python3 -m course_desk.cli --root course_desk/runtime courses
python3 -m course_desk.cli --root course_desk/runtime course KC-2026-101
python3 -m course_desk.cli --root course_desk/runtime proofs --holder S-JIA
python3 -m course_desk.cli --root course_desk/runtime audit
"""
from __future__ import annotations

import argparse
import json
import os

from . import inspector
from .evidence import LegacyArchive, audit_sandbox_claim
from .course import CourseDesk

DEFAULT_ROOT = os.environ.get(
    "CD_ROOT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime"))


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="course-desk", description="沙盘带教许可 / 课程台验收工具")
    parser.add_argument("--root", default=DEFAULT_ROOT)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("verify", help="核验旧档/能力链/委托链/课程事件链")

    sub.add_parser("courses", help="按课号列出两次开课状态")

    p_course = sub.add_parser("course", help="按课号出课程结果（名册/上手/担责/交接）")
    p_course.add_argument("course_id")

    p_proofs = sub.add_parser("proofs", help="能力端具名操作证明总览")
    p_proofs.add_argument("--holder", default=None)

    sub.add_parser("audit", help="重跑同一件沙盘两次练习的认源审计")

    args = parser.parse_args(argv)

    if args.cmd == "verify":
        _print(inspector.verify_runtime(args.root))
    elif args.cmd == "courses":
        desk = CourseDesk(args.root)
        out = []
        base = os.path.join(args.root, "course", "courses")
        if os.path.isdir(base):
            for cid in sorted(os.listdir(base)):
                if os.path.isdir(os.path.join(base, cid)):
                    rep = desk.report(cid)
                    out.append({
                        "course_id": cid, "title": rep["title"],
                        "status": rep["status"], "permit_id": rep["permit_id"],
                        "permit_status": rep["permit_status"],
                        "hands_on_count": rep["hands_on_count"],
                        "chain_problems": rep["chain_problems"],
                        "final_identity": {r["student_id"]: r["final_identity"]
                                           for r in rep["final_roster"]},
                    })
        _print({"courses": out})
    elif args.cmd == "course":
        _print(inspector.course_result(args.root, args.course_id))
    elif args.cmd == "proofs":
        _print(inspector.capability_overview(args.root, args.holder))
    elif args.cmd == "audit":
        archive = LegacyArchive(args.root)
        _print(audit_sandbox_claim(archive))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
