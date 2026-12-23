"""FastAPI 경계. FastAPI는 선택적으로 설치해도 계약/Mock 테스트는 독립 실행된다."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from secrets import compare_digest
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from typing import Literal
from app.database.store import SQLiteStore
from app.orchestration.mock_workflow import MockWorkflow
from app.shared.schemas import ReviewRequest


class CreateJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1)
    source_url: HttpUrl
    mode: Literal["mock", "manual"] = "mock"


def create_app(workflow: MockWorkflow | None = None):
    try:
        from fastapi import FastAPI, HTTPException
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("FastAPI 실행에는 'fastapi' 의존성이 필요합니다") from exc
    token = os.environ.get("LOCAL_API_TOKEN", "")
    actor_id = os.environ.get("LOCAL_APPROVER_ID", "local-reviewer").strip()
    if not token or token.startswith("replace-with-") or not actor_id:
        raise RuntimeError("LOCAL_API_TOKEN과 비어 있지 않은 LOCAL_APPROVER_ID가 필요합니다")
    flow = workflow or MockWorkflow(SQLiteStore(os.environ.get("WORKFLOW_DB_PATH", "commerce-mock.db")))

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if workflow is None:
                flow.store.connection.close()

    app = FastAPI(title="Commerce AI local mock", version="0.2.0", lifespan=lifespan)

    @app.middleware("http")
    async def authenticate(request, call_next):
        from starlette.responses import JSONResponse
        provided = request.headers.get("Authorization", "")
        if not compare_digest(provided.encode(), f"Bearer {token}".encode()):
            return JSONResponse(status_code=401, content={"detail": "인증 필요"})
        return await call_next(request)

    @app.post("/jobs", status_code=202)
    def create_job(body: CreateJobRequest):
        try:
            return flow.start(request_id=body.request_id, source_url=str(body.source_url), mode=body.mode)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        try:
            return flow.snapshot(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="job not found") from exc

    @app.get("/jobs/{job_id}/review")
    def get_review(job_id: str):
        try:
            review = flow.snapshot(job_id)["review"]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="job not found") from exc
        if not review:
            raise HTTPException(status_code=404, detail="review not found")
        return review

    @app.post("/jobs/{job_id}/review", status_code=202)
    def submit_review(job_id: str, body: ReviewRequest):
        try:
            return flow.review(job_id, body, actor_id=actor_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="job not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/jobs/{job_id}/result")
    def get_result(job_id: str):
        try:
            snapshot = flow.snapshot(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="job not found") from exc
        if "final_result" not in snapshot["payload"]:
            raise HTTPException(status_code=404, detail="result not ready")
        return snapshot["payload"]["final_result"]

    return app
