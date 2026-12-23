"""외부 API 없이 실행되는 공통 계약 테스트."""
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from pydantic import ValidationError
from app.shared.schemas import Candidate, ReviewRequest, ApprovalRecord, AdScript, Scene, ApprovedScript, VideoResult
from app.shared.contracts import (
    content_hash, validate_review, verify_selected_features, candidate_hash,
    validate_script_features, validate_approved_script, row_key, video_operation_id,
)

ROOT = Path(__file__).resolve().parents[1]

class ContractsTest(unittest.TestCase):
    def setUp(self):
        self.candidates = [Candidate.model_validate(x) for x in json.loads((ROOT/"mocks/candidates.json").read_text(encoding="utf-8"))]
        self.request = ReviewRequest(request_id="r1", review_id="v1", stage="product",
            target_hash=candidate_hash(self.candidates), action="approve", product_id="MOCK-P001",
            feature_ids=["F001"])
        self.record = self.record_for(self.request)

    def record_for(self, req):
        return ApprovalRecord(approval_id="a1", job_id="job-1", review_id=req.review_id,
            request_id=req.request_id, stage=req.stage, action=req.action,
            target_hash=req.target_hash, actor_id="authenticated-demo-user", created_at=datetime.now(timezone.utc))

    def script(self, features):
        return AdScript(product_id="MOCK-P001", version=1, target="일상 사용자", hook="일상을 담다",
            script="500ml 텀블러", scenes=[Scene(seconds=8, description="제품 등장", video_prompt="제품 정물")],
            used_feature_ids=features, video_prompt="제품 정물", duration_seconds=8, aspect_ratio="9:16")

    def test_valid_approval(self):
        features = verify_selected_features(self.candidates, self.request, self.record)
        self.assertEqual([f.feature_id for f in features], ["F001"])
        validate_script_features(self.script(["F001"]), features)

    def test_fake_evidence_id(self):
        data = self.candidates[0].model_dump(mode="json")
        data["features"][0]["evidence_ids"] = ["DOES-NOT-EXIST"]
        with self.assertRaises(ValidationError):
            Candidate.model_validate(data)

    def test_different_product_feature(self):
        req = self.request.model_copy(update={"feature_ids":["F003"]})
        with self.assertRaises(ValueError):
            verify_selected_features(self.candidates, req, self.record_for(req))

    def test_unapproved_features(self):
        features = verify_selected_features(self.candidates, self.request, self.record)
        with self.assertRaises(ValueError):
            validate_script_features(self.script(["F002"]), features)

    def test_stale_review(self):
        with self.assertRaises(ValueError):
            validate_review(self.request, review_id="v2", stage="product", target_hash=self.request.target_hash)

    def test_changed_script_prompt_requires_review(self):
        script = self.script(["F001"])
        req = ReviewRequest(request_id="r2", review_id="script-r1", stage="script",
            target_hash=content_hash(script), action="approve")
        record = self.record_for(req)
        validate_approved_script(ApprovedScript(script=script, approval=record), "job-1")
        changed = script.model_copy(update={"video_prompt":"다른 영상"})
        with self.assertRaises(ValueError):
            validate_approved_script(ApprovedScript(script=changed, approval=record), "job-1")

    def test_invalid_scene_duration(self):
        data = self.script(["F001"]).model_dump()
        data["duration_seconds"] = 10
        with self.assertRaises(ValidationError):
            AdScript.model_validate(data)

    def test_stable_ids(self):
        self.assertEqual(row_key("job-1", "MOCK-P001"), "job-1:MOCK-P001")
        self.assertEqual(video_operation_id("job-1", 1), video_operation_id("job-1", 1))
        self.assertNotEqual(video_operation_id("job-1", 1), video_operation_id("job-1", 2))

    def test_completed_requires_file(self):
        with self.assertRaises(ValidationError):
            VideoResult(operation_id="op", video_version=1, provider_task_id="x", status="COMPLETED")

if __name__ == "__main__":
    unittest.main()
