"""Record a local HITL 4 approval and prepare its private WF06 test payload."""
import argparse
import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.database.store import SQLiteStore
from app.orchestration.mock_workflow import MockWorkflow
from app.shared.schemas import ApprovalRecord, VideoResult
from app.video.artifact import verified_review_file


def approve_preview(root: Path, job_id: str, target_hash: str, actor_id: str) -> Path:
    with_path = root / "preview.db"
    if not with_path.is_file() or not actor_id.strip():
        raise ValueError("검수 데이터베이스와 승인자 ID가 필요합니다.")
    db = SQLiteStore(with_path)
    try:
        with db.transaction():
            snapshot = MockWorkflow(db).snapshot(job_id)
            if snapshot["status"] == "VIDEO_SAVED_TEST":
                raise ValueError("이미 Drive 재조회가 확인된 작업입니다.")
            review = snapshot["review"]
            if not snapshot["payload"].get("preview_only") or not review:
                raise ValueError("별도 생성 영상의 로컬 검토만 지원합니다.")
            if review["target_hash"] != target_hash:
                raise ValueError("요청한 해시와 현재 검토 대상이 다릅니다.")
            payload = snapshot["payload"]
            video = VideoResult.model_validate(payload["video_result"])
            if review["action"]:
                approval = ApprovalRecord.model_validate(payload["video_test_approval"])
                if approval.actor_id != actor_id or approval.target_hash != target_hash:
                    raise ValueError("기존 승인과 일치하지 않습니다.")
                file = root / f"{target_hash}.mp4"
            else:
                file = verified_review_file(snapshot, root)
                approval = ApprovalRecord(
                    approval_id=f"approval-{uuid4().hex}", job_id=job_id,
                    review_id=review["review_id"], request_id=f"local-approve-{uuid4().hex}",
                    stage="video", action="approve", target_hash=target_hash,
                    actor_id=actor_id, created_at=datetime.now(timezone.utc),
                )
                db.connection.execute(
                    """UPDATE reviews SET request_id=?, actor_id=?, action='approve', decided_at=?
                       WHERE review_id=? AND action IS NULL""",
                    (approval.request_id, actor_id, approval.created_at.isoformat(), approval.review_id),
                )
                payload["video_test_approval"] = approval.model_dump(mode="json")
                db.update_job(job_id, status="VIDEO_APPROVED_FOR_TEST", payload=payload)
                db.audit(job_id, "VIDEO_TEST_APPROVED", "APPROVED",
                         {"actor_id": actor_id, "target_hash": target_hash, "review_id": approval.review_id})
            video_bytes = file.read_bytes()
            if hashlib.sha256(video_bytes).hexdigest() != target_hash:
                raise ValueError("승인한 MP4의 해시가 변경됐습니다.")
        output = root / f"{job_id}-wf06.json"
        output.write_text(json.dumps({
            "job_id": job_id, "operation_id": f"{job_id}:save:{video.video_version}",
            "mode": "live", "approval": approval.model_dump(mode="json"),
            "video": video.model_dump(mode="json"),
            "info": payload.get("video_info", {}),
            "file_base64": base64.b64encode(video_bytes).decode("ascii"),
        }), encoding="utf-8")
        return output
    finally:
        db.connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("artifacts/hitl4"))
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--target-hash", required=True)
    parser.add_argument("--actor-id", required=True)
    args = parser.parse_args()
    print(approve_preview(args.root, args.job_id, args.target_hash, args.actor_id).resolve())
