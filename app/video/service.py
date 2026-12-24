"""D의 n8n 영상 서비스.

실제로 할지 모의로 할지는 데이터가 정한다. LangGraph는 모드를 몰라도 된다.
- 상태 조회: 실제 Higgsfield 작업 ID면 실제 조회(WF05 live), mock: ID면 모의 조회.
  완성 영상 주소를 받으면 내려받아 HITL 4 검수 파일로 만든다. 저장은 하지 않는다.
- 저장: 영상이 검수 파일(internal://hitl4/<sha256>.mp4)이면 실제 Drive 저장, 아니면 모의 저장.
- 보상: 실제로 저장한 결과면 Drive 휴지통으로, 모의 결과면 아무것도 호출하지 않는다.
- 영상 요청: mode="live"로 만든 서비스만 실제 제출한다. 작업마다 한 번만 보내도록 기록(claim)하고,
  기록이 이미 있으면 보내지 않는다. 한도(길이·크레딧·생성 횟수)는 WF04가 확인한다.
"""
import base64
import hashlib
import json
import os
from pathlib import Path

import httpx

from app.integrations.n8n_client import call_n8n
from app.shared.contracts import validate_approved_script, video_operation_id
from app.shared.schemas import AdScript, ApprovalRecord, FinalResult, VideoRequest, VideoResult
from app.video.artifact import PREFIX, register_video
from app.video.download import HostNotAllowed, download_result

# WF06 받는 MP4 한도. base64로 늘어나도 n8n 기본 요청 한도(16 MB) 안에 들어간다.
MAX_VIDEO_BYTES = 11_000_000
FINAL_FIELDS = tuple(FinalResult.model_fields)


def save_payload(*, job_id: str, video: VideoResult, approval: ApprovalRecord, product_id: str,
                 script_version: int, product_name: str | None, video_bytes: bytes) -> dict:
    """WF06-dev 저장 요청 본문. 서비스와 로컬 검수(approve_preview)가 같은 형식을 쓴다."""
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError("WF06로 보낼 수 있는 영상 크기(11 MB)를 넘었습니다.")
    return {
        "job_id": job_id, "operation_id": f"{job_id}:save:{video.video_version}", "mode": "live",
        "approval": approval.model_dump(mode="json"), "video": video.model_dump(mode="json"),
        "product_id": product_id, "script_version": script_version,
        "info": {"product_name": product_name},
        "file_base64": base64.b64encode(video_bytes).decode("ascii"),
    }


