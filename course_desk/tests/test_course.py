"""课程台 / 沙盘带教系统的安全不变量单元测试。

运行：python3 -m unittest course_desk.tests.test_course -v
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from course_desk.codec import read_json
from course_desk.course import CourseDesk
from course_desk.capability import ProofRegistry, build_proof
from course_desk.domain import (
    ACT_BASIC,
    ACT_ADV,
    COURSE_1,
    COURSE_2,
    HandsOnDenied,
    ObserverIdentityError,
    PermitRejected,
    ProofRejected,
    RegistrationRejected,
    WatchHoursExhausted,
)
from course_desk.evidence import (
    LegacyArchive,
    audit_sandbox_claim,
    register_from_audit,
    submit_merged_claim,
)
from course_desk.inspector import verify_runtime

JIA_BASIC_2 = "PROOF-JIA-BASIC-SETUP-PRAC-0712"
JIA_ADV_2 = "PROOF-JIA-ADV-DISPATCH-PRAC-0712"

LIN_SCOPE = [
    {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
    {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
]
ZHOU_SCOPE = [
    {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
    {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
]


def jia_world(root: str):
    """建好旧档审计 + 甲的带教登记 + 转用续签链。"""
    archive = LegacyArchive(root).seed()
    audit = audit_sandbox_claim(archive)
    reg = ProofRegistry(root)
    register_from_audit(reg, archive, audit)
    reg.confirm_transfer(
        transfer_id="XFER-JIA-BASIC-N2", holder_id="S-JIA",
        cert_id="CERT-OLD-TRIAL-JIA", action=ACT_BASIC,
        from_aid="AID-SBX-07", to_aid="AID-SBX-N2", confirmed_by="CAP-BOARD",
        mapping_note="基础动作等价转用", valid_until="2027-06-01T00:00:00+08:00",
        at="2026-12-01T10:00:00+08:00")
    reg.renew_qualification(
        qualification_id="QUAL-JIA-BASIC-N2", holder_id="S-JIA", action=ACT_BASIC,
        via_transfer_id="XFER-JIA-BASIC-N2", new_aid="AID-SBX-N2",
        valid_until="2027-06-01T00:00:00+08:00", at="2026-12-01T10:05:00+08:00")
    return archive, audit, reg


def make_proof(reg, pid, holder, action, *, ingested="2026-11-24T18:00:00+08:00",
               signer="M-LIN", scope=None, practice="PRAC-YI-NEW-1",
               aids=None, sandbox="AID-SBX-N2"):
    aids = aids or (["AID-SBX-N2", "AID-CARDS-3"] if action == ACT_ADV
                    else ["AID-SBX-N2"])
    p = build_proof(
        proof_id=pid, holder_id=holder,
        source={"kind": "practice", "practice_id": practice,
                "assignment_id": "ASG-NEW-02", "slip_id": f"SLIP-{practice}"},
        aids_used=aids,
        action_records=[{"action": action, "status": "DONE", "sandbox_aid": sandbox,
                         "recheck": {"recheck_id": f"RC-{pid}", "result": "PASSED",
                                     "ts": "2026-11-24T11:40:00+08:00"}}],
        signoffs=[{"mentor_id": signer, "signed_at": "2026-11-24T11:40:00+08:00",
                   "role": "practice_signer", "scope": scope or LIN_SCOPE}],
        ingested_at=ingested)
    return reg.register_proof(p, at=ingested)


class LegacyAuditTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cd-test-")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_per_action_recognition_answers_which_practice(self):
        archive = LegacyArchive(self.root).seed()
        audit = audit_sandbox_claim(archive)
        adv = next(r for r in audit["recognition"] if r["action"] == ACT_ADV)
        basic = next(r for r in audit["recognition"] if r["action"] == ACT_BASIC)
        self.assertEqual(adv["recognized_practice_ids"], ["PRAC-0712"])
        self.assertEqual(basic["recognized_practice_ids"], ["PRAC-0711", "PRAC-0712"])
        self.assertEqual(len(audit["completed_requisitions"]), 2)

    def test_merged_claim_with_pending_recheck_rejected(self):
        archive = LegacyArchive(self.root).seed()
        reg = ProofRegistry(self.root)
        with self.assertRaises(RegistrationRejected) as cm:
            submit_merged_claim(reg, archive, {
                "registration_id": "REG-BAD", "holder_id": "S-JIA",
                "practices": ["PRAC-0711", "PRAC-0712"],
                "actions": [ACT_BASIC, ACT_ADV],
                "basis_slip_ids": ["SLIP-SBX07-JIA-1"]})
        self.assertIn("RC-0711-ADV", str(cm.exception))

    def test_manifest_tamper_detected(self):
        archive = LegacyArchive(self.root).seed()
        self.assertEqual(archive.verify_manifest(), [])
        target = os.path.join(self.root, "legacy", "slips", "SLIP-SBX07-JIA-1.json")
        os.chmod(target, 0o644)
        data = read_json(target)
        data["status"] = "FORGED"
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        problems = archive.verify_manifest()
        self.assertTrue(any("哈希不符" in p for p in problems))


class ProofRegistryTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cd-test-")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_proof_requires_traceable_source_scope_and_passed_recheck(self):
        reg = ProofRegistry(self.root)
        # 无来源练习
        p = build_proof(proof_id="P1", holder_id="S-YI", source={"kind": "practice"},
                        aids_used=["AID-SBX-N2"],
                        action_records=[{"action": ACT_BASIC, "status": "DONE",
                                         "sandbox_aid": "AID-SBX-N2",
                                         "recheck": {"recheck_id": "R1", "result": "PASSED"}}],
                        signoffs=[{"mentor_id": "M-LIN", "scope": LIN_SCOPE}])
        with self.assertRaises(ProofRejected):
            reg.register_proof(p)
        # 待证复检不得入账
        p2 = build_proof(proof_id="P2", holder_id="S-YI",
                         source={"kind": "practice", "practice_id": "P-X"},
                         aids_used=["AID-SBX-N2"],
                         action_records=[{"action": ACT_BASIC, "status": "DONE",
                                          "sandbox_aid": "AID-SBX-N2",
                                          "recheck": {"recheck_id": "R2", "result": "PENDING_PROOF"}}],
                         signoffs=[{"mentor_id": "M-LIN", "scope": LIN_SCOPE}])
        with self.assertRaises(ProofRejected):
            reg.register_proof(p2)

    def test_revocation_is_append_only_and_countable(self):
        _a, _u, reg = jia_world(self.root)
        self.assertEqual(len(reg.revocation_events()), 0)
        reg.revoke_proof(JIA_ADV_2, reason="arm1", at="2026-12-06T18:00:00+08:00")
        reg.revoke_proof(JIA_ADV_2, reason="duplicate", at="2026-12-06T19:00:00+08:00")
        self.assertEqual(len(reg.revocation_events()), 1)  # 重复撤证幂等不追加
        self.assertTrue(reg.is_revoked(JIA_ADV_2))
        self.assertFalse(reg.is_revoked(JIA_BASIC_2))
        self.assertEqual(reg.integrity_problems(), [])

    def test_advanced_action_not_transferable(self):
        _a, _u, reg = jia_world(self.root)
        with self.assertRaises(ProofRejected):
            reg.confirm_transfer(
                transfer_id="X-BAD", holder_id="S-JIA", cert_id="C",
                action=ACT_ADV, from_aid="AID-SBX-07", to_aid="AID-SBX-N2",
                confirmed_by="B", mapping_note="x",
                valid_until="2027-01-01T00:00:00+08:00")
        self.assertFalse(reg.eligibility("S-JIA", ACT_ADV, "AID-SBX-N2")["cleared"])
        self.assertTrue(reg.eligibility("S-JIA", ACT_BASIC, "AID-SBX-N2")["cleared"])

    def test_chain_tamper_detected(self):
        _a, _u, reg = jia_world(self.root)
        with open(reg.chain_path, "a", encoding="utf-8") as f:
            f.write('{"type": "FORGED", "seq": 99}\n')
        self.assertTrue(reg.verify_chain())


class CoursePlatformTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cd-test-")
        self.desk = CourseDesk(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_permit_rejected_when_aid_not_stage_ready(self):
        self.desk.seed_domain_course(COURSE_1)
        course = self.desk.get_course(COURSE_1)
        course["staged_aids"].append("AID-SBX-BROKEN")
        from course_desk.codec import atomic_write
        atomic_write(self.desk._course_file(COURSE_1, "course.json"), course)
        reg = ProofRegistry(self.root)
        with self.assertRaises(PermitRejected):
            self.desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)

    def test_permit_rejected_without_segment_delegation(self):
        self.desk.seed_domain_course(COURSE_1)
        os.remove(os.path.join(self.root, "course", "delegations",
                               "DELEG-101-ZHOU-S2.json"))
        reg = ProofRegistry(self.root)
        with self.assertRaises(PermitRejected):
            self.desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)

    def test_observer_keeps_identity_through_course_entry(self):
        self.desk.seed_domain_course(COURSE_1)
        reg = ProofRegistry(self.root)
        permit = self.desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)
        self.assertEqual(permit["status"], "ISSUED")
        self.desk.start_segment(COURSE_1, "SEG-1", "2026-12-07T09:00:00+08:00")
        with self.assertRaises(ObserverIdentityError) as cm:
            self.desk.register_hands_on(
                COURSE_1, "S-BING", "SEG-1", ACT_BASIC, ["AID-SBX-N2"],
                "2026-12-07T09:05:00+08:00", responsible_mentor_id="M-CHEN", registry=reg)
        self.assertEqual(cm.exception.code, "OBSERVER_IDENTITY")
        role = next(e for e in self.desk.roster(COURSE_1) if e["student_id"] == "S-BING")
        self.assertEqual(role["role_planned"], "OBSERVER")
        report = self.desk.report(COURSE_1)
        row = next(r for r in report["final_roster"] if r["student_id"] == "S-BING")
        self.assertEqual(row["final_identity"], "OBSERVER")
        self.assertEqual(row["hands_on_records"], [])

    def test_arm1_revocation_propagates_to_course_entry(self):
        _a, _u, reg = jia_world(self.root)
        self.desk.seed_domain_course(COURSE_1)
        reg.revoke_proof(JIA_ADV_2, reason="arm1", at="2026-12-06T18:00:00+08:00")
        self.desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)
        self.desk.start_segment(COURSE_1, "SEG-1", "2026-12-07T09:00:00+08:00")
        rec = self.desk.register_hands_on(
            COURSE_1, "S-JIA", "SEG-1", ACT_BASIC, ["AID-SBX-N2", "AID-METER-1"],
            "2026-12-07T09:20:00+08:00", responsible_mentor_id="M-CHEN", registry=reg,
            cited_proof_ids=[JIA_BASIC_2])
        self.assertEqual(rec["responsible_mentor_id"], "M-CHEN")
        self.desk.close_segment(COURSE_1, "SEG-1", "2026-12-07T10:30:00+08:00")
        self.desk.start_segment(COURSE_1, "SEG-2", "2026-12-07T10:45:00+08:00")
        with self.assertRaises(HandsOnDenied) as cm:
            self.desk.register_hands_on(
                COURSE_1, "S-JIA", "SEG-2", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
                "2026-12-07T11:20:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
                cited_proof_ids=[JIA_ADV_2])
        self.assertEqual(cm.exception.code, "ELIGIBILITY_DENIED")
        report = self.desk.report(COURSE_1)
        jia = next(r for r in report["final_roster"] if r["student_id"] == "S-JIA")
        self.assertEqual(jia["hands_on_actions"], [ACT_BASIC])
        self.assertEqual(len(reg.revocation_events()), 1)

    def test_arm2_narrow_delegation_late_proof_watch_and_handover(self):
        reg = ProofRegistry(self.root)
        make_proof(reg, "PROOF-YI-BASIC", "S-YI", ACT_BASIC,
                   ingested="2026-11-24T18:00:00+08:00",
                   aids=["AID-SBX-N2", "AID-METER-1"])
        self.desk.seed_domain_course(COURSE_2)
        self.desk.narrow_delegation("DELEG-202-LIN", ["SEG-1"],
                                    "临时退课收窄", at="2026-12-08T08:10:00+08:00")
        self.desk.add_delegation({
            "delegation_id": "DELEG-202-ZHOU-S2", "course_id": COURSE_2,
            "mentor_id": "M-ZHOU", "segments": ["SEG-2"],
            "action_scope": [ACT_BASIC, ACT_ADV], "aid_scope": ["AID-SBX-N2", "AID-CARDS-3"],
            "valid_from": "2026-12-08T10:45:00+08:00", "valid_to": "2026-12-08T12:15:00+08:00",
            "kind": "replacement"})
        self.desk.assign_watch(COURSE_2, "SEG-1", "M-ZHOU", 1.0, "验证+换人",
                               assignment_id="WATCH-202-ZHOU", at="2026-12-08T08:20:00+08:00")
        permit = self.desk.issue_permit(COURSE_2, at="2026-12-08T08:58:00+08:00", registry=reg)
        self.assertFalse(permit["student_clearance"]["S-YI"]["actions"][ACT_ADV]["cleared"])

        self.desk.start_segment(COURSE_2, "SEG-1", "2026-12-08T09:00:00+08:00")
        self.desk.register_hands_on(
            COURSE_2, "S-YI", "SEG-1", ACT_BASIC, ["AID-SBX-N2"],
            "2026-12-08T09:35:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
            cited_proof_ids=["PROOF-YI-BASIC"])

        # 迟到的进阶局部证明（许可快照之后）
        make_proof(reg, "PROOF-YI-ADV-LATE", "S-YI", ACT_ADV,
                   ingested="2026-12-08T10:31:00+08:00")
        with self.assertRaises(HandsOnDenied) as cm:
            self.desk.register_hands_on(
                COURSE_2, "S-YI", "SEG-1", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
                "2026-12-08T10:32:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
                cited_proof_ids=["PROOF-YI-ADV-LATE"])
        self.assertEqual(cm.exception.code, "WATCH_REQUIRED_FOR_LATE_PROOF")

        wv = self.desk.verify_watch(COURSE_2, "SEG-1", "M-ZHOU", "S-YI", ACT_ADV,
                                    at="2026-12-08T10:33:00+08:00", hours=1.0)
        with self.assertRaises(WatchHoursExhausted):
            self.desk.verify_watch(COURSE_2, "SEG-1", "M-ZHOU", "S-JI", ACT_ADV,
                                   at="2026-12-08T10:34:00+08:00", hours=1.0)
        ho_s1 = self.desk.register_hands_on(
            COURSE_2, "S-YI", "SEG-1", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
            "2026-12-08T10:38:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
            cited_proof_ids=["PROOF-YI-ADV-LATE"], watch_verification_id=wv["wv_id"])
        self.assertEqual(ho_s1["verifying_mentor_id"], "M-ZHOU")

        self.desk.handover(COURSE_2, "M-LIN", "M-ZHOU", "2026-12-08T10:45:00+08:00",
                           transferred_segments=["SEG-2"])
        self.desk.close_segment(COURSE_2, "SEG-1", "2026-12-08T10:45:00+08:00")
        self.desk.start_segment(COURSE_2, "SEG-2", "2026-12-08T10:45:00+08:00")
        ho_s2 = self.desk.register_hands_on(
            COURSE_2, "S-YI", "SEG-2", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
            "2026-12-08T11:25:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
            cited_proof_ids=["PROOF-YI-ADV-LATE"], watch_verification_id=wv["wv_id"])
        self.assertEqual(ho_s2["responsible_mentor_id"], "M-ZHOU")

        # 交接后林岚不能再签后段
        with self.assertRaises(HandsOnDenied) as cm2:
            self.desk.register_hands_on(
                COURSE_2, "S-YI", "SEG-2", ACT_BASIC, ["AID-SBX-N2"],
                "2026-12-08T11:40:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
                cited_proof_ids=["PROOF-YI-BASIC"])
        self.assertEqual(cm2.exception.code, "DELEGATION_NOT_CURRENT")

        report = self.desk.report(COURSE_2)
        yi = next(r for r in report["final_roster"] if r["student_id"] == "S-YI")
        self.assertEqual(set(yi["hands_on_actions"]), {ACT_BASIC, ACT_ADV})
        self.assertEqual(len(yi["hands_on_records"]), 3)
        geng = next(r for r in report["final_roster"] if r["student_id"] == "S-GENG")
        self.assertEqual(geng["final_identity"], "OBSERVER")
        self.assertEqual(report["watch"]["segments"]["SEG-1"]["consumed_hours"], 1.0)

    def test_post_start_revocation_keeps_completed_fact_but_blocks_new(self):
        reg = ProofRegistry(self.root)
        make_proof(reg, "PROOF-YI-ADV", "S-YI", ACT_ADV,
                   ingested="2026-11-24T18:00:00+08:00")
        self.desk.seed_domain_course(COURSE_2)
        # 交接安排：林岚委托收窄到首段，周衡接后段（避免 SEG-2 双委托歧义）
        self.desk.narrow_delegation("DELEG-202-LIN", ["SEG-1"],
                                    "交接收窄", at="2026-12-08T08:10:00+08:00")
        self.desk.add_delegation({
            "delegation_id": "DELEG-202-ZHOU-S2", "course_id": COURSE_2,
            "mentor_id": "M-ZHOU", "segments": ["SEG-2"],
            "action_scope": [ACT_BASIC, ACT_ADV], "aid_scope": ["AID-SBX-N2", "AID-CARDS-3"],
            "valid_from": "2026-12-08T10:45:00+08:00", "valid_to": "2026-12-08T12:15:00+08:00",
            "kind": "replacement"})
        self.desk.issue_permit(COURSE_2, at="2026-12-08T08:58:00+08:00", registry=reg)
        self.desk.start_segment(COURSE_2, "SEG-1", "2026-12-08T09:00:00+08:00")
        rec = self.desk.register_hands_on(
            COURSE_2, "S-YI", "SEG-1", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
            "2026-12-08T09:40:00+08:00", responsible_mentor_id="M-LIN", registry=reg,
            cited_proof_ids=["PROOF-YI-ADV"])
        # 课中撤证：已登记的具名上手事实不可追溯改写
        reg.revoke_proof("PROOF-YI-ADV", reason="课后/课中复核撤证", at="2026-12-08T10:00:00+08:00")
        report = self.desk.report(COURSE_2)
        self.assertTrue(any(r["record_id"] == rec["record_id"] for r in report["hands_on"]))
        # 后段新登记引用被撤证据 -> 拦截
        self.desk.close_segment(COURSE_2, "SEG-1", "2026-12-08T10:30:00+08:00")
        self.desk.start_segment(COURSE_2, "SEG-2", "2026-12-08T10:45:00+08:00")
        with self.assertRaises(HandsOnDenied) as cm:
            self.desk.register_hands_on(
                COURSE_2, "S-YI", "SEG-2", ACT_ADV, ["AID-SBX-N2", "AID-CARDS-3"],
                "2026-12-08T11:00:00+08:00", responsible_mentor_id="M-ZHOU", registry=reg,
                cited_proof_ids=["PROOF-YI-ADV"])
        self.assertEqual(cm.exception.code, "ELIGIBILITY_DENIED")

    def test_runtime_verifier_detects_course_chain_tamper(self):
        _a, _u, reg = jia_world(self.root)
        self.desk.seed_domain_course(COURSE_1)
        self.desk.issue_permit(COURSE_1, at="2026-12-07T08:58:00+08:00", registry=reg)
        events = self.desk._course_file(COURSE_1, "events.jsonl")
        with open(events, "a", encoding="utf-8") as f:
            f.write('{"type": "FORGED_EVENT"}\n')
        result = verify_runtime(self.root)
        self.assertFalse(result["sound"])
        self.assertTrue(any("KC-2026-101" in p for p in result["problems"]))


if __name__ == "__main__":
    unittest.main()
