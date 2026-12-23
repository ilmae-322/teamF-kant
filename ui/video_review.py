"""Prepare a local HITL 4 preview for an existing, separately generated MP4."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
from uuid import uuid4

from app.database.store import SQLiteStore
from app.orchestration.mock_workflow import MockWorkflow
from app.video.artifact import register_video, verified_review_file


def video_info(product_name: str | None) -> dict:
    """Product name that WF06 writes next to the saved video. Credits come from Higgsfield."""
    name = (product_name or "").strip()
    if len(name) > 80 or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValueError("제품명은 80자 이하의 한 줄로 입력하세요.")
    return {"product_name": name or None}


def prepare_preview(source: Path, root: Path, task_id: str, *,
                    product_name: str | None = None) -> tuple[Path, str, str]:
    job_id = f"preview-{task_id}"
    info = video_info(product_name)
    video = register_video(source, root, job_id=job_id, task_id=task_id)
    digest = video.video_sha256
    db = SQLiteStore(root / "preview.db")
    try:
        with db.transaction():
            db.create_job(job_id=job_id, request_id=job_id, mode="manual",
                          payload={"source_url": "https://example.invalid/local-preview"})
            db.update_job(job_id, status="WAITING_VIDEO_APPROVAL", payload={
                "source_url": "https://example.invalid/local-preview",
                "preview_only": True,
                "video_version": video.video_version,
                "video_result": video.model_dump(mode="json"),
                "video_info": info,
            })
            review = db.get_review(job_id)
            if not review or review["target_hash"] != digest or review["action"]:
                db.save_review(job_id=job_id, review_id=f"{job_id}:video:{uuid4().hex}",
                               stage="video", target_hash=digest)
        snapshot = MockWorkflow(db).snapshot(job_id)
        file = verified_review_file(snapshot, root)
    finally:
        db.connection.close()
    html = root / f"{digest}.html"
    html.write_text(f"""<!doctype html>
<html lang="ko">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HITL 4 영상 미리보기</title>
<style>
body {{ font: 16px system-ui; margin: 2rem auto; padding: 0 1rem; max-width: 42rem; }}
video {{ display: block; max-width: 100%; max-height: 70vh; background: #111; }}
code {{ overflow-wrap: anywhere; }}
</style>
<h1>HITL 4 영상 미리보기</h1>
<p>별도로 제작한 영상의 검수용 사본입니다. 승인 대기 상태입니다.</p>
<video controls playsinline preload="metadata" src="{file.name}"></video>
<p>작업 ID <code>{escape(task_id)}</code></p>
<p>제품명 {escape(info['product_name'] or '기록 없음')}</p>
<p>검토 대상 SHA-256 <code>{digest}</code></p>
</html>""", encoding="utf-8")
    return html, job_id, digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mp4", type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--root", type=Path, default=Path("artifacts/hitl4"))
    parser.add_argument("--product-name", help="Drive 정보 파일에 적을 제품명")
    args = parser.parse_args()
    preview, job_id, digest = prepare_preview(args.mp4, args.root, args.task_id,
                                              product_name=args.product_name)
    print(f"{preview.resolve()}\n{job_id}\n{digest}")
