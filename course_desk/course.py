"""课程台：家长同意、在班教师当前委托、实到名册、可上台教具。

职责与边界（规则正文见 domain.BOUNDARY_RULES）：
1. 建课/建档：课段时间表、上台教具（台账 stage_ready 且列入本课 staged）、
   家长同意的操作内容、实到名册（含预订与签到）、按课段签发的导师委托。
2. 办真实开课许可 issue_permit：四道平台闸门（同意/教具/委托担责/名册）
   全部满足才出 PERMIT；许可带签发时刻的学员资格快照。
3. 课程入口 register_hands_on 是“具名上手”的唯一办理口，逐道 fail-closed：
   观察者身份 → 实到 → 同意范围 → 动作在课表 → 教具上台且支撑动作 →
   能力端资格（含撤证/转用/迟到证明）→ 课段当前委托与签认范围 →
   迟到证明须有看教复验。成功才写具名上手记录并追加哈希链事件。
4. 委托收窄/换人/交接/看教工时全部落事件；责任按课段归因，
   交接重叠窗口不双担、不留空。
"""
from __future__ import annotations

import os

from .codec import (
    append_chained,
    atomic_write,
    digest,
    ensure_dir,
    now_ts,
    read_json,
    read_jsonl,
    verify_chain,
)
from .domain import (
    AIDS,
    MENTORS,
    STUDENTS,
    COURSES,
    SEG_1,
    SEG_2,
    CourseDeskError,
    DelegationError,
    HandsOnDenied,
    ObserverIdentityError,
    PermitRejected,
    WatchHoursExhausted,
)
from .capability import ProofRegistry


