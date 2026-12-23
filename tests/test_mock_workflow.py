import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from pydantic import ValidationError

from app.database.store import SQLiteStore
from app.orchestration.mock_workflow import MockWorkflow
from app.shared.schemas import ReviewRequest


class MockWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.flow = MockWorkflow()
        self.addCleanup(self.flow.store.connection.close)
        self.started = self.flow.start(request_id="local-1", source_url="https://example.com/ranking")

    def request(self, snapshot, **changes):
        review = snapshot["review"]
        data = {"request_id": "req-" + review["review_id"], "review_id": review["review_id"],
                "stage": review["stage"], "target_hash": review["target_hash"], "action": "approve"}
        data.update(changes)
        return ReviewRequest.model_validate(data)

    def approve_analysis(self):
        selected = self.flow.review(self.started["job_id"], self.request(self.started, product_id="MOCK-P001"))
        return self.flow.review(selected["job_id"], self.request(
            selected, product_id="MOCK-P001", feature_ids=["F001"], image_ids=["IMG001"]))

    def test_four_stage_happy_path_is_local_only(self):
        job = self.approve_analysis()
        job = self.flow.review(job["job_id"], self.request(job))
        job = self.flow.review(job["job_id"], self.request(job))
        self.assertEqual(job["status"], "COMPLETED")
        self.assertEqual(job["payload"]["final_result"]["product_id"], "MOCK-P001")
        self.assertTrue(any(x["outcome"] == "NOT_EXECUTED" for x in self.flow.store.audits(job["job_id"])))

    def test_revision_returns_to_script_review_and_changes_version(self):
        job = self.approve_analysis()
        revised = self.flow.review(job["job_id"], self.request(job, action="revise", feedback="첫 문장을 더 짧게"))
        self.assertEqual(revised["status"], "WAITING_SCRIPT_APPROVAL")
        self.assertEqual(revised["payload"]["script_version"], 2)

    def test_duplicate_start_is_idempotent(self):
        again = self.flow.start(request_id="local-1", source_url="https://example.com/ranking")
        self.assertEqual(again["job_id"], self.started["job_id"])

    def test_product_reselect_records_exclusion_and_new_review(self):
        rejected = self.flow.review(self.started["job_id"], self.request(
            self.started, action="reselect", product_id="MOCK-P001"))
        self.assertEqual(rejected["status"], "WAITING_SELECTION")
        self.assertEqual(rejected["payload"]["rejected_product_ids"], ["MOCK-P001"])
        self.assertNotEqual(rejected["review"]["review_id"], self.started["review"]["review_id"])

    def test_new_two_step_product_then_analysis_approval(self):
        selected = self.flow.review(self.started["job_id"], self.request(
            self.started, product_id="MOCK-P001"))
        self.assertEqual(selected["status"], "WAITING_ANALYSIS")
        self.assertEqual(selected["review"]["stage"], "analysis")
        analyzed = self.flow.review(selected["job_id"], self.request(
            selected, product_id="MOCK-P001", feature_ids=["F001"], image_ids=["IMG001"]))
        self.assertEqual(analyzed["status"], "WAITING_SCRIPT_APPROVAL")
        self.assertEqual(analyzed["payload"]["verified_images"][0]["image_id"], "IMG001")

    def test_analysis_reanalyze_does_not_auto_fail(self):
        selected = self.flow.review(self.started["job_id"], self.request(
            self.started, product_id="MOCK-P001"))
        reanalyze = self.flow.review(selected["job_id"], self.request(
            selected, action="reanalyze", feedback="이미지 근거를 다시 확인해 주세요"))
        self.assertEqual(reanalyze["status"], "WAITING_ANALYSIS")
        self.assertEqual(reanalyze["review"]["stage"], "analysis")

    def test_video_revision_requires_new_script_approval(self):
        job = self.approve_analysis()
        job = self.flow.review(job["job_id"], self.request(job))
        revised = self.flow.review(job["job_id"], self.request(job, action="revise", feedback="영상 장면 수정"))
        self.assertEqual(revised["status"], "WAITING_SCRIPT_APPROVAL")
        self.assertEqual(revised["payload"]["script_version"], 2)

    def test_invalid_selection_does_not_consume_review(self):
        before = self.flow.snapshot(self.started["job_id"])
        with self.assertRaises(ValueError):
            self.flow.review(before["job_id"], self.request(before, product_id="MISSING"))
        self.assertEqual(self.flow.snapshot(before["job_id"]), before)
        self.flow.review(before["job_id"], self.request(before, product_id="MOCK-P001"))

    def test_invalid_analysis_does_not_consume_review(self):
        selected = self.flow.review(self.started["job_id"], self.request(self.started, product_id="MOCK-P001"))
        with self.assertRaises(ValueError):
            self.flow.review(selected["job_id"], self.request(selected, product_id="MOCK-P001", feature_ids=["F001"], image_ids=["MISSING"]))
        self.assertEqual(self.flow.snapshot(selected["job_id"]), selected)

    def test_duplicate_approval_returns_original_response(self):
        req = self.request(self.started, product_id="MOCK-P001")
        selected = self.flow.review(self.started["job_id"], req)
        self.flow.review(selected["job_id"], self.request(selected, product_id="MOCK-P001", feature_ids=["F001"]))
        count = len(self.flow.store.audits(selected["job_id"]))
        self.assertEqual(self.flow.review(selected["job_id"], req), selected)
        self.assertEqual(len(self.flow.store.audits(selected["job_id"])), count)
        with self.assertRaises(ValueError):
            self.flow.review(selected["job_id"], req.model_copy(update={"product_id": "MOCK-P002"}))
        with self.assertRaises(ValueError):
            self.flow.review(selected["job_id"], req, actor_id="different-user")

    def test_multiple_reselections_filter_excluded_products(self):
        first = self.flow.review(self.started["job_id"], self.request(self.started, action="reselect", product_id="MOCK-P001"))
        self.assertEqual(first["payload"]["candidate_ids"], ["MOCK-P002"])
        with self.assertRaises(ValueError):
            self.flow.review(first["job_id"], self.request(first, product_id="MOCK-P001"))
        second = self.flow.review(first["job_id"], self.request(first, action="reselect", product_id="MOCK-P002"))
        self.assertEqual(second["status"], "MANUAL_REQUIRED")

    def test_video_regeneration_uses_new_version_and_image(self):
        script = self.approve_analysis()
        self.assertEqual(script["payload"]["script"]["reference_image_url"], "https://example.com/mock-tumbler.jpg")
        video1 = self.flow.review(script["job_id"], self.request(script))
        revised = self.flow.review(video1["job_id"], self.request(video1, action="revise", feedback="장면 수정"))
        self.assertNotIn("approved_script", revised["payload"])
        video2 = self.flow.review(revised["job_id"], self.request(revised))
        self.assertEqual(video2["payload"]["video_version"], 2)
        self.assertNotEqual(video1["review"]["review_id"], video2["review"]["review_id"])
        self.assertEqual(video2["payload"]["video_request"]["reference_image_url"], "https://example.com/mock-tumbler.jpg")
        final = self.flow.review(video2["job_id"], self.request(video2))
        self.assertEqual(final["payload"]["final_result"]["video_version"], 2)

    def test_invalid_stage_action_rejected(self):
        for stage in ("script", "video"):
            with self.subTest(stage=stage), self.assertRaises(ValidationError):
                ReviewRequest(request_id="bad", review_id="bad", target_hash="0"*64, stage=stage, action="reanalyze")

    def test_legacy_product_features_cannot_bypass_analysis(self):
        with self.assertRaises(ValueError):
            self.flow.review(self.started["job_id"], self.request(self.started, product_id="MOCK-P001", feature_ids=["F001"]))
        self.assertIsNone(self.flow.snapshot(self.started["job_id"])["review"]["action"])

    def test_downstream_error_rolls_back_decision_and_audit(self):
        before = self.flow.snapshot(self.started["job_id"])
        count = len(self.flow.store.audits(before["job_id"]))
        with patch.object(self.flow, "_prepare_review", side_effect=RuntimeError("storage error")):
            with self.assertRaises(RuntimeError):
                self.flow.review(before["job_id"], self.request(before, product_id="MOCK-P001"))
        self.assertEqual(self.flow.snapshot(before["job_id"]), before)
        self.assertEqual(len(self.flow.store.audits(before["job_id"])), count)

    def test_concurrent_duplicate_approval_is_applied_once(self):
        req = self.request(self.started, product_id="MOCK-P001")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.flow.review(self.started["job_id"], req), range(2)))
        self.assertEqual(results[0], results[1])
        events = self.flow.store.audits(self.started["job_id"])
        self.assertEqual(sum(e["event_type"] == "REVIEW_DECIDED" for e in events), 1)

    def test_file_store_and_receipt_survive_reopen(self):
        with TemporaryDirectory() as directory:
            path = str(Path(directory) / "jobs.db")
            first = MockWorkflow(SQLiteStore(path))
            start = first.start(request_id="persist", source_url="https://example.com")
            req = self.request(start, product_id="MOCK-P001")
            expected = first.review(start["job_id"], req)
            first.store.connection.close()
            second = MockWorkflow(SQLiteStore(path))
            self.assertEqual(second.review(start["job_id"], req), expected)
            self.assertEqual(second.snapshot(start["job_id"]), expected)
            second.store.connection.close()

    def test_start_request_id_conflict(self):
        with self.assertRaises(ValueError):
            self.flow.start(request_id="local-1", source_url="https://example.com/other")


if __name__ == "__main__":
    unittest.main()
