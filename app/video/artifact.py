"""Local MP4 artifacts bound to the HITL 4 review target."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile

from app.shared.contracts import video_operation_id
from app.shared.schemas import VideoResult

PREFIX = "internal://hitl4/"


def video_digest(path: Path) -> str:
    with path.open("rb") as stream:
        if stream.read(12)[4:8] != b"ftyp":
            raise ValueError("MP4 파일이 필요합니다.")
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest()


def register_video(source: Path, root: Path, *, job_id: str, task_id: str,
                   version: int = 1) -> VideoResult:
    root.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=root, suffix=".tmp", delete=False)
    staged = Path(temporary.name)
    try:
        with temporary, source.open("rb") as original:
            copyfileobj(original, temporary)
        digest = video_digest(staged)
        staged.replace(root / f"{digest}.mp4")
    finally:
        staged.unlink(missing_ok=True)
    return VideoResult(
        operation_id=video_operation_id(job_id, version), video_version=version,
        provider_task_id=task_id, status="COMPLETED",
        artifact_ref=f"{PREFIX}{digest}.mp4", video_sha256=digest,
    )


def verified_review_file(snapshot: dict, root: Path) -> Path:
    review = snapshot.get("review") or {}
    raw = snapshot["payload"].get("video_result")
    if (snapshot["status"] != "WAITING_VIDEO_APPROVAL" or
            review.get("stage") != "video" or review.get("action") or raw is None):
        raise KeyError("대기 중인 영상 검토가 없습니다.")
    video = VideoResult.model_validate(raw)
    digest = video.video_sha256 or ""
    if (video.status != "COMPLETED" or not re.fullmatch(r"[0-9a-f]{64}", digest) or
            review.get("target_hash") != digest or video.artifact_ref != f"{PREFIX}{digest}.mp4" or
            video.operation_id != video_operation_id(snapshot["job_id"], video.video_version)):
        raise ValueError("검토 대상 영상과 해시가 일치하지 않습니다.")
    path = root.resolve() / f"{digest}.mp4"
    if path.resolve() != path or video_digest(path) != digest:
        raise ValueError("저장된 영상이 검토 대상과 일치하지 않습니다.")
    return path
