"""D 영상 서비스: 실제 저장 요청 형식, 저장 영수증, Drive 보상 처리. 네트워크 없음."""
import base64
import hashlib
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.shared.schemas import AdScript, ApprovalRecord, FinalResult, Scene, VideoResult
from app.video.artifact import PREFIX, verified_review_file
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

    def test_mock_save_result_never_calls_compensation(self):
        n8n = FakeN8n(saved)
        result = FinalResult(job_id=JOB, product_id="P", script_version=1, video_version=1,
                             drive_file_id="mock-drive-1", drive_url="https://example.com/mock-drive/x/1")
        self.assertEqual(MockN8nVideoService(n8n).compensate_save(result, "test"), "COMPENSATED")
        self.assertEqual(n8n.calls, [])


class LangGraphCallsAsIsTest(unittest.TestCase):
    """LangGraph는 모드를 정하지 않고 기본 서비스로 save_video만 부른다. 영상이 정한다."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_mock_video_gets_mock_save(self):
        n8n = FakeN8n(lambda p: {"job_id": JOB, "product_id": "MOCK-P001", "script_version": 2,
                                 "video_version": 1, "drive_file_id": "mock:x", "drive_url": "https://example.invalid/m"})
        mock_video = video().model_copy(update={"artifact_ref": "mock/approved-v1.mp4"})
        MockN8nVideoService(n8n, artifact_root=self.root).save_video(JOB, mock_video, approval(), script())
        path, payload = n8n.calls[0]
        self.assertEqual((path, payload["mode"]), ("save-video", "mock"))
        self.assertNotIn("file_base64", payload)

    def test_real_video_gets_real_save_without_any_mode_setting(self):
        (self.root / f"{DIGEST}.mp4").write_bytes(VIDEO)
        n8n = FakeN8n(saved)
        service = MockN8nVideoService(n8n, artifact_root=self.root)  # default arguments
        result = service.save_video(JOB, video(), approval(), script(), product_name="접이식 텀블러")
        path, payload = n8n.calls[0]
        self.assertEqual((path, payload["mode"]), ("save-video", "live"))
        self.assertEqual(base64.b64decode(payload["file_base64"]), VIDEO)
        # A real save is compensated for real, even from a default service.
        service.call = FakeN8n(lambda p: {"job_id": JOB, "video_version": 1, "status": "COMPENSATED",
                                          "trashed": ["video", "info"], "failed": []})
        self.assertEqual(service.compensate_save(result, "Sheets 기록 실패"), "COMPENSATED")
        self.assertEqual(service.call.calls[0][1]["action"], "compensate")


def wf05(status="UNKNOWN", url="https://cdn.higgsfield.ai/out/v.mp4"):
    def reply(payload):
        data = {"video_version": 1, "provider_task_id": "hf-1", "status": status}
        if status == "UNKNOWN":
            data["error_code"] = "ARTIFACT_NOT_VERIFIED"
            if url:
                data["result_url"] = url
        return data
    return FakeN8n(reply)


class FetchForReviewTest(unittest.TestCase):
    """WF05가 완료를 알리면 영상을 받아 해시를 계산하고 HITL 4 검수 파일로 둔다."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.requests = []

    def tearDown(self):
        self.directory.cleanup()

    def service(self, handler, n8n=None, mode="live"):
        def record(request):
            self.requests.append(str(request.url))
            return handler(request)
        http = httpx.Client(transport=httpx.MockTransport(record))
        self.addCleanup(http.close)
        return MockN8nVideoService(n8n or wf05(), mode=mode, artifact_root=self.root, http=http)

    def check(self, service):
        with patch.dict("os.environ", {"VIDEO_RESULT_HOSTS": "higgsfield.ai"}):
            return service.get_video_status(f"{JOB}:video:1", "hf-1", 1)

    def leftovers(self):
        return [p.name for p in self.root.iterdir() if p.suffix in (".download", ".tmp")]

    def test_finished_video_becomes_hitl4_review_file(self):
        result = self.check(self.service(lambda r: httpx.Response(200, content=VIDEO)))
        self.assertEqual((result.status, result.video_sha256), ("COMPLETED", DIGEST))
        self.assertEqual(result.artifact_ref, f"{PREFIX}{DIGEST}.mp4")
        self.assertEqual((self.root / f"{DIGEST}.mp4").read_bytes(), VIDEO)
        self.assertEqual(self.leftovers(), [])
        # The same check the HITL 4 preview API runs before playing the file.
        snapshot = {"job_id": JOB, "status": "WAITING_VIDEO_APPROVAL",
                    "review": {"stage": "video", "action": None, "target_hash": DIGEST},
                    "payload": {"video_result": result.model_dump(mode="json")}}
        self.assertEqual(verified_review_file(snapshot, self.root).read_bytes(), VIDEO)

    def test_other_host_is_never_requested(self):
        n8n = wf05(url="https://evil.example/v.mp4")
        result = self.check(self.service(lambda r: httpx.Response(200, content=VIDEO), n8n))
        self.assertEqual((result.status, result.error_code), ("UNKNOWN", "ARTIFACT_HOST_NOT_ALLOWED"))
        self.assertEqual(self.requests, [])

    def test_redirect_to_other_host_is_refused(self):
        def handler(request):
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        result = self.check(self.service(handler))
        self.assertEqual(result.error_code, "ARTIFACT_HOST_NOT_ALLOWED")
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.leftovers(), [])

    def test_redirect_within_allowed_hosts_is_followed(self):
        def handler(request):
            if request.url.host == "cdn.higgsfield.ai":
                return httpx.Response(302, headers={"location": "https://files.higgsfield.ai/v.mp4"})
            return httpx.Response(200, content=VIDEO)
        self.assertEqual(self.check(self.service(handler)).status, "COMPLETED")

    def test_failed_or_bad_download_is_reported_not_resubmitted(self):
        n8n = wf05()
        result = self.check(self.service(lambda r: httpx.Response(404), n8n))
        self.assertEqual((result.status, result.error_code), ("UNKNOWN", "ARTIFACT_DOWNLOAD_FAILED"))
        result = self.check(self.service(lambda r: httpx.Response(200, content=b"<html>not a video"), n8n))
        self.assertEqual((result.status, result.error_code), ("UNKNOWN", "ARTIFACT_INVALID"))
        self.assertEqual([path for path, _ in n8n.calls], ["check-video-status", "check-video-status"])
        self.assertEqual(self.leftovers(), [])

    def test_no_result_url_means_no_download(self):
        self.assertEqual(self.check(self.service(lambda r: httpx.Response(200), wf05("PROCESSING"))).status,
                         "PROCESSING")
        # Mock WF05 never sends a result URL, so a default (mock) service downloads nothing.
        mock = self.check(self.service(lambda r: httpx.Response(200, content=VIDEO), wf05(url=None), mode="mock"))
        self.assertEqual(mock.error_code, "ARTIFACT_NOT_VERIFIED")
        self.assertEqual(self.requests, [])



