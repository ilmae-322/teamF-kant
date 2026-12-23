import hashlib
import importlib.util
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.api.app import create_app
from app.database.store import SQLiteStore
from app.orchestration.mock_workflow import MockWorkflow
from ui.video_review import prepare_preview


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI 미설치")
class VideoPreviewTest(unittest.TestCase):
    def test_authenticated_preview_matches_review_hash(self):
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "original.mp4"
            sample = bytes.fromhex("00000018667479706d703432") + b"fixture bytes"
            source.write_bytes(sample)
            preview, job, digest = prepare_preview(source, root, "sample-task")
            self.assertEqual(digest, hashlib.sha256(sample).hexdigest())
            self.assertIn(digest, preview.read_text(encoding="utf-8"))
            db = SQLiteStore(root / "preview.db")
            with closing(db.connection), patch.dict(
                os.environ, {"LOCAL_API_TOKEN": "test-preview-token", "VIDEO_ARTIFACT_ROOT": directory}
            ):
                self._check_preview(TestClient, db, root, job, digest, sample)

    def test_video_info_reaches_wf06_payload(self):
        import json

        from app.video.approve_preview import approve_preview

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "original.mp4"
            source.write_bytes(bytes.fromhex("00000018667479706d703432") + b"info bytes")
            preview, job, digest = prepare_preview(source, root, "info-task", product_name=" 접이식 텀블러 ")
            self.assertIn("접이식 텀블러", preview.read_text(encoding="utf-8"))
            payload = json.loads(approve_preview(root, job, digest, "tester").read_text(encoding="utf-8"))
            self.assertEqual(payload["info"], {"product_name": "접이식 텀블러"})
            with self.assertRaises(ValueError):
                prepare_preview(source, root, "bad-task", product_name="a\nb")

    def _check_preview(self, test_client, db, root, job, digest, sample):
        app = create_app(MockWorkflow(db))
        headers = {"Authorization": "Bearer test-preview-token"}
        with test_client(app) as client:
            url = f"/jobs/{job}/review/video"
            self.assertEqual(client.get(url).status_code, 401)
            review = client.get(f"/jobs/{job}/review", headers=headers).json()
            self.assertEqual(review["target_hash"], digest)
            self.assertEqual(client.get(url, headers=headers).content, sample)
            ranged = client.get(url, headers={**headers, "Range": "bytes=0-11"})
            self.assertEqual((ranged.status_code, ranged.content), (206, sample[:12]))
            decision = {"request_id": "attempt", "stage": "video", "action": "approve",
                        "review_id": review["review_id"], "target_hash": digest}
            response = client.post(f"/jobs/{job}/review", json=decision, headers=headers)
            self.assertEqual(response.status_code, 409)
            (root / f"{digest}.mp4").write_bytes(sample + b"modified")
            self.assertEqual(client.get(url, headers=headers).status_code, 409)
