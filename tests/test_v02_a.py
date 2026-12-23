import json
import unittest
from datetime import datetime

from streamlit.testing.v1 import AppTest

from app.collection.handoff import convert
from app.collection.history import KST
from app.collection.images import with_images
from app.collection.search import parse_detail
from app.orchestration.mock_workflow import MockWorkflow
from app.shared.contracts import candidate_hash, verify_analysis_selection
from app.shared.schemas import (
    ApprovalRecord,
    Candidate,
    ExtractedFeature,
    ReviewRequest,
)
from tests.test_search_a import TEXT, URL, P


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.product = P.model_validate(
            {**P.model_dump(), "image_url": "https://thumbnail.coupangcdn.com/item.jpg"}
        )
        self.detail = parse_detail(self.product, URL, TEXT)

    def test_stable_option(self):
        (image,) = self.detail.images
        self.assertEqual(with_images(self.detail), self.detail)
        other = URL.replace("789", "999")
        alt = self.product.model_copy(
            update={"product_url": type(self.product.product_url)(other)}
        )
        self.assertNotEqual(
            image.image_id, parse_detail(alt, other, TEXT).images[0].image_id
        )
        self.assertEqual(image.evidence_ids, [self.detail.evidence[-1].evidence_id])
        self.assertEqual(self.detail.evidence[-1].source_type, "image")

    def test_legacy(self):
        data = self.detail.model_dump(mode="json")
        del data["images"]
        self.assertEqual(convert([data]), self.detail)
        data["evidence"].pop()
        self.assertEqual(convert([data]).images, self.detail.images)
        with self.assertRaises(ValueError):
            convert([data, data])
        data["evidence"][0]["source_url"] = URL.replace("789", "999")
        with self.assertRaises(ValueError):
            convert([data])

    def test_reject(self):
        for field, value in [
            ("product_id", "another"),
            ("evidence_ids", []),
            ("evidence_ids", ["missing"]),
        ]:
            data = self.detail.model_dump(mode="json")
            data["images"][0][field] = value
            with self.assertRaises(ValueError):
                convert([data])
        data = self.detail.model_dump(mode="json")
        data["images"] *= 2
        with self.assertRaises(ValueError):
            convert([data])

    def test_handoff_to_hitl2(self):
        feature = ExtractedFeature(
            feature_id="F",
            product_id=P.product_id,
            claim="6개",
            evidence_ids=[self.detail.evidence[0].evidence_id],
        )
        c = Candidate(
            detail=self.detail, features=[feature], ad_fit_score=50, reason="fixture"
        )
        base = {
            "stage": "analysis",
            "action": "approve",
            "request_id": "r",
            "review_id": "j:analysis:1",
            "target_hash": candidate_hash([c]),
        }
        request = ReviewRequest(
            **base,
            product_id=P.product_id,
            feature_ids=["F"],
            image_ids=[self.detail.images[0].image_id],
        )
        record = ApprovalRecord(
            **base,
            approval_id="a",
            actor_id="tester",
            job_id="j",
            created_at=datetime.now(KST),
        )
        features, images = verify_analysis_selection([c], request, record)
        self.assertEqual(features[0].evidence_ids, feature.evidence_ids)
        self.assertEqual(images[0].image_url, self.product.image_url)

    def test_ui_to_team_mock(self):
        flow = MockWorkflow()
        self.addCleanup(flow.store.connection.close)
        job = flow.start(request_id="start", source_url="https://example.com")
        at = AppTest.from_string(
            "from ui.product_review import review\nreview(" + repr(job) + ")"
        ).run()
        at.checkbox[0].check().run()
        at.button[0].click().run()
        body = json.loads(at.json[0].value)
        self.assertNotIn("feature_ids", body)
        self.assertNotIn("image_ids", body)
        after = flow.review(
            job["job_id"], ReviewRequest.model_validate(body), actor_id="tester"
        )
        self.assertEqual(after["status"], "WAITING_ANALYSIS")