class MockN8nVideoService:
    def __init__(self, call=call_n8n, *, mode: str = "mock", artifact_root: Path | None = None,
                 http: httpx.Client | None = None):
        if mode not in ("mock", "live"):
            raise ValueError("mode는 mock 또는 live")
        self.call = call
        self.mode = mode
        self.root = Path(artifact_root or os.environ.get("VIDEO_ARTIFACT_ROOT", "artifacts/hitl4"))
        self.http = http

    def _send(self, path, job_id, op, **fields):
        return self.call(path, dict(job_id=job_id, operation_id=op, mode=self.mode, **fields))

    def submit_video(self, request: VideoRequest) -> VideoResult:
        validate_approved_script(request.approved_script, request.job_id)
        if request.operation_id != video_operation_id(request.job_id, request.video_version):
            raise ValueError("작업 ID 불일치")
        extra = {}
        if self.mode == "live":
            self._claim(request.operation_id)
            extra["claimed_operation_id"] = request.operation_id
        data = self._send("generate-video", request.job_id, request.operation_id,
                          request=request.model_dump(mode="json"), **extra)
        result = VideoResult(operation_id=request.operation_id, **data)
        if result.video_version != request.video_version:
            raise ValueError("응답 영상 버전 불일치")
        return result

    def get_video_status(self, operation_id: str, provider_task_id: str,
                         video_version: int) -> VideoResult:
        job_id = operation_id.rpartition(":video:")[0]
        if not job_id or operation_id != video_operation_id(job_id, video_version):
            raise ValueError("제작 작업 ID 불일치")
        # A real Higgsfield task id gets a real lookup; mock ids stay on the mock lookup.
        mode = "mock" if provider_task_id.startswith("mock:") else "live"
        data = self.call("check-video-status", dict(
            job_id=job_id, operation_id=operation_id, mode=mode,
            provider_task_id=provider_task_id, video_version=video_version))
        # WF05 puts the finished file's URL beside the VideoResult fields.
        result_url = data.pop("result_url", None)
        result = VideoResult(operation_id=operation_id, **data)
        if (result.provider_task_id, result.video_version) != (provider_task_id, video_version):
            raise ValueError("조회 결과가 다른 영상입니다.")
        if result.error_code == "ARTIFACT_NOT_VERIFIED" and result_url:
            return self._fetch_for_review(job_id, result, result_url)
        return result

    def _fetch_for_review(self, job_id: str, pending: VideoResult, url: str) -> VideoResult:
        """완성 영상을 내려받아 해시를 계산하고 HITL 4 검수 파일로 둔다.

        성공하면 internal://hitl4/<sha256>.mp4 참조가 있는 COMPLETED를 돌려준다. C는 이 해시를
        HITL 4 target_hash로 쓰고, 미리보기 API가 같은 파일을 재생한다. 실패해도 영상을 다시
        만들지 않고 UNKNOWN과 오류 코드만 돌려준다. 다음 상태 조회에서 다시 내려받을 수 있다.
        """
        try:
            temporary = download_result(url, self.root, client=self.http)
        except HostNotAllowed:
            return pending.model_copy(update={"error_code": "ARTIFACT_HOST_NOT_ALLOWED"})
        except (httpx.HTTPError, ValueError, OSError):
            return pending.model_copy(update={"error_code": "ARTIFACT_DOWNLOAD_FAILED"})
        try:
            return register_video(temporary, self.root, job_id=job_id,
                                  task_id=pending.provider_task_id, version=pending.video_version)
        except (ValueError, OSError):
            return pending.model_copy(update={"error_code": "ARTIFACT_INVALID"})
        finally:
            temporary.unlink(missing_ok=True)

    def save_video(self, job_id: str, video: VideoResult, approval: ApprovalRecord,
                   approved_script: AdScript, *, product_name: str | None = None) -> FinalResult:
        """HITL 4 승인본을 저장한다. product_name은 LangGraph가 selected_product.name을 넘긴다."""
        if (video.status != "COMPLETED"
                or video.operation_id != video_operation_id(job_id, video.video_version)
                or (approval.job_id, approval.stage, approval.action, approval.target_hash)
                != (job_id, "video", "approve", video.video_sha256)):
            raise ValueError("완성 영상과 일치하는 보관 승인이 필요합니다.")
        op = f"{job_id}:save:{video.video_version}"
        real = self._is_real(video)
        if real:
            data = self.call("save-video", save_payload(
                job_id=job_id, video=video, approval=approval, product_id=approved_script.product_id,
                script_version=approved_script.version, product_name=product_name,
                video_bytes=self._approved_bytes(video)))
        else:
            data = self.call("save-video", dict(
                job_id=job_id, operation_id=op, mode="mock", video=video.model_dump(mode="json"),
                approval=approval.model_dump(mode="json"), product_id=approved_script.product_id,
                script_version=approved_script.version))
        result = FinalResult.model_validate({k: data.get(k) for k in FINAL_FIELDS})
        if (result.job_id, result.product_id, result.script_version, result.video_version) != (
                job_id, approved_script.product_id, approved_script.version, video.video_version):
            raise ValueError("저장 결과 불일치")
        if real:
            self._write_receipt(op, data)
        return result

    def compensate_save(self, result: FinalResult, reason: str) -> str:
        """저장한 영상과 정보 파일을 Drive 휴지통으로 옮긴다.

        반환값: COMPENSATED(모두 이동) 또는 MANUAL_REQUIRED(사람 확인 필요).
        자동으로 다시 시도하지 않는다. 모의 저장 결과는 외부 파일이 없으므로 호출 없이 COMPENSATED.
        """
        receipt = self._read_receipt(f"{result.job_id}:save:{result.video_version}")
        if receipt is None and not str(result.drive_url).startswith("https://drive.google.com/"):
            return "COMPENSATED"
        if receipt is not None and receipt.get("drive_file_id") != result.drive_file_id:
            raise ValueError("저장 영수증과 보상 대상이 다릅니다.")
        op = f"{result.job_id}:compensate:{result.video_version}"
        data = self._send("save-video", result.job_id, op, action="compensate",
                          video_version=result.video_version, drive_file_id=result.drive_file_id,
                          info_file_id=(receipt or {}).get("info_file_id"), reason=reason)
        status = data.get("status")
        if (data.get("job_id"), data.get("video_version")) != (result.job_id, result.video_version) \
                or status not in ("COMPENSATED", "MANUAL_REQUIRED"):
            raise ValueError("보상 결과 불일치")
        return status

    # -- 실제 저장 전용: 승인 파일과 저장 영수증 --

    @staticmethod
    def _is_real(video: VideoResult) -> bool:
        return bool(video.video_sha256) and video.artifact_ref == f"{PREFIX}{video.video_sha256}.mp4"

    def _approved_bytes(self, video: VideoResult) -> bytes:
        digest = video.video_sha256 or ""
        if video.artifact_ref != f"{PREFIX}{digest}.mp4":
            raise ValueError("승인 영상 파일 참조가 아닙니다.")
        # Read once and hash those same bytes, so what is sent is what was approved.
        data = (self.root / f"{digest}.mp4").read_bytes()
        if data[4:8] != b"ftyp" or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("승인 후 영상 파일이 바뀌었습니다.")
        return data

    def _claim(self, op: str) -> None:
        """유료 제출을 작업마다 한 번만 하도록 기록한다. 응답이 없거나 실패해도 지우지 않는다.

        이미 기록이 있으면 같은 작업을 다시 보내지 않는다. 다시 만들지는 사람이 HITL 4에서 정하고,
        그때는 video_version이 올라간 새 작업이 된다.
        """
        path = self.root / "claims" / f"{op.replace(':', '_')}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as file:
                json.dump({"operation_id": op}, file)
        except FileExistsError:
            raise ValueError(f"이미 제출한 영상 작업입니다: {op}. 다시 보내지 않습니다.") from None

    def _receipt_path(self, op: str) -> Path:
        return self.root / "receipts" / f"{op.replace(':', '_')}.json"

    def _write_receipt(self, op: str, data: dict) -> None:
        path = self._receipt_path(op)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def _read_receipt(self, op: str) -> dict | None:
        path = self._receipt_path(op)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
