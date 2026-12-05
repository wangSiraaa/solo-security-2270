"""能力端：具名操作证明登记、撤证、转用/续签与资格判定。

具名操作证明（NamedOperationProof）必须同时写清三件题面要求的事：
- aids_used：实际用过的教具（教具台账中存在、且支撑该动作）；
- actions：真正做完的动作（每个动作带成功复检回条，待证复检不得入账）；
- signoffs：签认者范围（哪位导师、在哪些教具/动作范围内签认）。

经历来源必须可追：每条证明带 source.practice_id / assignment / slip / recheck。
撤证是追加 PROOF_REVOKED 事件（哈希链），证明文件保留为历史，资格投影
实时排除被撤证明——“只撤一项”在事件计数上可核对。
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
    ACTION_CATALOG,
    AIDS,
    MENTORS,
    ACT_ADV,
    ProofRejected,
)


def build_proof(*, proof_id: str, holder_id: str, source: dict,
                aids_used: list[str], action_records: list[dict],
                signoffs: list[dict], ingested_at: str | None = None,
                coverage_note: str = "") -> dict:
    """构造一份具名操作证明文档（尚未登记；登记时再做闸门校验）。"""
    return {
        "proof_id": proof_id,
        "proof_type": "NAMED_OPERATION",
        "holder_id": holder_id,
        "source": source,  # {kind:"practice", practice_id, assignment_id, slip_id, ...}
        "aids_used": list(aids_used),
        "actions": action_records,
        "signoffs": signoffs,
        "coverage_note": coverage_note,
        "ingested_at": ingested_at or now_ts(),
        "created_at": now_ts(),
    }


class ProofRegistry:
    def __init__(self, root: str):
        self.root = root
        self.dir = os.path.join(root, "capability")
        self.proofs_dir = ensure_dir(os.path.join(self.dir, "proofs"))
        self.pending_dir = ensure_dir(os.path.join(self.dir, "pending"))
        self.transfers_dir = ensure_dir(os.path.join(self.dir, "transfers"))
        self.qual_dir = ensure_dir(os.path.join(self.dir, "qualifications"))
        self.registrations_dir = ensure_dir(os.path.join(self.dir, "registrations"))
        self.chain_path = os.path.join(self.dir, "registry.jsonl")
        self.state_path = os.path.join(self.dir, "state.json")
        if os.path.exists(self.state_path):
            self.state = read_json(self.state_path)
        else:
            self.state = {
                "proofs": {},       # proof_id -> {file, digest, revoked, revoked_at, reason}
                "pending": {},      # claim_id -> file
                "transfers": {},    # transfer_id -> file
                "qualifications": {},
                "registrations": {},
            }
            self._persist()

    def _persist(self) -> None:
        atomic_write(self.state_path, self.state)

    # ---- 哈希链 -------------------------------------------------------
    def chain_entries(self) -> list[dict]:
        return read_jsonl(self.chain_path)

    def verify_chain(self) -> list[str]:
        return verify_chain(self.chain_entries())

    def integrity_problems(self) -> list[str]:
        problems = self.verify_chain()
        for pid, idx in self.state["proofs"].items():
            path = os.path.join(self.proofs_dir, os.path.basename(idx["file"]))
            if not os.path.exists(path):
                problems.append(f"证明文件缺失：{pid}")
                continue
            proof = read_json(path)
            if proof.get("proof_digest") != idx.get("digest"):
                problems.append(f"证明 {pid} 内容摘要与登记链不符（疑似改写）")
        return problems

    # ---- 具名操作证明登记 --------------------------------------------
    def register_proof(self, proof: dict, at: str | None = None) -> dict:
        pid = proof.get("proof_id")
        if not pid:
            raise ProofRejected("证明缺少 proof_id")
        existing_path = os.path.join(self.proofs_dir, f"{pid}.json")
        if os.path.exists(existing_path):
            old = read_json(existing_path)
            if old.get("proof_digest") == proof.get("proof_digest") or \
                    digest({k: v for k, v in old.items() if k != "proof_digest"}) == \
                    digest({k: v for k, v in proof.items() if k != "proof_digest"}):
                return old  # 幂等重放
            raise ProofRejected(f"证明 {pid} 已存在且内容不同，禁止覆盖")

        self._validate_proof(proof)

        proof = dict(proof)
        proof["registered_at"] = at or now_ts()
        proof["proof_digest"] = digest({k: v for k, v in proof.items()
                                        if k != "proof_digest"})
        atomic_write(existing_path, proof)
        entry = append_chained(
            self.chain_path,
            {
                "type": "PROOF_REGISTERED",
                "at": proof["registered_at"],
                "proof_id": pid,
                "holder_id": proof["holder_id"],
                "proof_digest": proof["proof_digest"],
                "actions": [a["action"] for a in proof["actions"]],
                "source_practice_id": proof["source"].get("practice_id"),
            },
        )
        self.state["proofs"][pid] = {
            "file": os.path.relpath(existing_path, self.dir),
            "digest": proof["proof_digest"],
            "chain_hash": entry["hash"],
            "revoked": False,
        }
        self._persist()
        return proof

    def _validate_proof(self, p: dict) -> None:
        if not p.get("holder_id"):
            raise ProofRejected("具名证明必须写明持证人（学员）")
        src = p.get("source") or {}
        if not src.get("practice_id"):
            raise ProofRejected("经历来源不可追：证明必须绑定具体练习 practice_id")
        aids_used = p.get("aids_used") or []
        if not aids_used:
            raise ProofRejected("具名证明必须描述实际用过的教具 aids_used")
        for aid in aids_used:
            if aid not in AIDS:
                raise ProofRejected(f"教具台账中不存在 {aid}，不能写入证明")
        actions = p.get("actions") or []
        if not actions:
            raise ProofRejected("具名证明必须列出真正做完的动作")
        signoffs = p.get("signoffs") or []
        if not signoffs:
            raise ProofRejected("具名证明必须有签认者（签认范围不得为空）")

        for ar in actions:
            code = ar.get("action")
            if code not in ACTION_CATALOG:
                raise ProofRejected(f"动作目录中不存在 {code}")
            if ar.get("status") != "DONE":
                raise ProofRejected(f"动作 {code} 未确认为真正做完（status={ar.get('status')}）")
            sb = ar.get("sandbox_aid")
            if sb not in aids_used:
                raise ProofRejected(f"动作 {code} 的沙盘教具 {sb} 不在实际使用清单中")
            if AIDS[sb]["kind"] != "sandbox":
                raise ProofRejected(f"动作 {code} 的主教具必须是沙盘，得到 {sb}")
            if code not in AIDS[sb]["actions"]:
                raise ProofRejected(f"教具 {sb} 不支撑动作 {code}")
            rc = ar.get("recheck") or {}
            if rc.get("result") != "PASSED" or not rc.get("recheck_id"):
                raise ProofRejected(
                    f"动作 {code} 缺少成功复检回条（待证复检不得作为完成证据）"
                )
            # 签认者范围：至少一位签认人在其签认范围内覆盖 (动作, 沙盘教具)
            covered = False
            for so in signoffs:
                mid = so.get("mentor_id")
                if mid not in MENTORS:
                    raise ProofRejected(f"签认导师 {mid} 不在导师台账")
                scope = so.get("scope") or []
                if self._scope_covers(scope, code, sb):
                    covered = True
                    break
            if not covered:
                raise ProofRejected(
                    f"动作 {code}（{sb}）没有任何签认者的签认范围覆盖；"
                    "导师到场或领物签认不能替代动作签认"
                )

        for so in signoffs:
            if not so.get("mentor_id") or not so.get("scope"):
                raise ProofRejected("每条签认必须带 mentor_id 与 scope（签认者范围）")

    @staticmethod
    def _scope_covers(scope: list[dict], action: str, aid_id: str) -> bool:
        for item in scope:
            if item.get("aid_id") == aid_id and action in (item.get("actions") or []):
                return True
        return False

    # ---- 待证主张（仍待证的复检只登记为 PENDING，不生成证明） -------------
    def register_pending_claim(self, claim: dict) -> dict:
        cid = claim["claim_id"]
        path = os.path.join(self.pending_dir, f"{cid}.json")
        atomic_write(path, claim)
        append_chained(self.chain_path, {
            "type": "PENDING_CLAIM", "at": claim.get("at") or now_ts(),
            "claim_id": cid, "holder_id": claim.get("holder_id"),
            "action": claim.get("action"), "reason": claim.get("reason"),
            "recheck_id": (claim.get("recheck") or {}).get("recheck_id"),
        })
        self.state["pending"][cid] = {"file": os.path.relpath(path, self.dir)}
        self._persist()
        return claim

    def pending_claims(self) -> list[dict]:
        return [read_json(os.path.join(self.dir, idx["file"]))
                for idx in self.state["pending"].values()]

    # ---- 撤证（只追加墓碑，不删证明） ----------------------------------
    def revoke_proof(self, proof_id: str, reason: str,
                     operator: str = "CAPABILITY-BOARD", at: str | None = None) -> dict:
        idx = self.state["proofs"].get(proof_id)
        if idx is None:
            raise ProofRejected(f"无此证明 {proof_id}，无法撤证")
        if idx.get("revoked"):
            return {"proof_id": proof_id, "already_revoked": True}
        ts = at or now_ts()
        append_chained(self.chain_path, {
            "type": "PROOF_REVOKED", "at": ts, "proof_id": proof_id,
            "reason": reason, "operator": operator,
        })
        idx["revoked"] = True
        idx["revoked_at"] = ts
        idx["reason"] = reason
        self._persist()
        return {"proof_id": proof_id, "revoked": True, "at": ts, "reason": reason}

    def revocation_events(self) -> list[dict]:
        return [e for e in self.chain_entries() if e["type"] == "PROOF_REVOKED"]

    def is_revoked(self, proof_id: str) -> bool:
        return bool(self.state["proofs"].get(proof_id, {}).get("revoked"))

    def load_proof(self, proof_id: str) -> dict:
        idx = self.state["proofs"][proof_id]
        return read_json(os.path.join(self.dir, idx["file"]))

    def proof_ingested_at(self, proof_id: str) -> str | None:
        try:
            return self.load_proof(proof_id).get("ingested_at")
        except KeyError:
            return None

    def valid_proofs(self, holder_id: str | None = None) -> list[dict]:
        out = []
        for pid, idx in self.state["proofs"].items():
            if idx.get("revoked"):
                continue
            p = read_json(os.path.join(self.proofs_dir, f"{pid}.json"))
            if holder_id is None or p["holder_id"] == holder_id:
                out.append(p)
        return out

    # ---- 转用确认与续签资格 -------------------------------------------
    def confirm_transfer(self, *, transfer_id: str, holder_id: str, cert_id: str,
                         action: str, from_aid: str, to_aid: str,
                         confirmed_by: str, mapping_note: str,
                         valid_until: str, at: str | None = None) -> dict:
        if action not in ACTION_CATALOG:
            raise ProofRejected(f"动作目录中不存在 {action}")
        if not ACTION_CATALOG[action]["old_to_new_transferable"]:
            raise ProofRejected(
                f"动作 {action} 未经确认可转用新版沙盘，不能办理转用"
            )
        if AIDS[from_aid]["version"] != "old-trial" or AIDS[to_aid]["version"] != "new":
            raise ProofRejected("转用必须是旧式试用版教具 → 新版教具")
        rec = {
            "transfer_id": transfer_id,
            "kind": "OLD_TO_NEW_TRANSFER",
            "holder_id": holder_id,
            "cert_id": cert_id,
            "action": action,
            "from_aid": from_aid,
            "to_aid": to_aid,
            "confirmed_by": confirmed_by,
            "mapping_note": mapping_note,
            "valid_until": valid_until,
            "status": "CONFIRMED",
            "confirmed_at": at or now_ts(),
        }
        path = os.path.join(self.transfers_dir, f"{transfer_id}.json")
        atomic_write(path, rec)
        append_chained(self.chain_path, {
            "type": "TRANSFER_CONFIRMED",
            "at": rec["confirmed_at"],
            "transfer_id": transfer_id,
            "holder_id": holder_id,
            "action": action,
            "from_aid": from_aid,
            "to_aid": to_aid,
            "confirmed_by": confirmed_by,
        })
        self.state["transfers"][transfer_id] = {"file": os.path.relpath(path, self.dir)}
        self._persist()
        return rec

    def renew_qualification(self, *, qualification_id: str, holder_id: str,
                            action: str, via_transfer_id: str, new_aid: str,
                            valid_until: str, at: str | None = None) -> dict:
        rec = {
            "qualification_id": qualification_id,
            "kind": "NEW_VERSION_QUALIFICATION_RENEWED_VIA_TRANSFER",
            "holder_id": holder_id,
            "action": action,
            "aid_id": new_aid,
            "version": AIDS[new_aid]["version"],
            "via_transfer_id": via_transfer_id,
            "status": "ACTIVE",
            "issued_at": at or now_ts(),
            "valid_until": valid_until,
        }
        path = os.path.join(self.qual_dir, f"{qualification_id}.json")
        atomic_write(path, rec)
        append_chained(self.chain_path, {
            "type": "QUALIFICATION_RENEWED", "at": rec["issued_at"],
            "qualification_id": qualification_id, "holder_id": holder_id,
            "action": action, "via_transfer_id": via_transfer_id,
        })
        self.state["qualifications"][qualification_id] = {
            "file": os.path.relpath(path, self.dir)}
        self._persist()
        return rec

    def transfers_for(self, holder_id: str, action: str) -> list[dict]:
        out = []
        for idx in self.state["transfers"].values():
            rec = read_json(os.path.join(self.dir, idx["file"]))
            if rec["holder_id"] == holder_id and rec["action"] == action \
                    and rec["status"] == "CONFIRMED":
                out.append(rec)
        return out

    # ---- 资格判定（能力端，与课程当班委托相互独立） ---------------------
    def eligibility(self, holder_id: str, action: str, target_aid_id: str) -> dict:
        """判定某学员在目标教具上做某动作是否具备已证实资格。

        返回 {cleared, basis:[...], reasons:[...]}。只认未撤、要素完整的
        具名证明，或“逐动作确认转用 + 续签资格 + 旧版有效证明”的组合。
        """
        target = AIDS[target_aid_id]
        basis: list[dict] = []
        reasons: list[str] = []

        # 路径一：目标版本教具上的直接具名证明（且未被撤）
        for p in self.valid_proofs(holder_id):
            for ar in p["actions"]:
                if ar["action"] != action or ar.get("status") != "DONE":
                    continue
                if ar["sandbox_aid"] == target_aid_id:
                    basis.append({
                        "kind": "direct_named_proof",
                        "proof_id": p["proof_id"],
                        "source_practice_id": p["source"].get("practice_id"),
                        "sandbox_aid": ar["sandbox_aid"],
                    })

        # 路径二：旧版证明 + 逐动作转用确认 + 新版续签资格
        if not basis and target["version"] == "new" and \
                ACTION_CATALOG.get(action, {}).get("old_to_new_transferable"):
            for tr in self.transfers_for(holder_id, action):
                if tr["to_aid"] != target_aid_id:
                    continue
                has_old_proof = False
                for pid, idx in self.state["proofs"].items():
                    if idx.get("revoked"):
                        continue
                    p = self.load_proof(pid)
                    if p["holder_id"] != holder_id:
                        continue
                    if any(ar["action"] == action and ar.get("status") == "DONE"
                           and AIDS[ar["sandbox_aid"]]["version"] == "old-trial"
                           for ar in p["actions"]):
                        has_old_proof = True
                        break
                qual = self._qualification_via(tr["transfer_id"], holder_id, action)
                if has_old_proof and qual is not None:
                    basis.append({
                        "kind": "transfer_renewal",
                        "transfer_id": tr["transfer_id"],
                        "qualification_id": qual["qualification_id"],
                        "source": "old-trial proof + 逐动作转用确认 + 新版续签",
                    })
                else:
                    reasons.append(
                        f"转用 {tr['transfer_id']} 缺旧版有效证明或续签资格记录"
                    )

        # 汇总阻断原因（即便有 basis 也保留信息；无 basis 时给出可读原因）
        if not basis:
            revoked_hits = [
                pid for pid, idx in self.state["proofs"].items()
                if idx.get("revoked") and holder_id == self._proof_holder(pid)
                and any(a["action"] == action for a in self.load_proof(pid)["actions"])
            ]
            if revoked_hits:
                reasons.append(
                    "相关练习完成证据已撤：" + ",".join(revoked_hits)
                    + "（撤证按边界向前生效，需在新版上再核）"
                )
            if action in ACTION_CATALOG and not ACTION_CATALOG[action][
                    "old_to_new_transferable"] and target["version"] == "new":
                reasons.append(
                    f"动作 {action} 属进阶操作，旧式试用合格证不可转用新版沙盘，"
                    "必须在新版器材上复检/再核"
                )
            if not reasons:
                reasons.append(f"持证人 {holder_id} 在 {target_aid_id} 上无 {action} 的有效具名证明")
        return {"cleared": bool(basis), "action": action,
                "target_aid": target_aid_id, "basis": basis, "reasons": reasons}

    def _proof_holder(self, pid: str) -> str | None:
        try:
            return self.load_proof(pid).get("holder_id")
        except Exception:
            return None

    def _qualification_via(self, transfer_id: str, holder_id: str,
                           action: str) -> dict | None:
        for idx in self.state["qualifications"].values():
            q = read_json(os.path.join(self.dir, idx["file"]))
            if q.get("via_transfer_id") == transfer_id and q["holder_id"] == holder_id \
                    and q["action"] == action and q["status"] == "ACTIVE":
                return q
        return None

    # ---- 带教登记记录（对一次登记主张的留档） --------------------------
    def write_registration(self, record: dict) -> dict:
        rid = record["registration_id"]
        path = os.path.join(self.registrations_dir, f"{rid}.json")
        atomic_write(path, record)
        self.state["registrations"][rid] = {"file": os.path.relpath(path, self.dir)}
        self._persist()
        return record

    def load_registration(self, rid: str) -> dict:
        return read_json(os.path.join(
            self.dir, self.state["registrations"][rid]["file"]))
