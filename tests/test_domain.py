from unittest import TestCase

from app.domain.contracts import DEMOS, MAIN, POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply


ACTOR = {"actor": "canopy-qa", "role": "publisher", "generation": 1}
ISOLATE = {"id": "FT-41", "revision": 2, "reason": "Device metadata confidence does not match samples"}


def update(*rows):
    merged = {row["id"]: row for row in RECORDS}
    merged.update({row["id"]: row for row in rows})
    return list(merged.values())


class ImageryTests(TestCase):
    def test_seed(self):
        for query, expected in DEMOS:
            self.assertEqual(next((row["id"] for row in evaluate(query, RECORDS, POLICY, ACTOR)["items"]), None), expected)

    def test_old_vector_rescales_mm_and_percent(self):
        example = evaluate(MAIN, RECORDS, POLICY, ACTOR)["items"][1]
        self.assertEqual(example["normalized"], {"gsd_cm": 3.5, "focus": 0.83, "shade": 0.12})

    def test_new_schema_only_as_review_fallback(self):
        result = evaluate({**MAIN, "allow_review": True}, RECORDS, POLICY, ACTOR)
        self.assertEqual(result["items"][-1]["review_reason"], "unsupported_feature_version")

    def test_latest_isolation_does_not_fall_back_to_older_vector(self):
        old = {**RECORDS[4], "id": "FT-OLD", "revision": 1}
        change = apply("isolate_quality_vector", ISOLATE, RECORDS, POLICY, ACTOR)["changes"][0]
        self.assertEqual(evaluate(MAIN, update(old, change), POLICY, ACTOR)["items"][0]["id"], "SG-52")

    def test_unrelated_strip_revision_hides_or_demotes_old_measurement(self):
        result = evaluate({**MAIN, "allow_review": True}, update({**RECORDS[0], "revision": 2}), POLICY, ACTOR)
        old = next(row for row in result["items"] if row["id"] == "SG-41")
        self.assertEqual(old["review_reason"], "feature_missing")

    def test_tied_revision_does_not_choose_by_input_order(self):
        duplicate = {**RECORDS[4], "id": "FT-41-D"}
        report = evaluate(MAIN, update(duplicate), POLICY, ACTOR)
        self.assertEqual(report["items"][0]["id"], "SG-52")

    def test_release_requires_finite_quality_values(self):
        change = apply("isolate_quality_vector", ISOLATE, RECORDS, POLICY, ACTOR)["changes"][0]
        payload = {**ISOLATE, "revision": 3, "version": "v2", "measured": 59,
                   "metrics": {"gsd_cm": 3, "sharpness": float("nan"), "shade": 0.05}}
        with self.assertRaisesRegex(ValueError, "sharpness"):
            apply("restore_quality_vector", payload, update(change), POLICY, ACTOR)

    def test_restore_reintroduces_latest_vector(self):
        isolated = apply("isolate_quality_vector", ISOLATE, RECORDS, POLICY, ACTOR)["changes"][0]
        payload = {**ISOLATE, "revision": 3, "version": "v2", "measured": 59,
                   "metrics": {"gsd_cm": 3, "sharpness": 0.95, "shade": 0.05}}
        restored = apply("restore_quality_vector", payload, update(isolated), POLICY, ACTOR)["changes"][0]
        self.assertEqual(evaluate(MAIN, update(restored), POLICY, ACTOR)["items"][0]["feature_revision"], 4)

    def test_window_rejects_end_before_start(self):
        with self.assertRaisesRegex(ValueError, "end tree"):
            evaluate({**MAIN, "end_tree": 9}, RECORDS, POLICY, ACTOR)
