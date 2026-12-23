"""D의 n8n 계약 리허설. 실제 영상이나 Drive 파일을 만들지 않는다."""

from app.integrations.n8n_client import call_n8n
from app.shared.contracts import validate_approved_script, video_operation_id
from app.shared.schemas import AdScript, ApprovalRecord, FinalResult, VideoRequest, VideoResult


class MockN8nVideoService:
    def __init__(self, call=call_n8n):
        self.call = call

    def _send(self, path, job_id, op, **fields):
        return self.call(path, dict(job_id=job_id, operation_id=op, mode="mock", **fields))

    def submit_video(self, request: VideoRequest) -> VideoResult:
        validate_approved_script(request.approved_script, request.job_id)
        if request.operation_id != video_operation_id(request.job_id, request.video_version):
            raise ValueError("작업 ID 불일치")
        data = self._send("generate-video", request.job_id, request.operation_id,
                          request=request.model_dump(mode="json"))
        result = VideoResult(operation_id=request.operation_id, **data)
        if result.video_version != request.video_version:
            raise ValueError("응답 영상 버전 불일치")
        return result

    def get_video_status(self, operation_id: str, provider_task_id: str,
                         video_version: int) -> VideoResult:
        job_id = operation_id.rpartition(":video:")[0]
        if not job_id or operation_id != video_operation_id(job_id, video_version):
            raise ValueError("제작 작업 ID 불일치")
        data = self._send("check-video-status", job_id, operation_id,
                          provider_task_id=provider_task_id, video_version=video_version)
        result = VideoResult(operation_id=operation_id, **data)
        if (result.provider_task_id, result.video_version) != (provider_task_id, video_version):
            raise ValueError("조회 결과가 다른 영상입니다.")
        return result

    def save_video(self, job_id: str, video: VideoResult, approval: ApprovalRecord,
                   approved_script: AdScript) -> FinalResult:
        if (video.status != "COMPLETED"
                or video.operation_id != video_operation_id(job_id, video.video_version)
                or (approval.job_id, approval.stage, approval.action, approval.target_hash)
                != (job_id, "video", "approve", video.video_sha256)):
            raise ValueError("완성 영상과 일치하는 보관 승인이 필요합니다.")
        op = f"{job_id}:save:{video.video_version}"
        result = FinalResult.model_validate(self._send(
            "save-video", job_id, op, video=video.model_dump(mode="json"),
            approval=approval.model_dump(mode="json"), product_id=approved_script.product_id,
            script_version=approved_script.version))
        if (result.job_id, result.product_id, result.script_version, result.video_version) != (
                job_id, approved_script.product_id, approved_script.version, video.video_version):
            raise ValueError("저장 결과 불일치")
        return result