class CourseDesk:
    def __init__(self, root: str):
        self.root = root
        self.dir = os.path.join(root, "course")
        self.courses_dir = ensure_dir(os.path.join(self.dir, "courses"))
        self.deleg_dir = ensure_dir(os.path.join(self.dir, "delegations"))
        self.aids_path = os.path.join(self.dir, "aids_registry.json")
        self.deleg_chain_path = os.path.join(self.dir, "delegations.jsonl")
        if not os.path.exists(self.aids_path):
            atomic_write(self.aids_path, {"aids": AIDS, "updated_at": now_ts()})

    # ---- 基础读写 -----------------------------------------------------
    def _course_dir(self, cid: str) -> str:
        return ensure_dir(os.path.join(self.courses_dir, cid))

    def _course_file(self, cid: str, name: str) -> str:
        return os.path.join(self._course_dir(cid), name)

    def get_course(self, cid: str) -> dict:
        return read_json(self._course_file(cid, "course.json"))

    def _save_course(self, course: dict) -> None:
        atomic_write(self._course_file(course["course_id"], "course.json"), course)

    def events(self, cid: str) -> list[dict]:
        return read_jsonl(self._course_file(cid, "events.jsonl"))

    def verify_course_chain(self, cid: str) -> list[str]:
        return verify_chain(self.events(cid))

    def deleg_chain(self) -> list[dict]:
        return read_jsonl(self.deleg_chain_path)

    def verify_deleg_chain(self) -> list[str]:
        return verify_chain(self.deleg_chain())

    def _append_course_event(self, cid: str, etype: str, detail: dict) -> dict:
        path = self._course_file(cid, "events.jsonl")
        return append_chained(path, {"type": etype, "ts": now_ts(), **detail})

    def _append_deleg_event(self, etype: str, detail: dict) -> dict:
        return append_chained(self.deleg_chain_path,
                              {"type": etype, "ts": now_ts(), **detail})

    # ---- 从题面固定课表播种一门课（同意/名册/委托一并落账） -------------
    def seed_domain_course(self, cid: str) -> dict:
        spec = COURSES[cid]
        cdir = self._course_dir(cid)
        course = {
            "course_id": cid,
            "title": spec["title"],
            "date": spec["date"],
            "plan_actions": list(spec["plan_actions"]),
            "staged_aids": list(spec["staged_aids"]),
            "segments": [dict(s) for s in spec["segments"]],
            "segment_state": {s["segment_id"]: "SCHEDULED" for s in spec["segments"]},
            "status": "SEEDED",
            "created_at": now_ts(),
        }
        atomic_write(self._course_file(cid, "course.json"), course)
        atomic_write(self._course_file(cid, "consents.json"),
                     {"course_id": cid, "consents": spec["consents"]})
        roster = []
        for r in spec["roster"]:
            roster.append({
                "student_id": r["student_id"],
                "role_planned": r["role_planned"],
                "booking_id": r["booking_id"],
                "booking_normal": r.get("booking_normal", True),
                "check_in": r.get("check_in"),
                "attended": bool(r.get("check_in")),
                "hands_on_record_ids": [],
            })
        atomic_write(self._course_file(cid, "roster.json"),
                     {"course_id": cid, "entries": roster})
        watch = {"course_id": cid, "segments": {
            s["segment_id"]: {"allocated_hours": s.get("watch_hours", 0.0),
                              "consumed_hours": 0.0, "usages": []}
            for s in spec["segments"]}}
        atomic_write(self._course_file(cid, "watch.json"), watch)
        self._append_course_event(cid, "COURSE_CREATED", {
            "title": spec["title"], "date": spec["date"],
            "plan_actions": spec["plan_actions"], "staged_aids": spec["staged_aids"],
        })
        for d in spec["delegations"]:
            self.add_delegation(dict(d, course_id=cid))
        return course

    # ---- 名册 / 同意（单元测试可手工构造） ------------------------------
    def add_consent(self, cid: str, student_id: str, consent: dict) -> None:
        path = self._course_file(cid, "consents.json")
        data = read_json(path) if os.path.exists(path) else {"course_id": cid, "consents": {}}
        data["consents"][student_id] = consent
        atomic_write(path, data)

    def check_in(self, cid: str, student_id: str, role_planned: str,
                 booking_id: str, at: str, normal: bool = True) -> dict:
        path = self._course_file(cid, "roster.json")
        data = read_json(path) if os.path.exists(path) else {"course_id": cid, "entries": []}
        for e in data["entries"]:
            if e["student_id"] == student_id:
                e.update({"role_planned": role_planned, "booking_id": booking_id,
                          "booking_normal": normal, "check_in": at, "attended": True})
                atomic_write(path, data)
                self._append_course_event(cid, "CHECK_IN",
                                           {"student_id": student_id, "role": role_planned, "at": at})
                return e
        entry = {"student_id": student_id, "role_planned": role_planned,
                 "booking_id": booking_id, "booking_normal": normal,
                 "check_in": at, "attended": True, "hands_on_record_ids": []}
        data["entries"].append(entry)
        atomic_write(path, data)
        self._append_course_event(cid, "CHECK_IN",
                                  {"student_id": student_id, "role": role_planned, "at": at})
        return entry

    def roster(self, cid: str) -> list[dict]:
        return read_json(self._course_file(cid, "roster.json"))["entries"]

    def consents(self, cid: str) -> dict:
        return read_json(self._course_file(cid, "consents.json"))["consents"]

    # ---- 委托 ----------------------------------------------------------
    def add_delegation(self, d: dict) -> dict:
        rec = dict(d)
        rec.setdefault("status", "ACTIVE")
        rec.setdefault("created_at", now_ts())
        path = os.path.join(self.deleg_dir, f"{rec['delegation_id']}.json")
        atomic_write(path, rec)
        self._append_deleg_event("DELEGATION_ADDED", {
            "delegation_id": rec["delegation_id"], "course_id": rec["course_id"],
            "mentor_id": rec["mentor_id"], "segments": rec["segments"],
            "action_scope": rec.get("action_scope", []),
            "aid_scope": rec.get("aid_scope", []), "kind": rec.get("kind"),
        })
        if os.path.exists(self._course_file(rec["course_id"], "course.json")):
            self._append_course_event(rec["course_id"], "DELEGATION_ADDED", {
                "delegation_id": rec["delegation_id"], "mentor_id": rec["mentor_id"],
                "segments": rec["segments"], "kind": rec.get("kind"),
            })
        return rec

    def get_delegation(self, delegation_id: str) -> dict:
        return read_json(os.path.join(self.deleg_dir, f"{delegation_id}.json"))

    def narrow_delegation(self, delegation_id: str, new_segments: list[str],
                           reason: str, at: str) -> dict:
        """收窄当班导师委托（臂二）：投影改范围 + 链上留 NARROW 事件，旧范围可追。"""
        d = self.get_delegation(delegation_id)
        old_segments = list(d["segments"])
        d["status"] = "NARROWED"
        d["segments"] = list(new_segments)
        d["narrowing"] = {"from_segments": old_segments, "to_segments": list(new_segments),
                          "reason": reason, "at": at}
        atomic_write(os.path.join(self.deleg_dir, f"{delegation_id}.json"), d)
        self._append_deleg_event("DELEGATION_NARROWED", {
            "delegation_id": delegation_id, "course_id": d["course_id"],
            "mentor_id": d["mentor_id"], "from_segments": old_segments,
            "to_segments": list(new_segments), "reason": reason, "at": at,
        })
        self._append_course_event(d["course_id"], "DELEGATION_NARROWED", {
            "delegation_id": delegation_id, "mentor_id": d["mentor_id"],
            "from_segments": old_segments, "to_segments": list(new_segments),
            "reason": reason, "at": at,
        })
        return d

    def _delegations_for(self, cid: str) -> list[dict]:
        out = []
        for fname in sorted(os.listdir(self.deleg_dir)):
            if not fname.endswith(".json"):
                continue
            d = read_json(os.path.join(self.deleg_dir, fname))
            if d.get("course_id") == cid:
                out.append(d)
        return out

    def resolve_mentor(self, cid: str, segment_id: str, action: str,
                       sandbox_aid: str, at: str,
                       preferred_mentor_id: str | None = None) -> dict:
        """按课段委托范围 + 能力签认范围解析实际担责导师（fail-closed）。"""
        candidates = []
        for d in self._delegations_for(cid):
            if d.get("status") in ("WITHDRAWN", "EXPIRED"):
                continue
            if segment_id not in d.get("segments", []):
                continue
            if action not in d.get("action_scope", []):
                continue
            if d.get("aid_scope") and sandbox_aid not in d["aid_scope"]:
                continue
            if not self._mentor_covers(d["mentor_id"], action, sandbox_aid):
                continue
            candidates.append(d)
        if preferred_mentor_id is not None:
            match = [d for d in candidates if d["mentor_id"] == preferred_mentor_id]
            if not match:
                have = [(d["mentor_id"], d["delegation_id"], d["segments"])
                        for d in self._delegations_for(cid)]
                raise DelegationError(
                    f"导师 {preferred_mentor_id} 在课 {cid} 段 {segment_id} "
                    f"对动作 {action}/{sandbox_aid} 没有当前有效委托或签认范围"
                    f"（本课委托：{have}）")
            return {"mentor_id": preferred_mentor_id,
                    "delegation_id": match[0]["delegation_id"], "delegation": match[0]}
        if not candidates:
            raise DelegationError(
                f"课 {cid} 段 {segment_id} 的动作 {action}/{sandbox_aid} "
                "无任何当前委托且签认范围覆盖的当班导师，禁止开课/登记")
        if len(candidates) > 1:
            raise DelegationError(
                f"课 {cid} 段 {segment_id} 有多位导师同时覆盖 {action}，"
                "交接重叠须显式指定 responsible_mentor_id")
        d = candidates[0]
        return {"mentor_id": d["mentor_id"], "delegation_id": d["delegation_id"],
                "delegation": d}

    @staticmethod
    def _mentor_covers(mentor_id: str, action: str, aid_id: str) -> bool:
        m = MENTORS.get(mentor_id)
        if m is None:
            return False
        return ProofRegistry._scope_covers(m["signer_scope"], action, aid_id)

    # ---- 看教工时（一段一额） -----------------------------------------
    def watch_state(self, cid: str) -> dict:
        return read_json(self._course_file(cid, "watch.json"))

    def assign_watch(self, cid: str, segment_id: str, mentor_id: str, hours: float,
                     purpose: str, assignment_id: str | None = None,
                     at: str | None = None) -> dict:
        w = self.watch_state(cid)
        seg = w["segments"][segment_id]
        assignment = {
            "assignment_id": assignment_id or f"WATCH-{cid[-3:]}-{mentor_id}",
            "segment_id": segment_id, "mentor_id": mentor_id,
            "hours": hours, "purpose": purpose, "at": at or now_ts(),
            "status": "ASSIGNED",
        }
        seg["usages"].append(assignment)
        atomic_write(self._course_file(cid, "watch.json"), w)
        self._append_course_event(cid, "WATCH_ASSIGNED", assignment)
        return assignment

    def verify_watch(self, cid: str, segment_id: str, mentor_id: str,
                     student_id: str, action: str, at: str, hours: float = 1.0,
                     note: str = "") -> dict:
        w = self.watch_state(cid)
        seg = w["segments"][segment_id]
        if seg["consumed_hours"] + hours > seg["allocated_hours"] + 1e-9:
            raise WatchHoursExhausted(
                f"课 {cid} 段 {segment_id} 看教工时额度 "
                f"{seg['allocated_hours']} 已用 {seg['consumed_hours']}，"
                f"本次需 {hours}——唯一看教段不可重复验证/换人")
        sandbox_aid = "AID-SBX-N2"
        if not self._mentor_covers(mentor_id, action, sandbox_aid):
            raise DelegationError(
                f"看教导师 {mentor_id} 的签认范围不覆盖 {action}/{sandbox_aid}")
        seq = len([u for u in seg["usages"] if u.get("status") == "VERIFIED"]) + 1
        wv = {
            "wv_id": f"WV-{cid[-3:]}-{segment_id[-1]}-{seq:02d}",
            "course_id": cid, "segment_id": segment_id,
            "mentor_id": mentor_id, "student_id": student_id, "action": action,
            "at": at, "hours": hours, "note": note, "status": "VERIFIED",
        }
        seg["usages"].append(wv)
        seg["consumed_hours"] = round(seg["consumed_hours"] + hours, 6)
        atomic_write(self._course_file(cid, "watch.json"), w)
        self._append_course_event(cid, "WATCH_VERIFIED", wv)
        return wv

    def find_watch_verification(self, cid: str, student_id: str, action: str,
                                wv_id: str | None = None) -> dict | None:
        w = self.watch_state(cid)
        for seg in w["segments"].values():
            for u in seg["usages"]:
                if u.get("status") != "VERIFIED":
                    continue
                if wv_id and u.get("wv_id") == wv_id:
                    return u
                if not wv_id and u.get("student_id") == student_id \
                        and u.get("action") == action:
                    return u
        return None

    # ---- 交接 ----------------------------------------------------------
    def handover(self, cid: str, from_mentor_id: str, to_mentor_id: str,
                 at: str, transferred_segments: list[str],
                 open_items: list[dict] | None = None, note: str = "") -> dict:
        rec = {
            "handover_id": f"HANDOVER-{cid[-3:]}",
            "course_id": cid, "at": at,
            "from_mentor_id": from_mentor_id, "to_mentor_id": to_mentor_id,
            "transferred_segments": transferred_segments,
            "open_items": open_items or [],
            "rule": "重叠窗口内动作按所属课段归因；段边界 HANDOVER 生效，不双担不留空",
            "note": note,
        }
        atomic_write(self._course_file(cid, "handover.json"), rec)
        self._append_course_event(cid, "HANDOVER", rec)
        return rec

    # ---- 课段生命周期 --------------------------------------------------
    def start_segment(self, cid: str, segment_id: str, at: str) -> None:
        course = self.get_course(cid)
        course["segment_state"][segment_id] = "OPEN"
        course["status"] = "RUNNING"
        self._save_course(course)
        self._append_course_event(cid, "SEGMENT_STARTED",
                                  {"segment_id": segment_id, "at": at})

    def close_segment(self, cid: str, segment_id: str, at: str) -> None:
        course = self.get_course(cid)
        course["segment_state"][segment_id] = "CLOSED"
        self._save_course(course)
        self._append_course_event(cid, "SEGMENT_CLOSED",
                                  {"segment_id": segment_id, "at": at})

    def complete_course(self, cid: str, at: str) -> dict:
        course = self.get_course(cid)
        course["status"] = "COMPLETED"
        course["completed_at"] = at
        self._save_course(course)
        self._append_course_event(cid, "COURSE_COMPLETED", {"at": at})
        return course

    # ---- 开课许可 ------------------------------------------------------
    def issue_permit(self, cid: str, at: str, registry: ProofRegistry) -> dict:
        course = self.get_course(cid)
        existing = self._course_file(cid, "permit.json")
        if os.path.exists(existing):
            return read_json(existing)

        problems: list[str] = []
        roster = self.roster(cid)
        consents = self.consents(cid)
        practitioners = [e for e in roster if e["role_planned"] == "PRACTITIONER"]
        if not roster:
            problems.append("实到名册为空")
        if not any(e.get("attended") for e in roster):
            problems.append("无实到学员（签到名册为空）")

        # 闸门一：家长同意的操作内容覆盖每位上手学员的课表动作
        for e in practitioners:
            c = consents.get(e["student_id"])
            if not c:
                problems.append(f"学员 {e['student_id']} 无家长同意记录")
                continue
            granted = set(c.get("granted_actions", []))
            missing = [a for a in course["plan_actions"] if a not in granted]
            if missing:
                problems.append(
                    f"学员 {e['student_id']} 的家长同意未覆盖操作 {missing}")

        # 闸门二：可上台教具存在、就绪且支撑课表动作
        staged = course["staged_aids"]
        for aid in staged:
            meta = AIDS.get(aid)
            if meta is None:
                problems.append(f"上台教具 {aid} 不在教具台账")
            elif not meta["stage_ready"]:
                problems.append(f"教具 {aid} 未达可上台状态（stage_ready=false）")
        for action in course["plan_actions"]:
            if not any(action in AIDS[a]["actions"] for a in staged if a in AIDS):
                problems.append(f"课表动作 {action} 没有任何已上台教具支撑")

        # 闸门三：每个课段的每个计划动作都有当前委托且签认范围覆盖的导师
        segment_responsibility: dict[str, dict] = {}
        for seg in course["segments"]:
            sid = seg["segment_id"]
            segment_responsibility[sid] = {"label": seg["label"], "actions": {}}
            for action in seg.get("actions", course["plan_actions"]):
                sandbox_aid = self._staged_sandbox_for(course, action)
                try:
                    res = self.resolve_mentor(cid, sid, action, sandbox_aid, at)
                    segment_responsibility[sid]["actions"][action] = {
                        "mentor_id": res["mentor_id"],
                        "delegation_id": res["delegation_id"],
                    }
                except HandsOnDenied as e:
                    problems.append(f"段 {sid} 动作 {action}：{e.message}")

        if problems:
            self._append_course_event(cid, "PERMIT_REJECTED",
                                      {"at": at, "problems": problems})
            raise PermitRejected("开课许可闸门不成立：" + "；".join(problems))

        # 闸门四（学员级资格快照；个人资格不足不阻却整课，但逐动作登记时拦截）
        clearance = {}
        for e in roster:
            sid = e["student_id"]
            if e["role_planned"] == "OBSERVER":
                clearance[sid] = {"role": "OBSERVER", "actions": {}}
                continue
            clearance[sid] = {"role": "PRACTITIONER", "actions": {}}
            for action in course["plan_actions"]:
                sandbox_aid = self._staged_sandbox_for(course, action)
                elig = registry.eligibility(sid, action, sandbox_aid)
                clearance[sid]["actions"][action] = {
                    "cleared": elig["cleared"], "basis": elig["basis"],
                    "reasons": elig["reasons"],
                    "snapshot_at": at,
                }

        permit = {
            "permit_id": f"PERMIT-{cid}",
            "course_id": cid,
            "issued_at": at,
            "status": "ISSUED",
            "course_title": course["title"],
            "date": course["date"],
            "plan_actions": course["plan_actions"],
            "staged_aids": staged,
            "segment_responsibility": segment_responsibility,
            "student_clearance": clearance,
            "gates_passed": ["parent_consent", "attendance_roster",
                             "stage_ready_aids", "current_delegation",
                             "mentor_signer_scope"],
            "boundary_rules": ["transfer", "renewal", "started", "late_proof",
                              "handover_overlap", "observer"],
            "digest": digest({"course_id": cid, "at": at,
                              "segment_responsibility": segment_responsibility}),
        }
        atomic_write(existing, permit)
        course["status"] = "PERMIT_ISSUED"
        self._save_course(course)
        self._append_course_event(cid, "PERMIT_ISSUED", {
            "permit_id": permit["permit_id"], "at": at,
            "digest": permit["digest"],
            "segment_responsibility": segment_responsibility,
        })
        return permit

    def _staged_sandbox_for(self, course: dict, action: str) -> str:
        """选支撑该动作的、已上台的沙盘教具（优先新版）。"""
        sandboxes = [a for a in course["staged_aids"]
                      if a in AIDS and AIDS[a]["kind"] == "sandbox"
                      and action in AIDS[a]["actions"]]
        if not sandboxes:
            raise CourseDeskError(f"动作 {action} 无上台沙盘教具")
        sandboxes.sort(key=lambda a: 0 if AIDS[a]["version"] == "new" else 1)
        return sandboxes[0]

    # ---- 课程入口：具名上手登记（唯一入口，逐闸 fail-closed） -----------
    def register_hands_on(self, cid: str, student_id: str, segment_id: str,
                         action: str, aids_used: list[str], performed_at: str,
                         responsible_mentor_id: str | None = None,
                         registry: ProofRegistry | None = None,
                         cited_proof_ids: list[str] | None = None,
                         watch_verification_id: str | None = None,
                         note: str = "") -> dict:
        course = self.get_course(cid)
        permit_path = self._course_file(cid, "permit.json")
        if not os.path.exists(permit_path):
            self._deny(cid, student_id, segment_id, action, "NO_PERMIT",
                      "课程尚未办出开课许可，不能登记上手")
        permit = read_json(permit_path)
        if course.get("status") == "COMPLETED":
            self._deny(cid, student_id, segment_id, action, "COURSE_CLOSED",
                      "课程已结束，不再登记新的具名上手")
        if course["segment_state"].get(segment_id) != "OPEN":
            self._deny(cid, student_id, segment_id, action, "SEGMENT_NOT_OPEN",
                      f"课段 {segment_id} 状态为 {course['segment_state'].get(segment_id)}，"
                      "须在段开启后、闭合前登记")

        entry = next((e for e in self.roster(cid) if e["student_id"] == student_id), None)
        if entry is None:
            self._deny(cid, student_id, segment_id, action, "NOT_ROSTERED",
                      f"学员 {student_id} 不在实到名册")
        if not entry.get("attended"):
            self._deny(cid, student_id, segment_id, action, "NOT_ATTENDED",
                      f"学员 {student_id} 无实到签到")
        if entry["role_planned"] == "OBSERVER":
            self._deny(cid, student_id, segment_id, action, "OBSERVER_IDENTITY",
                      f"{student_id} 名册身份为观察者：实际未上手者保持观察者身份，"
                      "课程入口不得登记为具名上手；确需上手须先变更名册并补家长同意",
                      exc=ObserverIdentityError)

        if action not in course["plan_actions"]:
            self._deny(cid, student_id, segment_id, action, "ACTION_NOT_PLANNED",
                      f"动作 {action} 不在本课操作内容 {course['plan_actions']}")

        granted = set(self.consents(cid).get(student_id, {}).get("granted_actions", []))
        if action not in granted:
            self._deny(cid, student_id, segment_id, action, "CONSENT_DENIED",
                      f"家长同意的操作内容不含 {action}（同意范围：{sorted(granted)}）")

        if not aids_used:
            self._deny(cid, student_id, segment_id, action, "AID_RECORD_INCOMPLETE",
                      "具名上手必须记录实际用过的教具")
        sandbox_aids = []
        for aid in aids_used:
            meta = AIDS.get(aid)
            if meta is None:
                self._deny(cid, student_id, segment_id, action, "AID_UNKNOWN",
                          f"教具 {aid} 不在台账")
            if not meta["stage_ready"]:
                self._deny(cid, student_id, segment_id, action, "AID_NOT_STAGE_READY",
                          f"教具 {aid} 未达可上台状态")
            if aid not in course["staged_aids"]:
                self._deny(cid, student_id, segment_id, action, "AID_NOT_STAGED",
                          f"教具 {aid} 未列入本课可上台清单 {course['staged_aids']}")
            if action not in meta["actions"]:
                self._deny(cid, student_id, segment_id, action, "AID_ACTION_MISMATCH",
                          f"教具 {aid} 不支撑动作 {action}")
            if meta["kind"] == "sandbox":
                sandbox_aids.append(aid)
        if len(sandbox_aids) != 1:
            self._deny(cid, student_id, segment_id, action, "SANDBOX_AID_REQUIRED",
                      f"每次具名上手须指定唯一沙盘教具，得到 {sandbox_aids}")
        sandbox_aid = sandbox_aids[0]

        # 能力端资格（撤证/转用/迟到证明都在这一层判定）
        elig = None
        if registry is not None:
            elig = registry.eligibility(student_id, action, sandbox_aid)
            if not elig["cleared"]:
                self._deny(cid, student_id, segment_id, action, "ELIGIBILITY_DENIED",
                          "能力资格不成立：" + "；".join(elig["reasons"]),
                          detail={"reasons": elig["reasons"],
                                  "cited_proof_ids": cited_proof_ids or []})

        # 课段当前委托 + 签认范围 → 实际担责导师
        try:
            resp = self.resolve_mentor(cid, segment_id, action, sandbox_aid,
                                        performed_at, responsible_mentor_id)
        except DelegationError as e:
            self._deny(cid, student_id, segment_id, action, "DELEGATION_NOT_CURRENT",
                      e.message, exc=DelegationError)

        # 迟到的局部证明（许可快照之后入库）必须有看教复验
        cited_proof_ids = cited_proof_ids or []
        late_ids = []
        if registry is not None and permit.get("issued_at"):
            for pid in cited_proof_ids:
                ingested = registry.proof_ingested_at(pid)
                if ingested and ingested > permit["issued_at"]:
                    late_ids.append(pid)
        wv = None
        if watch_verification_id:
            wv = self.find_watch_verification(cid, student_id, action,
                                               watch_verification_id)
            if wv is None:
                self._deny(cid, student_id, segment_id, action,
                          "WATCH_VERIFICATION_NOT_FOUND",
                          f"看教复验 {watch_verification_id} 不存在或不匹配")
        elif late_ids:
            wv = self.find_watch_verification(cid, student_id, action)
            if wv is None:
                self._deny(cid, student_id, segment_id, action,
                          "WATCH_REQUIRED_FOR_LATE_PROOF",
                          f"依据的迟到局部证明 {late_ids} 晚于开课许可快照 "
                          f"{permit['issued_at']} 入库，须先在看教段完成 WATCH_VERIFIED "
                          "复验，才能经课程入口登记具名上手",
                          detail={"late_proof_ids": late_ids})

        # 全部闸门通过 → 写具名上手记录
        existing = self.list_hands_on(cid)
        seq = len(existing) + 1
        rid = f"HO-{cid[-3:]}-{student_id}-{action.split('-')[-1]}-{seq:02d}"
        source_practices = []
        if registry is not None:
            for pid in cited_proof_ids:
                try:
                    p = registry.load_proof(pid)
                    sp = p.get("source", {}).get("practice_id")
                    if sp and sp not in source_practices:
                        source_practices.append(sp)
                except KeyError:
                    pass
        record = {
            "record_id": rid,
            "record_type": "NAMED_HANDS_ON",
            "course_id": cid,
            "student_id": student_id,
            "student_name": STUDENTS[student_id]["name"],
            "segment_id": segment_id,
            "action": action,
            "aids_used": aids_used,
            "sandbox_aid": sandbox_aid,
            "performed_at": performed_at,
            "responsible_mentor_id": resp["mentor_id"],
            "responsible_delegation_id": resp["delegation_id"],
            "verifying_mentor_id": wv["mentor_id"] if wv else None,
            "watch_verification_id": wv["wv_id"] if wv else None,
            "basis_proof_ids": cited_proof_ids,
            "eligibility_basis": elig["basis"] if elig else None,
            "source_practice_ids": source_practices,
            "late_proof_handled": bool(late_ids),
            "note": note,
            "registered_at": now_ts(),
            "status": "REGISTERED",
        }
        record["digest"] = digest({k: v for k, v in record.items() if k != "digest"})
        path = self._course_file(cid, os.path.join("hands_on", f"{rid}.json"))
        ensure_dir(os.path.dirname(path))
        atomic_write(path, record)
        self._append_course_event(cid, "HANDS_ON_REGISTERED", {
            "record_id": rid, "student_id": student_id, "segment_id": segment_id,
            "action": action, "responsible_mentor_id": record["responsible_mentor_id"],
            "verifying_mentor_id": record["verifying_mentor_id"],
            "digest": record["digest"],
        })
        # 回写名册投影：哪些学员确实上手
        roster_path = self._course_file(cid, "roster.json")
        data = read_json(roster_path)
        for e in data["entries"]:
            if e["student_id"] == student_id:
                e["hands_on_record_ids"].append(rid)
        atomic_write(roster_path, data)
        return record

    def _deny(self, cid: str, student_id: str, segment_id: str, action: str,
              code: str, message: str, detail: dict | None = None,
              exc: type[HandsOnDenied] = HandsOnDenied) -> None:
        self._append_course_event(cid, "HANDS_ON_DENIED", {
            "student_id": student_id, "segment_id": segment_id, "action": action,
            "code": code, "message": message, "detail": detail or {},
            "ts": now_ts(),
        })
        raise exc(code, message)

    # ---- 查询 / 报告 ---------------------------------------------------
    def list_hands_on(self, cid: str) -> list[dict]:
        hdir = self._course_file(cid, "hands_on")
        if not os.path.isdir(hdir):
            return []
        out = []
        for fname in sorted(os.listdir(hdir)):
            if fname.endswith(".json"):
                out.append(read_json(os.path.join(hdir, fname)))
        return out

    def denials(self, cid: str) -> list[dict]:
        return [e for e in self.events(cid) if e["type"] == "HANDS_ON_DENIED"]

    def report(self, cid: str) -> dict:
        course = self.get_course(cid)
        permit = None
        ppath = self._course_file(cid, "permit.json")
        if os.path.exists(ppath):
            permit = read_json(ppath)
        roster = self.roster(cid)
        records = self.list_hands_on(cid)
        by_student: dict[str, list[dict]] = {}
        for r in records:
            by_student.setdefault(r["student_id"], []).append(r)
        final_roster = []
        for e in roster:
            recs = by_student.get(e["student_id"], [])
            if e["role_planned"] == "OBSERVER" and not recs:
                final_identity = "OBSERVER"  # 实际未上手的观察者保持本来身份
            elif recs:
                final_identity = "PRACTITIONER"
            else:
                final_identity = e["role_planned"]
            final_roster.append({
                "student_id": e["student_id"],
                "student_name": STUDENTS[e["student_id"]]["name"],
                "planned_role": e["role_planned"],
                "attended": e.get("attended", False),
                "booking_id": e["booking_id"],
                "final_identity": final_identity,
                "hands_on_actions": sorted({r["action"] for r in recs}),
                "hands_on_records": [
                    {"record_id": r["record_id"], "segment_id": r["segment_id"],
                     "action": r["action"], "responsible_mentor_id": r["responsible_mentor_id"],
                     "verifying_mentor_id": r["verifying_mentor_id"],
                     "performed_at": r["performed_at"],
                     "basis_proof_ids": r["basis_proof_ids"],
                     "source_practice_ids": r["source_practice_ids"]}
                    for r in recs],
            })
        handover = None
        hpath = self._course_file(cid, "handover.json")
        if os.path.exists(hpath):
            handover = read_json(hpath)
        return {
            "course_id": cid,
            "title": course["title"],
            "date": course["date"],
            "status": course["status"],
            "permit_id": permit["permit_id"] if permit else None,
            "permit_status": permit["status"] if permit else None,
            "issued_at": permit["issued_at"] if permit else None,
            "segment_state": course["segment_state"],
            "segment_responsibility": permit["segment_responsibility"] if permit else None,
            "final_roster": final_roster,
            "hands_on_count": len(records),
            "hands_on": records,
            "denials": [{"code": d.get("code"), "student_id": d.get("student_id"),
                         "action": d.get("action"), "message": d.get("message")}
                        for d in self.denials(cid)],
            "watch": self.watch_state(cid),
            "handover": handover,
            "chain_problems": self.verify_course_chain(cid),
        }
