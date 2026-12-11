"""开班预演演示：

python3 -m app.verification.demo
"""

from dataclasses import asdict

from .advisory import advise
from .domain import CURRENT, TRIAL, build_trees
from .rehearsal import concurrent_rehearsal, split_per_tree_sheets
from .scenarios import per_tree_sheets, two_garden_sheets
from .service import RehearsalService


def _line(title):
    return f"\n=== {title} ==="


def run_demo():
    trees = build_trees()
    service = RehearsalService(trees)
    actor = "园务主管"
    out = []

    # 场景一：两园各交一张，试行栏按张只对一张（北园那张）。
    two_sheets = two_garden_sheets(trees)
    first = service.rehearse_both(actor, two_sheets, idempotency_key="two-garden")
    out.append(_line("场景一：北园、南园各交一张（共 2 张）"))
    out.append(f"现用栏按张对 {first['columns'][CURRENT]['sheet_matches']} 张，"
               f"试行栏按张对 {first['columns'][TRIAL]['sheet_matches']} 张")
    out.append(f"现用验对树数：{first['现用验对树数']}（南园 4 株全对，北园 0 株）")
    out.append(f"试行验对树数：{first['试行验对树数']}（北园 80 株全对，南园 0 株）")

    # 场景二：北园一树一张，81 张里试行栏按张对 80 张；按株去重后树数不变。
    many_sheets = per_tree_sheets(trees)
    second = service.rehearse_both(actor, many_sheets, idempotency_key="per-tree")
    out.append(_line("场景二：北园一树一张，南园合交一张（共 81 张）"))
    out.append(f"试行栏按张对 {second['columns'][TRIAL]['sheet_matches']} / "
               f"{second['columns'][TRIAL]['submitted_sheets']} 张")
    out.append(f"现用验对树数：{second['现用验对树数']}")
    out.append(f"试行验对树数：{second['试行验对树数']}（树号重叠按株去重，与场景一一致）")

    # 开班建议。
    advice = advise(second)
    out.append(_line("开班建议"))
    out.append(f"决定：{advice.decision_label}（{advice.decision}）")
    out.append(f"需人工复查 {advice.manual_review_count} 株，全部为南园留种母树，"
               f"今日采穗期内完成；北园 {advice.north_deferred_trees} 株待延期"
               f"（试行下北园 80 株已全部验对）。")
    for reason in advice.rationale:
        out.append(f"· {reason}")

    # 4 人并发验片，p95 回执时延。
    batches = split_per_tree_sheets(many_sheets, workers=4)
    timing = concurrent_rehearsal(service, actor, batches, workers=4,
                                  rule_code=TRIAL, idempotency_prefix="concurrent")
    out.append(_line("4 人并发预演（81 张分 4 批，等回执取第 95 百分位）"))
    out.append(f"p95 等待 {timing['p95_wait_ms']:.3f} 毫秒，"
               f"上限 120 毫秒，达标：{timing['within_limit']}")

    # 质检更正草稿读数：旧回执失效、签发被拒；新预演反映更正后的首片。
    trial_receipt = second["columns"][TRIAL]["receipt_id"]
    before_frame, _ = service.first_frame(TRIAL, "north", 1)
    service.correct_reading("质检", "north", 1, before_frame, 999)
    out.append(_line("质检更正北园 1 号树一条影像带读数"))
    try:
        service.sign(actor, trial_receipt, idempotency_key="stale-sign")
    except Exception as exc:  # noqa: BLE001 - 演示需要展示拒绝
        out.append(f"旧回执 {trial_receipt} 签发结果：拒绝（{type(exc).__name__}: {exc}）")
    refreshed = service.rehearse(actor, many_sheets, rule_code=TRIAL,
                                 idempotency_key="after-correction")
    publication = service.sign(actor, refreshed.receipt_id, idempotency_key="final-sign")
    out.append(f"新预演试行验对树数：{refreshed.verified_tree_count}（被更正株若选片变化则转人工）")
    out.append(f"主管核过新回执后签发：{publication['publication_id']}，"
               f"草稿版本 {publication['draft_version']}")
    again = service.sign(actor, refreshed.receipt_id, idempotency_key="final-sign")
    out.append(f"丢信重试同一幂等键返回同一发布号 {again['publication_id']}，未重复发布")
    out.append(f"编辑仍可领现用版首片：{service.current_first_frame('north', 1)[1]}")

    return "\n".join(out), {"two_garden": first, "per_tree": second,
                            "advice": asdict(advice), "timing": {
                                "p95_wait_ms": timing["p95_wait_ms"],
                                "within_limit": timing["within_limit"]},
                            "publication": publication}


def main():
    text, _ = run_demo()
    print(text)


if __name__ == "__main__":
    main()
