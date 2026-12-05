# 课程台 · 沙盘带教许可系统（可重放、可验链）

把题面那段“两次练习都领过同一件沙盘 → 带教登记认哪一次 → 具名操作证明 →
课程台办真实开课许可 → 按课号核实两次实课”的业务，做成一个本地目录模拟的
持久化系统。它沿用起点树 `drill_dispatch/` 那套 hardened 原语
（规范化哈希、原子写、JSONL 哈希链、幂等、fail-closed、只读证据清单），
但域模型完全独立，是一个自包含包 `course_desk/`。

## 运行

```bash
# 端到端演练：113 条编号断言，覆盖题面全部场景（每次先重建 runtime/）
python3 course_desk/demo.py

# 安全不变量单元测试（14 项，临时目录，不碰 runtime/）
python3 -m unittest course_desk.tests.test_course -v

# 验收员 CLI（demo 跑完后即可查 runtime/）
python3 -m course_desk.cli --root course_desk/runtime verify
python3 -m course_desk.cli --root course_desk/runtime courses
python3 -m course_desk.cli --root course_desk/runtime course KC-2026-101
python3 -m course_desk.cli --root course_desk/runtime course KC-2026-202
python3 -m course_desk.cli --root course_desk/runtime proofs --holder S-JIA
python3 -m course_desk.cli --root course_desk/runtime audit
```

`demo.py` 退出码非 0 即有断言失败；成功时打印 `全部断言通过：113 条`，
并写出 `runtime/course_conclusion.md`。

## 开篇问题的答案：带教登记该认哪一次？

**不能笼统认“最新一次”或“领过同一件的那一次”，必须逐动作认源。**

旧档里甲（`S-JIA`）在同一作业 `ASG-SBX-07`、同一件沙盘 `AID-SBX-07`
上有两次完成的模拟领用旧签条：

| 练习 | 旧签条 | 基础布设 `ACT-BASIC-SETUP` 复检 | 进阶调度 `ACT-ADV-DISPATCH` 复检 |
| --- | --- | --- | --- |
| `PRAC-0711` | `SLIP-SBX07-JIA-1` | `RC-0711-SETUP` **PASSED** | `RC-0711-ADV` **PENDING_PROOF（仍待证）** |
| `PRAC-0712` | `SLIP-SBX07-JIA-2` | `RC-0712-SETUP` **PASSED** | `RC-0712-ADV` **PASSED**（林岚签认范围覆盖） |

- 基础动作：两次练习都有成功复检，**两次都可追**；登记锚定完整链的 `PRAC-0712`。
- 进阶动作：**只认 `PRAC-0712`**；`PRAC-0711` 的进阶复检仍待证，落 `PENDING` 主张，
  不生成完成证明。两张领用签条只证明“模拟领用发生”，林岚两次到场记录只证明“人在”，
  二者都不能把待证动作补成已达成。
- 把两次练习合并成一条“全动作达成”的登记主张会被 `submit_merged_claim` 拒绝
  （错误精确指向 `RC-0711-ADV`），且不落档。

## 两次实际开课结果（按课号核实）

