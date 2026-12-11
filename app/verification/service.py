"""选片规则预演服务。

同一次预演并排跑现用栏（正在发的片）与试行栏（等着签发的草稿），输出两套
“验对树数”。树号重叠的单子按株去重；任一覆盖该株的单子给错片，该株在这一版
就算没有验对。

服务线程安全：4 名验片人可并发提交预演单。质检更正草稿读数会抬升草稿版本，
更正前开出的预演回执立即失效，签发时拒绝；重试带同一幂等键不会重复发布。
"""

import hashlib
import json
import threading
from dataclasses import dataclass, field

from .domain import (
    CURRENT,
    CURRENT_RULE,
    RULES,
    TRIAL,
    TRIAL_RULE,
    Frame,
    Garden,
    Tree,
    ground_truth_frame_id,
)


class StaleReceipt(Exception):
    """预演回执基于更正前的草稿，签发时必须拒绝。"""


def _digest(payload):
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _rule_by_code(code):
    return next(rule for rule in RULES if rule.code == code)


@dataclass
class _RuleState:
    rule: object
    # 草稿（试行规则）会被质检更正；现用规则版本保持不变。
    version: int = 1


@dataclass(frozen=True)
class _Receipt:
    receipt_id: str
    rule_code: str
    draft_version: int
    digest: str
    consumed: bool = False


@dataclass(frozen=True)
class RehearsalResult:
    receipt_id: str
    rule_code: str
    draft_version: int
    submitted_sheets: int
    sheet_matches: int
    # 现用验对树数 / 试行验对树数由两栏结果一起返回，这里只放本栏。
    verified_tree_count: int
    reviewed_tree_count: int
    verified_trees: list = field(default_factory=list)
    mismatched_trees: list = field(default_factory=list)
    tree_details: list = field(default_factory=list)
    digest: str = ""


