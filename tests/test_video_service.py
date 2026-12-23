"""D 영상 서비스: 실제 저장 요청 형식, 저장 영수증, Drive 보상 처리. 네트워크 없음."""
import base64
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.shared.schemas import AdScript, ApprovalRecord, FinalResult, Scene, VideoResult
from app.video.artifact import PREFIX
from app.video.service import MockN8nVideoService

JOB = "job-7f3a"
VIDEO = bytes.fromhex("00000018667479706d703432") + b"approved video"
DIGEST = hashlib.sha256(VIDEO).hexdigest()


def script() -> AdScript:
    return AdScript(product_id="MOCK-P001", version=2, target="office", hook="hook", script="script",
                    used_feature_ids=["F001"], scenes=[Scene(seconds=8, description="d", video_prompt="p")],
                    video_prompt="p", duration_seconds=8, aspect_ratio="9:16",
                    reference_image_url="https://example.invalid/p.jpg", provider_model="seedance_2_5")


def video() -> VideoResult:
    return VideoResult(operation_id=f"{JOB}:video:1", video_version=1, provider_task_id="hf-1",
                       status="COMPLETED", artifact_ref=f"{PREFIX}{DIGEST}.mp4", video_sha256=DIGEST)


def approval() -> ApprovalRecord:
    return ApprovalRecord(approval_id="a", job_id=JOB, review_id="r", request_id="q", stage="video",
                          action="approve", target_hash=DIGEST, actor_id="editor",
                          created_at=datetime.now(timezone.utc))


class FakeN8n:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def __call__(self, path, payload):
        self.calls.append((path, payload))
        return self.reply(payload)


def saved(payload):
    return {"job_id": payload["job_id"], "product_id": payload["product_id"],
            "script_version": payload["script_version"], "video_version": 1,
            "drive_file_id": "video-file-id-123", "drive_url": "https://drive.google.com/file/d/video-file-id-123/view",
            "video_sha256": DIGEST, "bytes": len(VIDEO), "info_file_id": "info-file-id-456",
            "video_info": {"product_name": "접이식 텀블러", "duration_seconds": None, "credits_used": 24}}


class LiveSaveTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        (self.root / f"{DIGEST}.mp4").write_bytes(VIDEO)

    def tearDown(self):
        self.directory.cleanup()

    def test_live_save_sends_approved_file_and_product_name(self):
        n8n = FakeN8n(saved)
        service = MockN8nVideoService(n8n, mode="live", artifact_root=self.root)
        result = service.save_video(JOB, video(), approval(), script(), product_name="접이식 텀블러")
        self.assertIsInstance(result, FinalResult)
        self.assertEqual((result.product_id, result.script_version), ("MOCK-P001", 2))
        path, payload = n8n.calls[0]
        self.assertEqual((path, payload["operation_id"], payload["mode"]), ("save-video", f"{JOB}:save:1", "live"))
        self.assertEqual(base64.b64decode(payload["file_base64"]), VIDEO)
        self.assertEqual(payload["info"], {"product_name": "접이식 텀블러"})
        self.assertNotIn("credits_used", payload["info"])

    def test_changed_file_is_not_sent(self):
        (self.root / f"{DIGEST}.mp4").write_bytes(VIDEO + b"edited")
        n8n = FakeN8n(saved)
        service = MockN8nVideoService(n8n, mode="live", artifact_root=self.root)
        with self.assertRaises(ValueError):
            service.save_video(JOB, video(), approval(), script())
        self.assertEqual(n8n.calls, [])

    def test_compensation_trashes_video_and_info_file(self):
        service = MockN8nVideoService(FakeN8n(saved), mode="live", artifact_root=self.root)
        result = service.save_video(JOB, video(), approval(), script())
        n8n = FakeN8n(lambda p: {"job_id": JOB, "video_version": 1, "status": "COMPENSATED",
                                 "trashed": ["video", "info"], "failed": []})
        service.call = n8n
        self.assertEqual(service.compensate_save(result, "Sheets 기록 실패"), "COMPENSATED")
        path, payload = n8n.calls[0]
        self.assertEqual((path, payload["action"], payload["operation_id"]),
                         ("save-video", "compensate", f"{JOB}:compensate:1"))
        self.assertEqual((payload["drive_file_id"], payload["info_file_id"]),
                         ("video-file-id-123", "info-file-id-456"))

    def test_partial_compensation_needs_a_person(self):
        service = MockN8nVideoService(FakeN8n(saved), mode="live", artifact_root=self.root)
        result = service.save_video(JOB, video(), approval(), script())
        service.call = FakeN8n(lambda p: {"job_id": JOB, "video_version": 1, "status": "MANUAL_REQUIRED",
                                          "trashed": ["video"], "failed": ["info"]})
        self.assertEqual(service.compensate_save(result, "Sheets 기록 실패"), "MANUAL_REQUIRED")
        service.call = FakeN8n(lambda p: {"job_id": JOB, "video_version": 1, "status": "DONE"})
        with self.assertRaises(ValueError):
            service.compensate_save(result, "Sheets 기록 실패")

    def test_mock_mode_never_calls_compensation(self):
        n8n = FakeN8n(saved)
        result = FinalResult.model_validate({k: v for k, v in saved({"job_id": JOB, "product_id": "P",
                                                                      "script_version": 1}).items()
                                             if k in FinalResult.model_fields})
        self.assertEqual(MockN8nVideoService(n8n).compensate_save(result, "test"), "COMPENSATED")
        self.assertEqual(n8n.calls, [])


if __name__ == "__main__":
    unittest.main()
