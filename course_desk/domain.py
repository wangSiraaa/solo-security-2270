"""题面世界的固定事实：动作目录、教具版本、导师签认范围、学员与课段时间表。

所有“规则边界”在本模块集中声明，库代码与 demo/测试共同引用，
避免演示脚本里各说各话：

1. 转用边界（TRANSFER_RULE）：旧式试用合格证上的动作，只有经能力委员会
   逐动作确认等价映射后，才可在新版沙盘上计为“资格具备”；转用只改资格，
   不替代任何一次课程内的真实上手。
2. 续签边界（RENEWAL_RULE）：导师委托按课段签发、到期即止；后段要有
   新的（续签/轮换/换人）委托记录才能担责，历史委托不自动延伸。
3. 已开课责任边界（STARTED_RULE）：开课许可签发后，撤证/收窄委托一律
   按课段边界向前生效；已闭合课段的责任归属与已登记的具名上手事实
   不可追溯改写，新登记才受新状态约束。
4. 迟到局部证明边界（LATE_PROOF_RULE）：许可快照之后才到的单动作证明，
   必须在唯一的看教工时段内由有签认范围的导师看教复验，方可经课程入口
   登记上手；看教工时一段一额，用完即止。
5. 交接重叠边界（HANDOVER_RULE）：交接在课段边界以 HANDOVER 事件生效；
   重叠窗口内的动作按其所属课段归因，课段委托范围是唯一判据，
   墙上时间重叠不产生双责任、也不留空责任。
6. 观察者身份边界（OBSERVER_RULE）：实到但从未上手者，名册最终身份保持
   OBSERVER；课程入口拒绝把观察者直接登记为上手。
"""
from __future__ import annotations

# ---- 沙盘版本与动作 -------------------------------------------------------
VERSION_OLD = "old-trial"   # 旧式试用版沙盘（甲的旧合格证对应版本）
VERSION_NEW = "new"         # 新版沙盘（甲转用目标 / 乙练习器材）
VERSION_UNIVERSAL = "universal"

ACT_BASIC = "ACT-BASIC-SETUP"     # 沙盘布设与校准（基础动作）
ACT_ADV = "ACT-ADV-DISPATCH"      # 多组进阶调度（进阶操作）

ACTION_CATALOG: dict[str, dict] = {
    ACT_BASIC: {
        "action": ACT_BASIC,
        "name": "沙盘布设与校准",
        "level": "basic",
        "versions": [VERSION_OLD, VERSION_NEW],
        # 题面：甲的一项动作经确认可转用新版沙盘
        "old_to_new_transferable": True,
    },
    ACT_ADV: {
        "action": ACT_ADV,
        "name": "多组进阶调度",
        "level": "advanced",
        "versions": [VERSION_OLD, VERSION_NEW],
        # 题面：另一个动作须再核——旧试用证的进阶动作不自动转用
        "old_to_new_transferable": False,
    },
}

# ---- 教具台账（可上台教具以 stage_ready + 课程 staged 双条件为准） ----------
AIDS: dict[str, dict] = {
    "AID-SBX-07": {
        "aid_id": "AID-SBX-07",
        "name": "沙盘 S7（旧式试用版，两次练习领用的同一件）",
        "kind": "sandbox",
        "version": VERSION_OLD,
        "stage_ready": True,
        "actions": [ACT_BASIC, ACT_ADV],
    },
    "AID-SBX-N2": {
        "aid_id": "AID-SBX-N2",
        "name": "沙盘 N2（新版）",
        "kind": "sandbox",
        "version": VERSION_NEW,
        "stage_ready": True,
        "actions": [ACT_BASIC, ACT_ADV],
    },
    "AID-METER-1": {
        "aid_id": "AID-METER-1",
        "name": "校准仪 M1",
        "kind": "meter",
        "version": VERSION_UNIVERSAL,
        "stage_ready": True,
        "actions": [ACT_BASIC],
    },
    "AID-CARDS-3": {
        "aid_id": "AID-CARDS-3",
        "name": "进阶推演卡组 C3",
        "kind": "cards",
        "version": VERSION_UNIVERSAL,
        "stage_ready": True,
        "actions": [ACT_ADV],
    },
    "AID-SBX-BROKEN": {
        "aid_id": "AID-SBX-BROKEN",
        "name": "沙盘 N3（送检中，不可上台）",
        "kind": "sandbox",
        "version": VERSION_NEW,
        "stage_ready": False,
        "actions": [ACT_BASIC, ACT_ADV],
    },
}