class StatusModeFromTaskIdTest(unittest.TestCase):
    def test_real_task_id_gets_live_lookup_and_mock_id_gets_mock(self):
        def reply(payload):
            return {"video_version": 1, "provider_task_id": payload["provider_task_id"], "status": "PROCESSING"}
        n8n = FakeN8n(reply)
        service = MockN8nVideoService(n8n)  # default arguments, as LangGraph would build it
        service.get_video_status(f"{JOB}:video:1", "72598cdb-ef78-488e-b838-bc90bda996f8", 1)
        service.get_video_status(f"{JOB}:video:1", f"mock:{JOB}:video:1", 1)
        self.assertEqual([p["mode"] for _, p in n8n.calls], ["live", "mock"])
        self.assertEqual({path for path, _ in n8n.calls}, {"check-video-status"})


class DefaultHostsTest(unittest.TestCase):
    def test_real_cdn_host_is_allowed_but_not_all_of_cloudfront(self):
        from app.video.download import check_url
        with patch.dict("os.environ", {"VIDEO_RESULT_HOSTS": ""}):
            check_url("https://d8j0ntlcm91z4.cloudfront.net/user/x/hf_1.mp4")
            with self.assertRaises(Exception):
                check_url("https://someone-else.cloudfront.net/v.mp4")


class LiveSubmitClaimTest(unittest.TestCase):
    def request(self):
        from app.shared.contracts import content_hash
        from app.shared.schemas import ApprovedScript, VideoRequest
        approved = script()
        record = ApprovalRecord(approval_id="a2", job_id=JOB, review_id="r2", request_id="q2",
                                stage="script", action="approve", target_hash=content_hash(approved),
                                actor_id="editor", created_at=datetime.now(timezone.utc))
        return VideoRequest(job_id=JOB, operation_id=f"{JOB}:video:1", video_version=1,
                            approved_script=ApprovedScript(script=approved, approval=record),
                            reference_image_url=approved.reference_image_url)

    def test_live_submit_is_claimed_once_and_never_resent(self):
        with tempfile.TemporaryDirectory() as directory:
            n8n = FakeN8n(lambda p: {"provider_task_id": "hf-1", "status": "PROCESSING", "video_version": 1})
            service = MockN8nVideoService(n8n, mode="live", artifact_root=Path(directory))
            service.submit_video(self.request())
            path, payload = n8n.calls[0]
            self.assertEqual((path, payload["mode"]), ("generate-video", "live"))
            self.assertEqual(payload["claimed_operation_id"], f"{JOB}:video:1")
            with self.assertRaisesRegex(ValueError, "이미 제출한"):
                service.submit_video(self.request())
            self.assertEqual(len(n8n.calls), 1)

    def test_failed_live_submit_keeps_its_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            def lost(payload):
                raise httpx.ReadTimeout("no answer")
            service = MockN8nVideoService(FakeN8n(lost), mode="live", artifact_root=Path(directory))
            with self.assertRaises(httpx.ReadTimeout):
                service.submit_video(self.request())
            with self.assertRaisesRegex(ValueError, "이미 제출한"):
                service.submit_video(self.request())

    def test_mock_submit_has_no_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            n8n = FakeN8n(lambda p: {"provider_task_id": f"mock:{JOB}:video:1", "status": "PROCESSING",
                                     "video_version": 1})
            service = MockN8nVideoService(n8n, artifact_root=Path(directory))
            service.submit_video(self.request())
            service.submit_video(self.request())
            self.assertNotIn("claimed_operation_id", n8n.calls[0][1])
            self.assertFalse((Path(directory) / "claims").exists())

if __name__ == "__main__":
    unittest.main()
