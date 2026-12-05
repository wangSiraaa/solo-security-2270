# 沙盘带教许可 · 两次实课核验结论

## 开篇公案：两次练习领同一件沙盘，带教登记认哪一次

两次练习确实都领过同一件沙盘 SBX-07（两张完成的模拟领用旧签条均真实）；但带教登记不能按‘哪一次’笼统认整条经历，必须逐动作认源：基础布设认 PRAC-0711/PRAC-0712（复检均成功）；进阶调度只认 PRAC-0712（RC-0712-ADV 成功且林岚签认范围覆盖），PRAC-0711 的进阶复检仍待证，不得登记为已达成。

## 自定义责任边界（转用/续签/已开课/迟到证明/交接重叠/观察者）

```json
{
  "evidence_chain": "正式领物签条只证明模拟领用发生；导师到场只证明人在；二者都不能替代逐动作成功复检与具名操作证明。",
  "handover_overlap": "交接以 HANDOVER 事件在段边界生效；重叠窗口内动作按所属课段归因，课段委托范围为唯一判据，不归墙上时钟、不双担、不留空。",
  "late_proof": "许可快照后到的单动作（局部）证明，须在看教段内经有签认范围的导师看教复验（WATCH_VERIFIED），才可经课程入口登记具名上手；看教工时一段一额。",
  "observer": "实到未上手者最终身份保持 OBSERVER；课程入口拒绝观察者登记上手。",
  "renewal": "委托按课段签发、到期即止；KC-101 陈砚 SEG-1 委托到期不自动续到 SEG-2，后段由周衡的新委托担责。资格续签另出新版资格记录，旧证留史。",
  "started": "许可签发后的撤证/收窄按课段边界向前生效；已闭合课段的责任与具名上手不可追溯改写，撤证只阻断此后新登记与未发许可。",
  "transfer": "转用逐动作确认：仅 ACT-BASIC 经 XFER-JIA-BASIC-N2 映射到新版；ACT-ADV 旧试用证不可转用，必须在新版上再核。转用只给资格，不给上手事实。"
}
```

## 按课号核实的两次实际开课结果