class RehearsalService:
    def __init__(self, trees):
        self._trees = dict(trees)
        self._lock = threading.RLock()
        self._states = {CURRENT: _RuleState(CURRENT_RULE, version=1),
                        TRIAL: _RuleState(TRIAL_RULE, version=1)}
        # 回执号 -> 回执
        self._receipts = {}
        # (actor, idempotency_key) -> (指纹, 响应)
        self._idempotency = {}
        self._receipt_seq = 0
        self._publish_seq = 0

    # ---------- 树点与首片 ----------

    def tree(self, garden, number):
        if isinstance(garden, str):
            garden = Garden(garden)
        return self._trees[(garden.value, number)]

    def first_frame(self, rule_code, garden, number):
        """编辑领片：返回该规则为这株树选出的首片（反映最新草稿读数）。"""
        with self._lock:
            tree = self.tree(garden, number)
            return _rule_by_code(rule_code).pick(tree)

    def current_first_frame(self, garden, number):
        """现用版领片，草稿更正不影响现用栏。"""
        return self.first_frame(CURRENT, garden, number)

    # ---------- 预演 ----------

    def rehearse(self, actor, sheets, rule_code=TRIAL, idempotency_key=None):
        """对一交批验片单跑某一栏的预演，返回带回执的结果。"""
        with self._lock:
            payload = self._receipt_payload(sheets, rule_code)
            if idempotency_key is not None:
                cached = self._idempotency.get((actor, idempotency_key))
                if cached is not None:
                    fingerprint, response = cached
                    if fingerprint != _digest(payload):
                        raise ValueError("幂等键对应的预演内容不同")
                    return response
            result = self._evaluate(sheets, rule_code)
            self._receipt_seq += 1
            receipt_id = f"RH-{self._receipt_seq:06d}"
            receipt = _Receipt(receipt_id, rule_code, self._states[rule_code].version,
                               result.digest)
            self._receipts[receipt_id] = receipt
            object.__setattr__(result, "receipt_id", receipt_id)
            object.__setattr__(result, "draft_version", receipt.draft_version)
            response = result
            if idempotency_key is not None:
                self._idempotency[(actor, idempotency_key)] = (_digest(payload), response)
            return response

    def rehearse_both(self, actor, sheets, idempotency_key=None):
        """同一次预演结果里并排出“现用验对树数”和“试行验对树数”。"""
        with self._lock:
            current = self.rehearse(actor, sheets, CURRENT,
                                    self._compound_key(idempotency_key, CURRENT))
            trial = self.rehearse(actor, sheets, TRIAL,
                                  self._compound_key(idempotency_key, TRIAL))
            return {
                "submitted_sheets": trial.submitted_sheets,
                "reviewed_tree_count": trial.reviewed_tree_count,
                "columns": {
                    CURRENT: self._column(current),
                    TRIAL: self._column(trial),
                },
                "现用验对树数": current.verified_tree_count,
                "试行验对树数": trial.verified_tree_count,
            }

    @staticmethod
    def _compound_key(key, rule_code):
        return None if key is None else f"{key}:{rule_code}"

    @staticmethod
    def _column(result):
        return {
            "receipt_id": result.receipt_id,
            "draft_version": result.draft_version,
            "submitted_sheets": result.submitted_sheets,
            "sheet_matches": result.sheet_matches,
            "verified_tree_count": result.verified_tree_count,
            "reviewed_tree_count": result.reviewed_tree_count,
            "verified_trees": list(result.verified_trees),
            "mismatched_trees": list(result.mismatched_trees),
            "digest": result.digest,
        }

    # ---------- 质检更正 ----------

    def correct_reading(self, actor, garden, number, frame, new_reading):
        """质检更正一条影像带的读数，抬升草稿（试行栏）版本并作废旧回执。"""
        with self._lock:
            if isinstance(garden, str):
                garden = Garden(garden)
            if isinstance(frame, str):
                frame = Frame(frame)
            tree = self.tree(garden, number)
            if tree.readings[frame] == new_reading:
                return self._states[TRIAL].version
            updated = dict(tree.readings)
            updated[frame] = new_reading
            self._trees[tree.key] = Tree(tree.garden, tree.number, updated)
            self._states[TRIAL].version += 1
            # 更正前开出的回执全部失效；现用栏不随草稿改动。
            for old_id, receipt in list(self._receipts.items()):
                if receipt.rule_code == TRIAL and not receipt.consumed:
                    self._receipts[old_id] = _Receipt(
                        receipt.receipt_id, receipt.rule_code,
                        receipt.draft_version, receipt.digest, consumed=True)
            return self._states[TRIAL].version

    @property
    def draft_version(self):
        with self._lock:
            return self._states[TRIAL].version

    # ---------- 签发 ----------

    def sign(self, actor, receipt_id, idempotency_key):
        """主管核过新回执后签发试行规则；旧回执拒绝，重试不重复发布。"""
        with self._lock:
            receipt = self._receipts.get(receipt_id)
            if receipt is None:
                raise KeyError("回执不存在")
            identity = _digest(["sign", actor, receipt_id])
            saved = self._idempotency.get((actor, idempotency_key))
            if saved is not None:
                if saved[0] != identity:
                    raise ValueError("幂等键对应的签发内容不同")
                return saved[1]
            if receipt.rule_code != TRIAL:
                raise StaleReceipt("只有试行草稿可以签发")
            state = self._states[TRIAL]
            if receipt.consumed or receipt.draft_version != state.version:
                raise StaleReceipt("预演回执已因草稿更正失效，签发拒绝")
            self._publish_seq += 1
            publication = {
                "publication_id": f"PUB-{self._publish_seq:06d}",
                "rule_code": TRIAL,
                "draft_version": state.version,
                "receipt_id": receipt_id,
                "receipt_digest": receipt.digest,
                "actor": actor,
            }
            self._receipts[receipt_id] = _Receipt(
                receipt.receipt_id, receipt.rule_code,
                receipt.draft_version, receipt.digest, consumed=True)
            self._idempotency[(actor, idempotency_key)] = (identity, publication)
            return publication

    # ---------- 内部计算 ----------

    def _receipt_payload(self, sheets, rule_code):
        return {
            "rule": rule_code,
            "draft_version": self._states[rule_code].version,
            "sheets": [
                {
                    "sheet_id": sheet.sheet_id,
                    "garden": sheet.garden.value,
                    "start": sheet.start,
                    "end": sheet.end,
                    "checked_frames": {str(num): frame for num, frame
                                       in sorted(sheet.checked_frames.items())},
                }
                for sheet in sheets
            ],
        }

    def _evaluate(self, sheets, rule_code):
        rule = _rule_by_code(rule_code)
        state = self._states[rule_code]
        # 株级去重：同一株被多张单子覆盖只算一株；任一张给错即判该株未验对。
        tree_ok = {}
        details = []
        sheet_matches = 0
        for sheet in sheets:
            sheet_ok = True
            for number in sheet.tree_numbers():
                tree = self._trees[(sheet.garden.value, number)]
                _, picked = rule.pick(tree)
                checked = sheet.checked_frames[number]
                truth = ground_truth_frame_id(tree)
                # “给对片”以实地真值为准；选片与单上相符且单子本身核的是真值，
                # 这一株在这一版才算验对。
                ok = (picked == checked == truth)
                if tree.key in tree_ok:
                    tree_ok[tree.key] = tree_ok[tree.key] and ok
                else:
                    tree_ok[tree.key] = ok
                sheet_ok = sheet_ok and ok
                details.append({
                    "garden": tree.garden.value,
                    "tree": number,
                    "sheet_id": sheet.sheet_id,
                    "picked_frame": picked,
                    "checked_frame": checked,
                    "ground_truth": ground_truth_frame_id(tree),
                    "match": ok,
                })
            if sheet_ok:
                sheet_matches += 1
        verified = sorted(key for key, ok in tree_ok.items() if ok)
        mismatched = sorted(key for key, ok in tree_ok.items() if not ok)
        result = RehearsalResult(
            receipt_id="",
            rule_code=rule_code,
            draft_version=state.version,
            submitted_sheets=len(sheets),
            sheet_matches=sheet_matches,
            verified_tree_count=len(verified),
            reviewed_tree_count=len(tree_ok),
            verified_trees=[{"garden": g, "tree": n} for g, n in verified],
            mismatched_trees=[{"garden": g, "tree": n} for g, n in mismatched],
            tree_details=details,
        )
        digest = _digest({
            "rule": rule_code,
            "draft_version": state.version,
            "verified": verified,
            "mismatched": mismatched,
            "sheet_matches": sheet_matches,
        })
        object.__setattr__(result, "digest", digest)
        return result
