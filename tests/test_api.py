"""실제 외부 호출 없이 HTTP 인증과 4단계 승인 경계를 검사한다."""
import importlib.util
import os
import unittest
from unittest.mock import patch

from app.api.app import create_app
from app.orchestration.mock_workflow import MockWorkflow


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI 미설치: HTTP 검증 미실행")
class ApiTest(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        self.env = patch.dict(os.environ, {"LOCAL_API_TOKEN": "local-test-token", "LOCAL_APPROVER_ID": "tester"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.flow = MockWorkflow()
        self.addCleanup(self.flow.store.connection.close)
        self.client = TestClient(create_app(self.flow))
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer local-test-token"}

    def test_auth_and_input(self):
        body = {"request_id": "http-start", "source_url": "https://example.com"}
        self.assertEqual(self.client.post("/jobs", json=body).status_code, 401)
        self.assertEqual(self.client.post("/jobs", json={**body, "mode": "live"}, headers=self.headers).status_code, 422)
        self.assertEqual(self.client.get("/jobs/missing/result", headers=self.headers).status_code, 404)

    def test_four_approvals_replay_and_revision(self):
        started = self.client.post("/jobs", json={"request_id": "http-start", "source_url": "https://example.com"}, headers=self.headers)
        self.assertEqual(started.status_code, 202)
        job_id = started.json()["job_id"]
        def decide(action="approve", **extra):
            review = self.client.get(f"/jobs/{job_id}/review", headers=self.headers).json()
            body = {"request_id": "http-" + review["review_id"], "review_id": review["review_id"],
                    "stage": review["stage"], "target_hash": review["target_hash"], "action": action, **extra}
            response = self.client.post(f"/jobs/{job_id}/review", json=body, headers=self.headers)
            self.assertEqual(response.status_code, 202, response.text)
            return body, response.json()
        body, selected = decide(product_id="MOCK-P001")
        duplicate = self.client.post(f"/jobs/{job_id}/review", json=body, headers=self.headers)
        self.assertEqual(duplicate.json(), selected)
        decide(product_id="MOCK-P001", feature_ids=["F001"], image_ids=["IMG001"])
        decide()
        decide(action="revise", feedback="다른 장면으로 수정")
        decide()
        _, completed = decide()
        self.assertEqual(completed["status"], "COMPLETED")
        self.assertEqual(completed["payload"]["final_result"]["video_version"], 2)
        self.assertEqual(completed["review"]["actor_id"], "tester")


if __name__ == "__main__":
    unittest.main()
