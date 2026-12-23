"""LangGraph State 계약. Pydantic 객체는 model_dump(mode='json')으로 저장."""
from typing import Literal, TypedDict, Any

class WorkflowState(TypedDict, total=False):
    job_id: str                 # thread_id = job_id
    source_url: str
    status: str                 # JobStatus 값
    mode: Literal["mock", "live", "manual"]
    products: list[dict[str, Any]]
    rejected_product_ids: list[str]
    attempted_product_ids: list[str]
    candidate_ids: list[str]
    candidates: list[dict[str, Any]]
    selected_product: dict[str, Any]
    verified_features: list[dict[str, Any]]
    verified_images: list[dict[str, Any]]
    review_id: str
    review_stage: Literal["product", "analysis", "script", "video"]
    review_target_hash: str
    decision: dict[str, Any]
    feedback: str
    script: dict[str, Any]
    script_version: int
    approved_script: dict[str, Any]
    video_version: int
    video_operation_id: str
    provider_task_id: str
    video_result: dict[str, Any]
    final_result: dict[str, Any]
    poll_count: int
    poll_deadline_at: str
    revision_count: int
    reselection_count: int
    analysis_attempt_count: int
    video_attempt_count: int
    error_code: str