| 课号 | 学员情形 | 干预臂 | 许可 | 结课 | 具名上手（课程入口） | 实际担责 |
| --- | --- | --- | --- | --- | --- | --- |
| `KC-2026-101`（甲班，2026-12-07） | 甲持旧式试用合格证：基础动作经 `XFER-JIA-BASIC-N2` 确认转用新版；进阶动作不可转用、须再核 | **只撤一项**进阶练习证据 `PROOF-JIA-ADV-DISPATCH-PRAC-0712`（全树撤证事件恰 1 条） | `PERMIT-KC-2026-101` ISSUED → COMPLETED | 甲仅基础 1 条上手（陈砚/首段，来源 `PRAC-0712`+转用链）；甲进阶申请被 `ELIGIBILITY_DENIED` 拦截并留拒绝事件；戊两项全上手；观察者丙保持 `OBSERVER` | SEG-1 陈砚 `DELEG-101-CHEN-S1`；SEG-2 周衡 `DELEG-101-ZHOU-S2` |
| `KC-2026-202`（乙班，2026-12-08） | 乙用新版器材练过；原导师林岚临时退课；唯一 1 段看教工时要同时完成迟到进阶局部证明复验与换人 | **全部经历保持成立**（撤证数仍为 1，且属于臂一），仅把 `DELEG-202-LIN` 从两段收窄到 `SEG-1` | `PERMIT-KC-2026-202` ISSUED → COMPLETED | 乙 3 条上手：基础（首段/林岚）、进阶看教复验（首段重叠窗/林岚担责、周衡 `WATCH_VERIFIED`）、进阶正式实做（后段/周衡），来源均追 `PRAC-YI-NEW-1`；己两项上手；观察者庚保持 `OBSERVER` | SEG-1 林岚（收窄委托）；SEG-2 周衡 `DELEG-202-ZHOU-S2`；交接单 `HANDOVER-202` |

两门课都有正常预约；首段之后甲班轮换到周衡、乙班换人到周衡，学员均可接不同导师。

## 自行规定的责任边界（题面授权“自行规定”）

规则集中声明在 `course_desk/domain.py:BOUNDARY_RULES`，并由代码闸门强制：

1. **转用（transfer）**：旧式试用证动作→新版沙盘必须逐动作有能力委员会的
   `TRANSFER_CONFIRMED`（动作映射、教具版本、有效期）+ 新版续签资格
   `QUALIFICATION_RENEWED` + 至少一份未撤的旧版成功证明，三者齐备资格才成立。
   目录里 `ACT-BASIC-SETUP.old_to_new_transferable=True`（甲的一项），
   `ACT-ADV-DISPATCH=False`（另一项必须在新版再核；强行办转用直接 `ProofRejected`）。
   转用只改“资格具备”，**不替代课程内真实上手**——甲的基础动作仍须走课程入口登记。
2. **续签（renewal）**：导师委托按课段签发、`valid_from/valid_to` 对齐课段，
   到期不自动延伸；KC-101 陈砚的首段委托到期后，后段由周衡的新委托担责。
   资格续签另出新版本资格记录，旧合格证与旧证明全部留史。
3. **已开课责任（started）**：许可签发后的撤证/收窄按课段边界**向前**生效；
   已闭合课段的责任归属与已登记的具名上手记录是不可改写的事实（记录文件 +
   哈希链），撤证只阻断此后的新登记与尚未签发的许可。单元测试
   `test_post_start_revocation_keeps_completed_fact_but_blocks_new` 固化该边界。
4. **迟到的局部动作证明（late_proof）**：许可快照之后才入库的单动作证明，
   仅凭资格成立不能直接登记；必须在看教段内由签认范围覆盖的导师做
   `WATCH_VERIFIED` 复验（占用该段看教工时），课程入口才放行。
   看教工时**一段一额**：KC-202 的 SEG-1 额度 1.0，一次复验用满后第二次
   `verify_watch` 抛 `WatchHoursExhausted`。
5. **老师交接重叠（handover_overlap）**：交接以 `HANDOVER` 事件在段边界生效；
   名义段末到正式交接之间的重叠窗内，动作按其**所属课段**归因，课段委托范围是
   唯一判据，不看墙上时钟：10:38（已过 SEG-1 名义结束 10:30、未到 10:45 交接）
   的乙进阶记录仍归 SEG-1 当班林岚，周衡只作看教复验署名。越段签认双向拒绝
   （周衡签 SEG-1 担责、林岚签 SEG-2 担责均 `DELEGATION_NOT_CURRENT`），
   不双担、不留空；同一课段多导师同时覆盖且未显式指定时 fail-closed。
