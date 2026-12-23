"""외부 호출 없이 승인 흐름을 재현하는 C 담당 로컬 오케스트레이터."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.store import SQLiteStore
from app.shared.contracts import (candidate_hash, content_hash, validate_approved_script,
                                  validate_review, validate_script_features,
                                  verify_analysis_selection, validate_script_images,
                                  video_operation_id)
from app.shared.schemas import (AdScript, ApprovalRecord, ApprovedScript, Candidate,
                                FinalResult, Product, ReviewRequest, Scene,
                                VerifiedFeature, VerifiedImage, VideoRequest, VideoResult)

ROOT = Path(__file__).resolve().parents[2]


class MockWorkflow:
    def __init__(self, store: SQLiteStore | None = None) -> None:
        self.store = store or SQLiteStore()
        self.candidates = [Candidate.model_validate(item) for item in json.loads(
            (ROOT / "mocks" / "candidates.json").read_text(encoding="utf-8"))]

    def start(self, *, request_id: str, source_url: str, mode: str = "mock") -> dict[str, Any]:
        with self.store.transaction():
            return self._start(request_id=request_id, source_url=source_url, mode=mode)

    def _start(self, *, request_id: str, source_url: str, mode: str) -> dict[str, Any]:
        if mode not in {"mock", "manual", "live"}:
            raise ValueError("mode는 mock, manual, live 중 하나여야 합니다")
        if mode == "live":
            raise ValueError("live 연동은 아직 구현되지 않았습니다. mock 또는 manual만 사용하세요")
        job = self.store.create_job(job_id=f"job-{uuid.uuid4().hex[:12]}", request_id=request_id,
                                    mode=mode, payload={"source_url": source_url})
        if job["status"] != "COLLECTING":
            return self.snapshot(job["job_id"])
        job_id = job["job_id"]
        products = [c.detail.product.model_dump(mode="json") for c in self.candidates]
        payload = {"source_url": source_url, "products": products,
                   "rejected_product_ids": [], "attempted_product_ids": [p["product_id"] for p in products]}
        self.store.update_job(job_id, status="WAITING_SELECTION", payload=payload)
        self.store.record_operation(operation_id=f"{job_id}:products:v1", job_id=job_id,
                                    kind="save-products", status="MOCKED", result={"saved_count": len(products)})
        self.store.audit(job_id, "COLLECT_AND_SAVE", "MOCKED", {"saved_count": len(products)})
        self._prepare_review(job_id, "product", 1, candidate_hash(self.candidates))
        return self.snapshot(job_id)

    def snapshot(self, job_id: str) -> dict[str, Any]:
        with self.store.lock:
            return self._snapshot(job_id)

    def _snapshot(self, job_id: str) -> dict[str, Any]:
        job = self.store.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        return {"job_id": job_id, "status": job["status"], "mode": job["mode"],
                "payload": job["payload"], "review": self.store.get_review(job_id)}

    def _prepare_review(self, job_id: str, stage: str, version: int, target_hash: str) -> None:
        review_id = f"{job_id}:{stage}:{version}"
        self.store.save_review(job_id=job_id, review_id=review_id, stage=stage, target_hash=target_hash)
        self.store.audit(job_id, "REVIEW_PREPARED", "WAITING_" + stage.upper(), {"review_id": review_id})

    def review(self, job_id: str, request: ReviewRequest,
               actor_id: str = "local-authenticated-user") -> dict[str, Any]:
        # model_copy/model_construct로 생성된 입력도 경계에서 다시 검증한다.
        request = ReviewRequest.model_validate(request.model_dump())
        if not actor_id.strip():
            raise ValueError("승인자 ID 필요")
        with self.store.transaction():
            receipt = self.store.receipt(request.request_id)
            if receipt:
                if (receipt["job_id"], receipt["actor_id"], receipt["request"]) != (
                    job_id, actor_id, self.store._json(request.model_dump(mode="json"))
                ):
                    raise ValueError("이미 사용한 request_id의 내용 또는 승인자 불일치")
                return json.loads(receipt["response"])
            result = self._review(job_id, request, actor_id)
            self.store.save_receipt(request.request_id, job_id, actor_id,
                                    request.model_dump(mode="json"), result)
            return result

    def _review(self, job_id: str, request: ReviewRequest, actor_id: str) -> dict[str, Any]:
        job = self.store.get_job(job_id)
        review = self.store.get_review(job_id, request.review_id)
        if not job:
            raise KeyError(job_id)
        if not review or review["action"]:
            raise ValueError("유효한 미결 검토가 없습니다")
        current = self.store.get_review(job_id)
        expected = {"product": "WAITING_SELECTION", "analysis": "WAITING_ANALYSIS",
                    "script": "WAITING_SCRIPT_APPROVAL", "video": "WAITING_VIDEO_APPROVAL"}
        if current["review_id"] != request.review_id or job["status"] != expected[request.stage]:
            raise ValueError("현재 대기 중인 검토가 아님")
        validate_review(request, review_id=review["review_id"], stage=review["stage"], target_hash=review["target_hash"])
        record = self._record_decision(job_id, request, actor_id)
        if request.stage == "product":
            return self._product(job_id, request, record)
        if request.stage == "analysis":
            return self._analysis(job_id, request, record)
        if request.stage == "script":
            return self._script(job_id, request, record)
        return self._video(job_id, request)

    def _record_decision(self, job_id: str, request: ReviewRequest, actor_id: str) -> ApprovalRecord:
        record = ApprovalRecord(approval_id=f"approval-{uuid.uuid4().hex[:12]}", job_id=job_id,
                                review_id=request.review_id, request_id=request.request_id,
                                stage=request.stage, action=request.action,
                                target_hash=request.target_hash, actor_id=actor_id,
                                created_at=datetime.now(timezone.utc))
        self.store.connection.execute("UPDATE reviews SET request_id=?, actor_id=?, action=?, payload=?, decided_at=? WHERE review_id=?",
                                      (request.request_id, actor_id, request.action,
                                       self.store._json(request.model_dump(mode="json")),
                                       record.created_at.isoformat(), request.review_id))
        self.store._commit()
        self.store.audit(job_id, "REVIEW_DECIDED", request.action, {"stage": request.stage, "actor_id": actor_id})
        return record

    def _product(self, job_id: str, request: ReviewRequest, record: ApprovalRecord) -> dict[str, Any]:
        if request.action == "cancel":
            self.store.update_job(job_id, status="CANCELLED")
            return self.snapshot(job_id)
        if request.action == "reselect":
            payload = self.store.get_job(job_id)["payload"]
            excluded = {request.product_id} if request.product_id else set()
            if not excluded <= {p["product_id"] for p in payload["products"]}:
                raise ValueError("후보 상품에 포함되지 않은 제외 ID")
            payload["rejected_product_ids"] = sorted(set(payload.get("rejected_product_ids", [])) | excluded)
            payload["reselection_count"] = payload.get("reselection_count", 0) + 1
            remaining = [c for c in self.candidates if c.detail.product.product_id not in payload["rejected_product_ids"]]
            payload["candidate_ids"] = [c.detail.product.product_id for c in remaining]
            if not remaining or payload["reselection_count"] >= 3:
                self.store.update_job(job_id, status="MANUAL_REQUIRED", payload=payload)
                return self.snapshot(job_id)
            self.store.update_job(job_id, status="WAITING_SELECTION", payload=payload)
            self._prepare_review(job_id, "product", payload["reselection_count"] + 1, candidate_hash(remaining))
            return self.snapshot(job_id)
        if request.feature_ids:
            raise ValueError("특징은 HITL2 analysis에서 승인해야 합니다")
        if request.action == "approve":
            selected = next((c for c in self.candidates if c.detail.product.product_id == request.product_id), None)
            if selected is None or request.product_id in self.store.get_job(job_id)["payload"]["rejected_product_ids"]:
                raise ValueError("후보 상품에 포함되지 않은 ID")
            payload = self.store.get_job(job_id)["payload"]
            payload.update({"selected_product": selected.detail.product.model_dump(mode="json"),
                            "selected_candidate": selected.model_dump(mode="json"),
                            "analysis_attempt_count": 1})
            self.store.update_job(job_id, status="WAITING_ANALYSIS", payload=payload)
            self._prepare_review(job_id, "analysis", 1, candidate_hash([selected]))
            return self.snapshot(job_id)

    def _analysis(self, job_id: str, request: ReviewRequest, record: ApprovalRecord) -> dict[str, Any]:
        if request.action == "cancel":
            self.store.update_job(job_id, status="CANCELLED")
        elif request.action == "reanalyze":
            job = self.store.get_job(job_id)
            attempt = job["payload"].get("analysis_attempt_count", 1) + 1
            job["payload"]["analysis_attempt_count"] = attempt
            job["payload"]["analysis_feedback"] = request.feedback
            if attempt > 3:
                self.store.update_job(job_id, status="MANUAL_REQUIRED", payload=job["payload"])
                return self.snapshot(job_id)
            self.store.update_job(job_id, status="WAITING_ANALYSIS", payload=job["payload"])
            selected = Candidate.model_validate(job["payload"]["selected_candidate"])
            self._prepare_review(job_id, "analysis", attempt, candidate_hash([selected]))
        else:
            job = self.store.get_job(job_id)
            selected = Candidate.model_validate(job["payload"]["selected_candidate"])
            verified, images = verify_analysis_selection([selected], request, record)
            payload = job["payload"]
            payload["verified_features"] = [f.model_dump(mode="json") for f in verified]
            payload["verified_images"] = [i.model_dump(mode="json") for i in images]
            self.store.update_job(job_id, status="WAITING_SCRIPT_APPROVAL", payload=payload)
            self._prepare_script(job_id, selected.detail.product, verified, 1)
        return self.snapshot(job_id)

    def _prepare_script(self, job_id: str, product: Product, verified: list[VerifiedFeature], version: int) -> None:
        payload = self.store.get_job(job_id)["payload"]
        images = [VerifiedImage.model_validate(i) for i in payload.get("verified_images", [])]
        script = AdScript(product_id=product.product_id, version=version, target="일상 사용자",
                          hook=f"{product.name}, 매일 쓰는 이유", script="근거가 확인된 특징으로 소개하는 Mock 대본입니다.",
                          used_feature_ids=[f.feature_id for f in verified],
                          scenes=[Scene(seconds=8, description="제품과 특징을 보여준다", video_prompt="clean product shot")],
                          video_prompt="clean product shot, no unverified claims", duration_seconds=8, aspect_ratio="9:16",
                          reference_image_url=images[0].image_url if images else None)
        validate_script_images(script, images)
        payload.pop("approved_script", None)
        payload.update({"script": script.model_dump(mode="json"), "script_version": version})
        self.store.update_job(job_id, status="WAITING_SCRIPT_APPROVAL", payload=payload)
        self._prepare_review(job_id, "script", version, content_hash(script))

    def _script(self, job_id: str, request: ReviewRequest, record: ApprovalRecord) -> dict[str, Any]:
        if request.action == "cancel":
            self.store.update_job(job_id, status="CANCELLED")
        elif request.action == "revise":
            job = self.store.get_job(job_id)
            job["payload"]["feedback"] = request.feedback
            self.store.update_job(job_id, status=job["status"], payload=job["payload"])
            self._prepare_script(job_id, Product.model_validate(job["payload"]["selected_product"]),
                                 [VerifiedFeature.model_validate(x) for x in job["payload"]["verified_features"]],
                                 job["payload"]["script_version"] + 1)
        else:
            job = self.store.get_job(job_id)
            script = AdScript.model_validate(job["payload"]["script"])
            verified = [VerifiedFeature.model_validate(x) for x in job["payload"]["verified_features"]]
            validate_script_features(script, verified)
            validate_script_images(script, [VerifiedImage.model_validate(i) for i in job["payload"].get("verified_images", [])])
            approved = ApprovedScript(script=script, approval=record)
            validate_approved_script(approved, job_id)
            payload = job["payload"]
            payload["approved_script"] = approved.model_dump(mode="json")
            self.store.update_job(job_id, status="VIDEO_PROCESSING", payload=payload)
            self._make_video(job_id)
        return self.snapshot(job_id)

    def _make_video(self, job_id: str) -> None:
        job = self.store.get_job(job_id)
        version = job["payload"].get("video_version", 0) + 1
        operation_id = video_operation_id(job_id, version)
        approved = ApprovedScript.model_validate(job["payload"]["approved_script"])
        validate_approved_script(approved, job_id)
        video_request = VideoRequest(job_id=job_id, operation_id=operation_id, video_version=version,
                                     approved_script=approved, reference_image_url=approved.script.reference_image_url)
        digest = hashlib.sha256(f"mock-video:{operation_id}".encode()).hexdigest()
        video = VideoResult(operation_id=operation_id, video_version=version,
                            provider_task_id=f"mock-task-{version}", status="COMPLETED",
                            artifact_ref=f"internal://mock/{operation_id}.mp4", video_sha256=digest)
        self.store.record_operation(operation_id=operation_id, job_id=job_id, kind="generate-video", status="MOCKED",
                                    provider_task_id=video.provider_task_id, result=video.model_dump(mode="json"))
        payload = job["payload"]
        payload["video_version"] = version
        payload["video_request"] = video_request.model_dump(mode="json")
        payload["video_result"] = video.model_dump(mode="json")
        self.store.update_job(job_id, status="WAITING_VIDEO_APPROVAL", payload=payload)
        self._prepare_review(job_id, "video", version, digest)

    def _video(self, job_id: str, request: ReviewRequest) -> dict[str, Any]:
        if request.action == "cancel":
            self.store.update_job(job_id, status="CANCELLED")
        elif request.action == "revise":
            job = self.store.get_job(job_id)
            job["payload"]["feedback"] = request.feedback
            self.store.update_job(job_id, status=job["status"], payload=job["payload"])
            self._prepare_script(job_id, Product.model_validate(job["payload"]["selected_product"]),
                                 [VerifiedFeature.model_validate(x) for x in job["payload"]["verified_features"]],
                                 job["payload"]["script_version"] + 1)
        else:
            job = self.store.get_job(job_id)
            video = VideoResult.model_validate(job["payload"]["video_result"])
            approved = ApprovedScript.model_validate(job["payload"]["approved_script"])
            result = FinalResult(job_id=job_id, product_id=approved.script.product_id,
                                 script_version=approved.script.version, video_version=video.video_version,
                                 drive_file_id=f"mock-drive-{video.video_version}",
                                 drive_url=f"https://example.com/mock-drive/{job_id}/{video.video_version}")
            payload = job["payload"]
            payload["final_result"] = result.model_dump(mode="json")
            self.store.record_operation(operation_id=f"{job_id}:save:{video.video_version}", job_id=job_id,
                                        kind="save-video", status="MOCKED", result=result.model_dump(mode="json"))
            self.store.update_job(job_id, status="COMPLETED", payload=payload)
            self.store.audit(job_id, "EXTERNAL_WRITES", "NOT_EXECUTED",
                             {"drive": "mock", "sheets": "mock", "slack": "mock"})
        return self.snapshot(job_id)
