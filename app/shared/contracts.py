"""검증 함수. 의미/진실 여부는 사람의 별도 검토가 필요하다."""
import hashlib
import json
from pydantic import BaseModel
from .schemas import (
    AdScript, ApprovedScript, ApprovalRecord, Candidate, ReviewRequest,
    VerifiedFeature,
)

def content_hash(value: BaseModel | dict | list) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def validate_review(request: ReviewRequest, *, review_id: str, stage: str, target_hash: str) -> None:
    if (request.review_id, request.stage, request.target_hash) != (review_id, stage, target_hash):
        raise ValueError("검토 단계 또는 대상 변경: 재조회 및 재승인 필요")

def candidate_hash(candidates: list[Candidate]) -> str:
    return content_hash([c.model_dump(mode="json") for c in candidates])

def verify_selected_features(candidates: list[Candidate], request: ReviewRequest,
                             record: ApprovalRecord) -> list[VerifiedFeature]:
    if request.action != "approve" or request.stage != "product":
        raise ValueError("상품 승인 필요")
    if (request.review_id, request.request_id, request.stage, request.action, request.target_hash) != (
        record.review_id, record.request_id, record.stage, record.action, record.target_hash
    ) or request.target_hash != candidate_hash(candidates):
        raise ValueError("상품 승인 기록 또는 검토 대상 불일치")
    matching = [c for c in candidates if c.detail.product.product_id == request.product_id]
    if len(matching) != 1:
        raise ValueError("후보 상품에 포함되지 않은 ID")
    lookup = {f.feature_id: f for f in matching[0].features}
    if len(set(request.feature_ids)) != len(request.feature_ids) or not set(request.feature_ids) <= lookup.keys():
        raise ValueError("다른 상품 또는 존재하지 않는 특징 ID")
    return [
        VerifiedFeature(**lookup[fid].model_dump(), approval_id=record.approval_id,
                        approved_by=record.actor_id, approved_at=record.created_at)
        for fid in request.feature_ids
    ]

def validate_script_features(script: AdScript, verified: list[VerifiedFeature]) -> None:
    available = {f.feature_id for f in verified if f.product_id == script.product_id}
    if not set(script.used_feature_ids) <= available:
        raise ValueError("미승인 특징 사용")
    # 이 검사는 ID 연결만 확인한다. 대본/콘티/영상의 문장 자체는 HITL에서 별도 확인해야 한다.

def validate_approved_script(approved: ApprovedScript, job_id: str) -> None:
    record = approved.approval
    if (record.stage, record.action, record.job_id) != ("script", "approve", job_id):
        raise ValueError("해당 작업의 대본 승인 필요")
    if record.target_hash != content_hash(approved.script):
        raise ValueError("대본/콘티/프롬프트/규격 변경: 재승인 필요")

def row_key(job_id: str, product_id: str) -> str:
    return f"{job_id}:{product_id}"

def video_operation_id(job_id: str, video_version: int) -> str:
    # 매번 새 UUID를 만들지 않고 동일 제작 시도에서는 동일한 ID를 재사용.
    return f"{job_id}:video:{video_version}"