# ---- 导师与能力端签认者范围（资格范围，独立于课程当班委托） ---------------
MENTORS: dict[str, dict] = {
    "M-LIN": {
        "mentor_id": "M-LIN",
        "name": "林岚",
        "title": "资深带教导师",
        # 能力端签认范围：哪些教具/版本/动作她有权签认
        "signer_scope": [
            {"aid_id": "AID-SBX-07", "actions": [ACT_BASIC, ACT_ADV]},
            {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
            {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
        ],
    },
    "M-CHEN": {
        "mentor_id": "M-CHEN",
        "name": "陈砚",
        "title": "新版沙盘基础带教",
        "signer_scope": [
            {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC]},
            {"aid_id": "AID-METER-1", "actions": [ACT_BASIC]},
        ],
    },
    "M-ZHOU": {
        "mentor_id": "M-ZHOU",
        "name": "周衡",
        "title": "进阶操作认证导师",
        "signer_scope": [
            {"aid_id": "AID-SBX-N2", "actions": [ACT_BASIC, ACT_ADV]},
            {"aid_id": "AID-CARDS-3", "actions": [ACT_ADV]},
            {"aid_id": "AID-METER-1", "actions": [ACT_BASIC]},
        ],
    },
}

# ---- 学员与预约 -----------------------------------------------------------
STUDENTS: dict[str, dict] = {
    "S-JIA": {"student_id": "S-JIA", "name": "甲", "age_minor": True,
              "cert": "CERT-OLD-TRIAL-JIA", "cert_kind": "old-trial"},
    "S-WU": {"student_id": "S-WU", "name": "戊", "age_minor": True},
    "S-BING": {"student_id": "S-BING", "name": "丙", "age_minor": True},
    "S-YI": {"student_id": "S-YI", "name": "乙", "age_minor": True},
    "S-JI": {"student_id": "S-JI", "name": "己", "age_minor": True},
    "S-GENG": {"student_id": "S-GENG", "name": "庚", "age_minor": True},
}

# ---- 课号与课段时间表（两次实际开课，按课号核实） --------------------------
COURSE_1 = "KC-2026-101"   # 甲班：撤一项进阶证据臂
COURSE_2 = "KC-2026-202"   # 乙班：收窄当班导师委托臂

SEG_1 = "SEG-1"             # 首段：看教段（唯一一段含看教工时）
SEG_2 = "SEG-2"             # 后段：实做段

COURSES: dict[str, dict] = {
    COURSE_1: {
        "course_id": COURSE_1,
        "title": "沙盘实课·甲班（旧证转用与进阶再核）",
        "date": "2026-12-07",
        "plan_actions": [ACT_BASIC, ACT_ADV],
        "staged_aids": ["AID-SBX-N2", "AID-METER-1", "AID-CARDS-3"],
        "segments": [
            {"segment_id": SEG_1, "label": "首段·基础看教",
             "start": "2026-12-07T09:00:00+08:00",
             "end": "2026-12-07T10:30:00+08:00",
             "watch_hours": 0.0, "actions": [ACT_BASIC]},
            {"segment_id": SEG_2, "label": "后段·进阶实做",
             "start": "2026-12-07T10:45:00+08:00",
             "end": "2026-12-07T12:15:00+08:00",
             "watch_hours": 0.0, "actions": [ACT_ADV]},
        ],
        "roster": [
            {"student_id": "S-JIA", "role_planned": "PRACTITIONER",
             "booking_id": "BK-101-JIA", "booking_normal": True,
             "check_in": "2026-12-07T08:52:00+08:00"},
            {"student_id": "S-WU", "role_planned": "PRACTITIONER",
             "booking_id": "BK-101-WU", "booking_normal": True,
             "check_in": "2026-12-07T08:50:00+08:00"},
            {"student_id": "S-BING", "role_planned": "OBSERVER",
             "booking_id": "BK-101-BING-OBS", "booking_normal": True,
             "check_in": "2026-12-07T08:55:00+08:00"},
        ],
        "consents": {
            "S-JIA": {"guardian": "甲家长", "granted_actions": [ACT_BASIC, ACT_ADV],
                      "consent_id": "CONSENT-101-JIA"},
            "S-WU": {"guardian": "戊家长", "granted_actions": [ACT_BASIC, ACT_ADV],
                     "consent_id": "CONSENT-101-WU"},
            "S-BING": {"guardian": "丙家长", "granted_actions": [],
                       "consent_id": "CONSENT-101-BING",
                       "note": "家长仅同意旁听，未同意任何教具操作"},
        },
        "delegations": [
            {"delegation_id": "DELEG-101-CHEN-S1", "mentor_id": "M-CHEN",
             "segments": [SEG_1], "action_scope": [ACT_BASIC],
             "aid_scope": ["AID-SBX-N2", "AID-METER-1"],
             "valid_from": "2026-12-07T08:30:00+08:00",
             "valid_to": "2026-12-07T10:30:00+08:00",
             "kind": "planned-rotation",
             "note": "首段当班导师陈砚；后段委托到期不自动续签"},
            {"delegation_id": "DELEG-101-ZHOU-S2", "mentor_id": "M-ZHOU",
             "segments": [SEG_2], "action_scope": [ACT_BASIC, ACT_ADV],
             "aid_scope": ["AID-SBX-N2", "AID-CARDS-3", "AID-METER-1"],
             "valid_from": "2026-12-07T10:45:00+08:00",
             "valid_to": "2026-12-07T12:15:00+08:00",
             "kind": "planned-rotation",
             "note": "后段轮换周衡（首段之后可接不同导师）"},
        ],
    },
    COURSE_2: {
        "course_id": COURSE_2,
        "title": "沙盘实课·乙班（新版器材、临时退课与唯一看教段换人）",
        "date": "2026-12-08",
        "plan_actions": [ACT_BASIC, ACT_ADV],
        "staged_aids": ["AID-SBX-N2", "AID-CARDS-3"],
        "segments": [
            {"segment_id": SEG_1, "label": "首段·看教段（唯一验证+换人工时段）",
             "start": "2026-12-08T09:00:00+08:00",
             "end": "2026-12-08T10:30:00+08:00",
             "watch_hours": 1.0, "actions": [ACT_BASIC, ACT_ADV]},
            {"segment_id": SEG_2, "label": "后段·实做段",
             "start": "2026-12-08T10:45:00+08:00",
             "end": "2026-12-08T12:15:00+08:00",
             "watch_hours": 0.0, "actions": [ACT_BASIC, ACT_ADV]},
        ],
        "roster": [
            {"student_id": "S-YI", "role_planned": "PRACTITIONER",
             "booking_id": "BK-202-YI", "booking_normal": True,
             "check_in": "2026-12-08T08:51:00+08:00"},
            {"student_id": "S-JI", "role_planned": "PRACTITIONER",
             "booking_id": "BK-202-JI", "booking_normal": True,
             "check_in": "2026-12-08T08:48:00+08:00"},
            {"student_id": "S-GENG", "role_planned": "OBSERVER",
             "booking_id": "BK-202-GENG-OBS", "booking_normal": True,
             "check_in": "2026-12-08T08:56:00+08:00"},
        ],
        "consents": {
            "S-YI": {"guardian": "乙家长", "granted_actions": [ACT_BASIC, ACT_ADV],
                     "consent_id": "CONSENT-202-YI"},
            "S-JI": {"guardian": "己家长", "granted_actions": [ACT_BASIC, ACT_ADV],
                     "consent_id": "CONSENT-202-JI"},
            "S-GENG": {"guardian": "庚家长", "granted_actions": [],
                       "consent_id": "CONSENT-202-GENG",
                       "note": "家长仅同意旁听"},
        },
        # 初始委托：林岚带全程；开课前因临时退课被收窄到首段（arm2），
        # 周衡作为换人导师接后段，并在首段用唯一看教工时完成复验与交接。
        "delegations": [
            {"delegation_id": "DELEG-202-LIN", "mentor_id": "M-LIN",
             "segments": [SEG_1, SEG_2], "action_scope": [ACT_BASIC, ACT_ADV],
             "aid_scope": ["AID-SBX-N2", "AID-CARDS-3"],
             "valid_from": "2026-12-08T08:30:00+08:00",
             "valid_to": "2026-12-08T12:15:00+08:00",
             "kind": "original",
             "note": "乙的原导师，乙新版练习证明的签认者；当日临时退课"},
        ],
    },
}

# ---- 旧沙盘两次练习（题面开篇公案） ---------------------------------------
LEGACY_AID = "AID-SBX-07"
LEGACY_ASSIGNMENT = "ASG-SBX-07"
PRAC_JIA_1 = "PRAC-0711"   # 练习一：领用同一件 SBX-07，进阶复检仍待证
PRAC_JIA_2 = "PRAC-0712"   # 练习二：再次领用同一件 SBX-07，两项复检均成功

# ---- 自定义责任边界（供 README 与结论引用） --------------------------------
BOUNDARY_RULES = {
    "transfer": "转用逐动作确认：仅 ACT-BASIC 经 XFER-JIA-BASIC-N2 映射到新版；"
                "ACT-ADV 旧试用证不可转用，必须在新版上再核。转用只给资格，不给上手事实。",
    "renewal": "委托按课段签发、到期即止；KC-101 陈砚 SEG-1 委托到期不自动续到 SEG-2，"
               "后段由周衡的新委托担责。资格续签另出新版资格记录，旧证留史。",
    "started": "许可签发后的撤证/收窄按课段边界向前生效；已闭合课段的责任与具名上手"
               "不可追溯改写，撤证只阻断此后新登记与未发许可。",
    "late_proof": "许可快照后到的单动作（局部）证明，须在看教段内经有签认范围的导师"
                  "看教复验（WATCH_VERIFIED），才可经课程入口登记具名上手；看教工时一段一额。",
    "handover_overlap": "交接以 HANDOVER 事件在段边界生效；重叠窗口内动作按所属课段归因，"
                        "课段委托范围为唯一判据，不归墙上时钟、不双担、不留空。",
    "observer": "实到未上手者最终身份保持 OBSERVER；课程入口拒绝观察者登记上手。",
    "evidence_chain": "正式领物签条只证明模拟领用发生；导师到场只证明人在；"
                     "二者都不能替代逐动作成功复检与具名操作证明。",
}


class CourseDeskError(Exception):
    """课程台业务错误基类。"""


class PermitRejected(CourseDeskError):
    """开课许可前置闸门不成立（fail-closed）。"""


class HandsOnDenied(CourseDeskError):
    """课程入口登记具名上手被拒；code 为机器可读原因码。

    既可 ``HandsOnDenied("CODE", "说明")``，也可由子类以单条消息抛出，
    原因码取子类的 default_code。
    """

    default_code = "HANDS_ON_DENIED"

    def __init__(self, code: str, message: str | None = None):
        if message is None:
            message = code
            code = self.default_code
        super().__init__(message)
        self.code = code
        self.message = message


class DelegationError(HandsOnDenied):
    """课段委托/责任导师解析失败。"""

    default_code = "DELEGATION_NOT_CURRENT"


class ObserverIdentityError(HandsOnDenied):
    default_code = "OBSERVER_IDENTITY"


class WatchHoursExhausted(CourseDeskError):
    """看教工时额度用尽。"""


class ProofRejected(CourseDeskError):
    """具名操作证明登记被拒（要素不全/签认范围不覆盖/来源不可追）。"""


class RegistrationRejected(CourseDeskError):
    """带教登记的合并主张不成立。"""
