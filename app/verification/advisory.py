"""开班建议：留用现用规则还是启用试行规则，以及哪批树要人工复查。

决策约束（题面）：
- 当班人手只够按一套规则发片，目标是逐树复查尽量少。
- 南园 4 株留种母树正到采穗期，错过今天就没法补记今年的冠形，
  因此南园复查必须今天完成，且工作量必须在人手内。
- 北园行道树没有当日采穗时限，可另行排期。
"""

from dataclasses import dataclass

from .domain import CURRENT, TRIAL, Garden


@dataclass(frozen=True)
class OpeningAdvice:
    decision: str               # "retain" 留用 / "trial" 试行
    decision_label: str
    retained_rule: str
    manual_review_trees: list
    manual_review_count: int
    south_review_today: list
    north_deferred_trees: int
    rationale: list


def _trees(entries):
    return [{"garden": each["garden"], "tree": each["tree"]} for each in entries]


def advise(combined_result, *, staff_capacity=4):
    """从同一次预演的两栏结果读开班建议。

    combined_result 为 RehearsalService.rehearse_both 的返回。
    """
    columns = combined_result["columns"]
    current_col, trial_col = columns[CURRENT], columns[TRIAL]

    current_misses = _trees(current_col["mismatched_trees"])
    trial_misses = _trees(trial_col["mismatched_trees"])

    south_current = [t for t in current_misses if t["garden"] == Garden.SOUTH.value]
    north_current = [t for t in current_misses if t["garden"] == Garden.NORTH.value]
    south_trial = [t for t in trial_misses if t["garden"] == Garden.SOUTH.value]
    north_trial = [t for t in trial_misses if t["garden"] == Garden.NORTH.value]

    rationale = [
        f"现用规则验对 {current_col['verified_tree_count']} 株，"
        f"试行规则验对 {trial_col['verified_tree_count']} 株。",
        f"留用现用需人工复查 {len(current_misses)} 株（北园 {len(north_current)}、"
        f"南园 {len(south_current)}）；启用试行需复查 {len(trial_misses)} 株"
        f"（北园 {len(north_trial)}、南园 {len(south_trial)}）。",
        "南园留种母树逢采穗期，错过今天无法补记今年冠形，必须今日人工复查。",
    ]

    # 优先让今日必做的南园复查落在人手内，再比总复查量（尽量少做逐树复查）。
    trial_feasible_today = len(south_trial) <= staff_capacity
    current_feasible_today = len(south_current) <= staff_capacity

    if trial_feasible_today and (
        not current_feasible_today or len(trial_misses) < len(current_misses)
        or (len(trial_misses) == len(current_misses))
    ):
        decision, decision_label = TRIAL, "启用试行规则"
        review_trees = trial_misses
        south_today = south_trial
        north_deferred = len(north_trial)
        rationale.append(
            f"试行规则下南园仅 {len(south_trial)} 株待查，4 人今日可完成采穗母树冠形补记；"
            f"北园 {len(north_trial)} 株无当日时限，可另排期，总逐树复查最少。")
    else:
        decision, decision_label = CURRENT, "留用现用规则"
        review_trees = current_misses
        south_today = south_current
        north_deferred = len(north_current)
        rationale.append("现用规则的当日采穗复查可在人手内完成，且复查量不高于试行。")

    return OpeningAdvice(
        decision=decision,
        decision_label=decision_label,
        retained_rule=decision,
        manual_review_trees=review_trees,
        manual_review_count=len(review_trees),
        south_review_today=south_today,
        north_deferred_trees=north_deferred,
        rationale=rationale,
    )