```json
{
  "KC-2026-101": {
    "denial_codes": [
      "ELIGIBILITY_DENIED",
      "OBSERVER_IDENTITY"
    ],
    "final_roster": [
      {
        "attended": true,
        "booking_id": "BK-101-JIA",
        "final_identity": "PRACTITIONER",
        "hands_on_actions": [
          "ACT-BASIC-SETUP"
        ],
        "hands_on_records": [
          {
            "action": "ACT-BASIC-SETUP",
            "basis_proof_ids": [
              "PROOF-JIA-BASIC-SETUP-PRAC-0712"
            ],
            "performed_at": "2026-12-07T09:20:00+08:00",
            "record_id": "HO-101-S-JIA-SETUP-01",
            "responsible_mentor_id": "M-CHEN",
            "segment_id": "SEG-1",
            "source_practice_ids": [
              "PRAC-0712"
            ],
            "verifying_mentor_id": null
          }
        ],
        "planned_role": "PRACTITIONER",
        "student_id": "S-JIA",
        "student_name": "甲"
      },
      {
        "attended": true,
        "booking_id": "BK-101-WU",
        "final_identity": "PRACTITIONER",
        "hands_on_actions": [
          "ACT-ADV-DISPATCH",
          "ACT-BASIC-SETUP"
        ],
        "hands_on_records": [
          {
            "action": "ACT-ADV-DISPATCH",
            "basis_proof_ids": [
              "PROOF-WU-ADV-NEW"
            ],
            "performed_at": "2026-12-07T11:00:00+08:00",
            "record_id": "HO-101-S-WU-DISPATCH-03",
            "responsible_mentor_id": "M-ZHOU",
            "segment_id": "SEG-2",
            "source_practice_ids": [
              "PRAC-WU-NEW-1"
            ],
            "verifying_mentor_id": null
          },
          {
            "action": "ACT-BASIC-SETUP",
            "basis_proof_ids": [
              "PROOF-WU-NEW"
            ],
            "performed_at": "2026-12-07T09:40:00+08:00",
            "record_id": "HO-101-S-WU-SETUP-02",
            "responsible_mentor_id": "M-CHEN",
            "segment_id": "SEG-1",
            "source_practice_ids": [
              "PRAC-WU-NEW-1"
            ],
            "verifying_mentor_id": null
          }
        ],
        "planned_role": "PRACTITIONER",
        "student_id": "S-WU",
        "student_name": "戊"
      },
      {
        "attended": true,
        "booking_id": "BK-101-BING-OBS",
        "final_identity": "OBSERVER",
        "hands_on_actions": [],
        "hands_on_records": [],
        "planned_role": "OBSERVER",
        "student_id": "S-BING",
        "student_name": "丙"
      }
    ],
    "permit": "PERMIT-KC-2026-101",
    "segment_responsibility": {
      "SEG-1": {
        "actions": {
          "ACT-BASIC-SETUP": {
            "delegation_id": "DELEG-101-CHEN-S1",
            "mentor_id": "M-CHEN"
          }
        },
        "label": "首段·基础看教"
      },
      "SEG-2": {
        "actions": {
          "ACT-ADV-DISPATCH": {
            "delegation_id": "DELEG-101-ZHOU-S2",
            "mentor_id": "M-ZHOU"
          }
        },
        "label": "后段·进阶实做"
      }
    },
    "status": "COMPLETED",
    "臂": "只撤一项进阶练习完成证据"
  },
  "KC-2026-202": {
    "denial_codes": [
      "DELEGATION_NOT_CURRENT",
      "OBSERVER_IDENTITY",
      "WATCH_REQUIRED_FOR_LATE_PROOF"
    ],
    "final_roster": [
      {
        "attended": true,
        "booking_id": "BK-202-YI",
        "final_identity": "PRACTITIONER",
        "hands_on_actions": [
          "ACT-ADV-DISPATCH",
          "ACT-BASIC-SETUP"
        ],
        "hands_on_records": [
          {
            "action": "ACT-ADV-DISPATCH",
            "basis_proof_ids": [
              "PROOF-YI-ADV-LATE"
            ],
            "performed_at": "2026-12-08T10:38:00+08:00",
            "record_id": "HO-202-S-YI-DISPATCH-03",
            "responsible_mentor_id": "M-LIN",
            "segment_id": "SEG-1",
            "source_practice_ids": [
              "PRAC-YI-NEW-1"
            ],
            "verifying_mentor_id": "M-ZHOU"
          },
          {
            "action": "ACT-ADV-DISPATCH",
            "basis_proof_ids": [
              "PROOF-YI-ADV-LATE"
            ],
            "performed_at": "2026-12-08T11:25:00+08:00",
            "record_id": "HO-202-S-YI-DISPATCH-05",
            "responsible_mentor_id": "M-ZHOU",
            "segment_id": "SEG-2",
            "source_practice_ids": [
              "PRAC-YI-NEW-1"
            ],
            "verifying_mentor_id": "M-ZHOU"
          },
          {
            "action": "ACT-BASIC-SETUP",
            "basis_proof_ids": [
              "PROOF-YI-BASIC"
            ],
            "performed_at": "2026-12-08T09:35:00+08:00",
            "record_id": "HO-202-S-YI-SETUP-01",
            "responsible_mentor_id": "M-LIN",
            "segment_id": "SEG-1",
            "source_practice_ids": [
              "PRAC-YI-NEW-1"
            ],
            "verifying_mentor_id": null
          }
        ],
        "planned_role": "PRACTITIONER",
        "student_id": "S-YI",
        "student_name": "乙"
      },
      {
        "attended": true,
        "booking_id": "BK-202-JI",
        "final_identity": "PRACTITIONER",
        "hands_on_actions": [
          "ACT-ADV-DISPATCH",
          "ACT-BASIC-SETUP"
        ],
        "hands_on_records": [
          {
            "action": "ACT-ADV-DISPATCH",
            "basis_proof_ids": [
              "PROOF-JI-NEW"
            ],
            "performed_at": "2026-12-08T11:05:00+08:00",
            "record_id": "HO-202-S-JI-DISPATCH-04",
            "responsible_mentor_id": "M-ZHOU",
            "segment_id": "SEG-2",
            "source_practice_ids": [
              "PRAC-JI-NEW-1"
            ],
            "verifying_mentor_id": null
          },
          {
            "action": "ACT-BASIC-SETUP",
            "basis_proof_ids": [
              "PROOF-JI-BASIC-NEW"
            ],
            "performed_at": "2026-12-08T09:50:00+08:00",
            "record_id": "HO-202-S-JI-SETUP-02",
            "responsible_mentor_id": "M-LIN",
            "segment_id": "SEG-1",
            "source_practice_ids": [
              "PRAC-JI-NEW-1"
            ],
            "verifying_mentor_id": null
          }
        ],
        "planned_role": "PRACTITIONER",
        "student_id": "S-JI",
        "student_name": "己"
      },
      {
        "attended": true,
        "booking_id": "BK-202-GENG-OBS",
        "final_identity": "OBSERVER",
        "hands_on_actions": [],
        "hands_on_records": [],
        "planned_role": "OBSERVER",
        "student_id": "S-GENG",
        "student_name": "庚"
      }
    ],
    "handover": {
      "at": "2026-12-08T10:45:00+08:00",
      "course_id": "KC-2026-202",
      "from_mentor_id": "M-LIN",
      "handover_id": "HANDOVER-202",
      "note": "交接重叠以 HANDOVER 事件收口：首段（含重叠窗动作）归林岚，后段归周衡",
      "open_items": [
        {
          "action": "ACT-ADV-DISPATCH",
          "record": "HO-202-S-YI-DISPATCH-03",
          "student": "S-YI",
          "watch": "WV-202-1-01"
        }
      ],
      "rule": "重叠窗口内动作按所属课段归因；段边界 HANDOVER 生效，不双担不留空",
      "to_mentor_id": "M-ZHOU",
      "transferred_segments": [
        "SEG-2"
      ]
    },
    "permit": "PERMIT-KC-2026-202",
    "segment_responsibility": {
      "SEG-1": {
        "actions": {
          "ACT-ADV-DISPATCH": {
            "delegation_id": "DELEG-202-LIN",
            "mentor_id": "M-LIN"
          },
          "ACT-BASIC-SETUP": {
            "delegation_id": "DELEG-202-LIN",
            "mentor_id": "M-LIN"
          }
        },
        "label": "首段·看教段（唯一验证+换人工时段）"
      },
      "SEG-2": {
        "actions": {
          "ACT-ADV-DISPATCH": {
            "delegation_id": "DELEG-202-ZHOU-S2",
            "mentor_id": "M-ZHOU"
          },
          "ACT-BASIC-SETUP": {
            "delegation_id": "DELEG-202-ZHOU-S2",
            "mentor_id": "M-ZHOU"
          }
        },
        "label": "后段·实做段"
      }
    },
    "status": "COMPLETED",
    "watch": {
      "allocated_hours": 1.0,
      "consumed_hours": 1.0,
      "usages": [
        {
          "assignment_id": "WATCH-202-ZHOU",
          "at": "2026-12-08T08:20:00+08:00",
          "hours": 1.0,
          "mentor_id": "M-ZHOU",
          "purpose": "唯一看教段：复验乙迟到的进阶局部证明 + 完成换人交接",
          "segment_id": "SEG-1",
          "status": "ASSIGNED"
        },
        {
          "action": "ACT-ADV-DISPATCH",
          "at": "2026-12-08T10:33:00+08:00",
          "course_id": "KC-2026-202",
          "hours": 1.0,
          "mentor_id": "M-ZHOU",
          "note": "交接重叠：换人导师在唯一看教段亲眼复验乙的迟到进阶动作并完成交接对接",
          "segment_id": "SEG-1",
          "status": "VERIFIED",
          "student_id": "S-YI",
          "wv_id": "WV-202-1-01"
        }
      ]
    },
    "臂": "全部经历成立，仅收窄当班导师委托"
  }
}
```

## 证据完整性

```json
{
  "details": {
    "capability": {
      "problems": [],
      "revocation_events": 1
    },
    "courses": {
      "KC-2026-101": {
        "chain_problems": []
      },
      "KC-2026-202": {
        "chain_problems": []
      }
    },
    "delegations": {
      "chain_problems": []
    },
    "legacy": {
      "chain_problems": [],
      "manifest_problems": []
    }
  },
  "problems": [],
  "sound": true
}
```

## 可验证范围

1) 旧签条只证明两次模拟领用真实；认源必须落到‘练习×动作×成功复检×签认范围’；
2) 具名操作证明记录实际教具、真正做完的动作与签认者范围，来源练习可追；
3) 转用逐动作生效，只给资格不替代课程内上手；撤证以追加墓碑表达，只影响后续登记；
4) 开课许可由同意/名册/教具/委托四闸门产出；具名上手只走课程入口，观察者保持 OBSERVER；
5) 导师责任按课段委托归因，交接重叠不双担不留空；迟到局部证明须看教复验；
6) 本结论不把正式领物或导师到场计为动作达成，也不把历史练习证明冒充本次课上手。