6. **观察者身份（observer）**：名册 `role_planned=OBSERVER` 且实到但零上手者，
   报告 `final_identity` 保持 `OBSERVER`；课程入口对观察者直接抛
   `ObserverIdentityError` 并记 `HANDS_ON_DENIED`，不存在“旁听变上手”的隐式转换。

另有一条贯穿原则：**正式领物（旧签条）与导师曾经到场都不能当作已达成全部动作**；
每个动作的完成证据必须是“真正做完 + 成功复检回条 + 签认者范围覆盖 + 来源练习可追”。

## 架构与模块

```
course_desk/
├── codec.py            # 规范化 JSON 哈希、原子写、JSONL 哈希链、链校验
├── domain.py           # 动作目录/教具/导师签认范围/学员/两课课段时间表/边界规则/异常
├── evidence.py          # LegacyArchive（旧签条+复检链+到场+只读清单）与审计认源、
│                       #   带教登记落证明、合并主张拒绝
├── capability.py       # ProofRegistry：具名操作证明、PENDING 主张、撤证墓碑、
│                       #   转用确认、续签资格、eligibility 资格判定
├── course.py           # CourseDesk：同意/名册/教具/委托/看教工时/交接/许可/
│                       #   课程入口具名上手（七道 fail-closed 闸门）/课报
├── inspector.py        # verify_runtime 全树验链、course_result、能力总览、结论出单
├── cli.py              # 验收员命令行
├── demo.py             # 113 条断言端到端脚本（L→C→P→D→E→F）
├── tests/test_course.py# 14 项不变量测试
└── runtime/            # demo 生成的运行树（可删除后重跑重建）
    ├── legacy/         # 旧签条 slips/、复检哈希链+回条、到场链、manifest.json（文件 0444）
    ├── capability/     # proofs/、pending/、transfers/、qualifications/、registrations/、
    │                   #   registry.jsonl（PROOF_REGISTERED/REVOKED/TRANSFER_CONFIRMED/
    │                   #   QUALIFICATION_RENEWED/PENDING_CLAIM 哈希链）、state.json
    └── course/
        ├── aids_registry.json、delegations.jsonl、delegations/*.json
        └── courses/<课号>/
            ├── course.json、consents.json、roster.json、watch.json、handover.json、
            ├── permit.json、events.jsonl（课事件哈希链）、hands_on/HO-*.json
            └── ../course_conclusion.md
```

### 关键机制

- **哈希链 + 追加事件**：旧复检/到场、能力登记、委托生命周期、每课事件各有
  独立哈希链；撤证、收窄、交接、拒绝都只追加事件，不删改历史。
  `inspector.verify_runtime` 重算全部链与旧档 SHA-256 清单，任何篡改都会报警
  （单元测试覆盖证明链、课事件链、旧档清单三类篡改）。
- **两道权威相互独立**：能力端“签认者范围/资格”（导师能否签某动作×教具版本）
  与课程台“当班委托”（该课该段谁担责）是两张表。林岚在退课后仍可作为历史
  练习证明的签认者（签认时范围有效），但不能签 KC-2026-202 后段的课程上手
  （当前委托已收窄）。
- **许可快照 vs 实时资格**：`permit.json` 保存签发时刻的学员资格快照
  （乙进阶在 08:58 快照为“未到馆”）；课程入口登记时实时重算资格，
  所以 10:31 迟到证明入库后，配合看教复验即可在课内闭环，而许可本身不被改写。
- **拒绝留痕**：所有未办成的登记（观察者、越段委托、缺同意、撤证、缺看教等）
  都向课事件链追加 `HANDS_ON_DENIED`（带机器码），课报按课号汇总。

## 与起点树 drill_dispatch 的关系

`drill_dispatch/` 是题面提供的起点材料（值班发件安全演练，38 条断言的参考实现），
本包复用其工程范式（codec 原语同款、Service/台账/证据封存/验收 CLI/demo 断言风格），
但没有 import 它：新域（沙盘带教/课程台）自包含，可独立运行、独立验收。
