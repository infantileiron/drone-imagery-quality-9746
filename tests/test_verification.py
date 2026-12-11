"""验片预演业务规则测试（对齐题面给定数字）。"""

import unittest

from app.verification import (
    CURRENT,
    TRIAL,
    Garden,
    RehearsalService,
    StaleReceipt,
    advise,
    build_trees,
)
from app.verification.domain import Frame, ground_truth_frame_id
from app.verification.rehearsal import (
    concurrent_rehearsal,
    percentile_95,
    split_per_tree_sheets,
)
from app.verification.scenarios import (
    expected_headline,
    per_tree_sheets,
    two_garden_sheets,
)


class VerificationCase(unittest.TestCase):
    def setUp(self):
        self.trees = build_trees()
        self.service = RehearsalService(self.trees)
        self.actor = "主管"

    def test_two_garden_sheets_trial_matches_one_of_two_sheets(self):
        result = self.service.rehearse_both(self.actor, two_garden_sheets(self.trees))
        self.assertEqual(result["columns"][TRIAL]["submitted_sheets"], 2)
        self.assertEqual(result["columns"][TRIAL]["sheet_matches"], 1)
        self.assertEqual(result["columns"][CURRENT]["sheet_matches"], 1)

    def test_per_tree_submission_reports_80_of_81_sheets_for_trial(self):
        result = self.service.rehearse_both(self.actor, per_tree_sheets(self.trees))
        trial = result["columns"][TRIAL]
        self.assertEqual(trial["submitted_sheets"], 81)
        self.assertEqual(trial["sheet_matches"], 80)

    def test_headline_verified_tree_counts_match_brief(self):
        for sheets in (two_garden_sheets(self.trees), per_tree_sheets(self.trees)):
            result = self.service.rehearse_both(self.actor, sheets)
            expected = expected_headline()
            self.assertEqual(result["现用验对树数"], expected["现用验对树数"])
            self.assertEqual(result["试行验对树数"], expected["试行验对树数"])
            self.assertEqual(result["columns"][CURRENT]["verified_tree_count"], 4)
            self.assertEqual(result["columns"][TRIAL]["verified_tree_count"], 80)
            self.assertEqual(result["reviewed_tree_count"], 84)

    def test_current_verifies_all_south_and_no_north_trees(self):
        col = self.service.rehearse_both(self.actor, per_tree_sheets(self.trees))["columns"][CURRENT]
        self.assertTrue(all(t["garden"] == Garden.SOUTH.value for t in col["verified_trees"]))
        self.assertEqual(len(col["verified_trees"]), 4)
        self.assertTrue(all(t["garden"] == Garden.NORTH.value for t in col["mismatched_trees"]))
        self.assertEqual(len(col["mismatched_trees"]), 80)

    def test_trial_verifies_all_north_and_no_south_trees(self):
        col = self.service.rehearse_both(self.actor, per_tree_sheets(self.trees))["columns"][TRIAL]
        self.assertTrue(all(t["garden"] == Garden.NORTH.value for t in col["verified_trees"]))
        self.assertEqual(len(col["verified_trees"]), 80)
        self.assertEqual({t["tree"] for t in col["mismatched_trees"]}, {1, 2, 3, 4})

    def test_overlapping_sheets_count_tree_once_and_one_wrong_sheet_fails_tree(self):
        sheets = two_garden_sheets(self.trees)
        # 再加一张覆盖北园 1–10 的重复单，并故意把 1 号树的片号写错。
        wrong = dict(sheets[0].checked_frames)
        wrong[1] = wrong[1] + "-WRONG"
        from app.verification.domain import Sheet
        sheets.append(Sheet("S-DUP", Garden.NORTH, 1, 10, wrong))
        col = self.service.rehearse_both(self.actor, sheets)["columns"][TRIAL]
        # 总株数仍为 84（重叠去重），北园 1 号因一张错单从验对集合剔除。
        self.assertEqual(col["reviewed_tree_count"], 84)
        self.assertEqual(col["verified_tree_count"], 79)
        self.assertIn({"garden": "north", "tree": 1}, col["mismatched_trees"])

    def test_advice_chooses_trial_and_flags_south_today_north_deferred(self):
        result = self.service.rehearse_both(self.actor, per_tree_sheets(self.trees))
        advice = advise(result)
        self.assertEqual(advice.decision, TRIAL)
        self.assertEqual(advice.manual_review_count, 4)
        self.assertEqual({t["tree"] for t in advice.south_review_today}, {1, 2, 3, 4})
        # 试行下北园 80 株全部验对，没有北园树需要补查或延期。
        self.assertEqual(advice.north_deferred_trees, 0)
        self.assertTrue(all(t["garden"] == Garden.SOUTH.value
                            for t in advice.manual_review_trees))

    def test_correction_invalidates_old_receipt_and_blocks_signing(self):
        result = self.service.rehearse_both(self.actor, per_tree_sheets(self.trees))
        receipt_id = result["columns"][TRIAL]["receipt_id"]
        frame, _ = self.service.first_frame(TRIAL, Garden.NORTH, 1)
        self.service.correct_reading("质检", Garden.NORTH, 1, frame, 999)
        with self.assertRaises(StaleReceipt):
            self.service.sign(self.actor, receipt_id, idempotency_key="sign-1")

    def test_new_rehearsal_reflects_corrected_frame_and_can_sign(self):
        before = self.service.rehearse(self.actor, per_tree_sheets(self.trees), TRIAL)
        frame, old_id = self.service.first_frame(TRIAL, Garden.NORTH, 1)
        self.service.correct_reading("质检", Garden.NORTH, 1, frame, 999)
        _, new_id = self.service.first_frame(TRIAL, Garden.NORTH, 1)
        self.assertNotEqual(old_id, new_id)
        refreshed = self.service.rehearse(self.actor, per_tree_sheets(self.trees), TRIAL)
        self.assertEqual(refreshed.draft_version, before.draft_version + 1)
        publication = self.service.sign(self.actor, refreshed.receipt_id, "sign-2")
        self.assertEqual(publication["rule_code"], TRIAL)
        # 现用栏不受草稿更正影响，编辑照常领现用版的片。
        self.assertEqual(
            self.service.current_first_frame(Garden.NORTH, 1)[1],
            self._current_pick(Garden.NORTH, 1),
        )

    def _current_pick(self, garden, number):
        from app.verification.domain import CURRENT_RULE
        return CURRENT_RULE.pick(self.trees[(garden.value, number)])[1]

    def test_sign_retry_with_same_idempotency_key_does_not_republish(self):
        result = self.service.rehearse(self.actor, per_tree_sheets(self.trees), TRIAL)
        first = self.service.sign(self.actor, result.receipt_id, "key-x")
        second = self.service.sign(self.actor, result.receipt_id, "key-x")
        self.assertEqual(first["publication_id"], second["publication_id"])

    def test_rehearsal_idempotency_returns_same_receipt(self):
        sheets = per_tree_sheets(self.trees)
        first = self.service.rehearse(self.actor, sheets, TRIAL, idempotency_key="k")
        second = self.service.rehearse(self.actor, sheets, TRIAL, idempotency_key="k")
        self.assertEqual(first.receipt_id, second.receipt_id)

    def test_concurrent_sign_retries_share_one_publication(self):
        import concurrent.futures

        result = self.service.rehearse(self.actor, per_tree_sheets(self.trees), TRIAL)

        def retry(_):
            return self.service.sign(self.actor, result.receipt_id, "shared-key")

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            publications = list(pool.map(retry, range(8)))
        self.assertEqual(len({p["publication_id"] for p in publications}), 1)

    def test_concurrent_rehearsal_p95_under_120ms_with_four_workers(self):
        batches = split_per_tree_sheets(per_tree_sheets(self.trees), workers=4)
        self.assertEqual(len(batches), 4)
        timing = concurrent_rehearsal(self.service, self.actor, batches,
                                      workers=4, rule_code=TRIAL)
        self.assertEqual(timing["submissions"], 4)
        self.assertLessEqual(timing["p95_wait_ms"], 120)
        self.assertTrue(timing["within_limit"])

    def test_percentile_95_nearest_rank(self):
        samples = list(range(1, 21))  # 1..20，秩 ceil(0.95*20)=19 -> 19
        self.assertEqual(percentile_95(samples), 19)
        self.assertEqual(percentile_95([5, 1, 3, 2, 4]), 5)

    def test_ground_truth_and_rules_are_complementary_across_gardens(self):
        north = self.trees[("north", 1)]
        south = self.trees[("south", 1)]
        self.assertEqual(ground_truth_frame_id(north), north.frame_id(Frame.PRIMARY))
        self.assertEqual(ground_truth_frame_id(south), south.frame_id(Frame.BACKUP))


if __name__ == "__main__":
    unittest.main()
