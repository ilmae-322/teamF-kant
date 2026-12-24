"""A-side adapter for a reviewed implementation of CreativeService."""

import contextlib
import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from app.collection.handoff import convert
from app.shared.contracts import content_hash
from app.shared.interfaces import CreativeService
from app.shared.schemas import Candidate, ExtractedFeature, ProductDetail


def configured():
    name = os.getenv("A_CREATIVE_FACTORY", "").strip()
    if name and not re.fullmatch(
        r"app\.creative(?:\.[a-zA-Z_]\w*)*:[a-zA-Z_]\w*", name
    ):
        raise ValueError("A_CREATIVE_FACTORY 형식 확인")
    return name


def load_service(name):
    if not name or name != configured():
        raise ValueError("B 설정 확인")
    module, factory = name.split(":")
    service = getattr(importlib.import_module(module), factory)()
    if not all(
        callable(getattr(service, m, None))
        for m in ("extract_features", "validate_evidence")
    ):
        raise TypeError("B interface")
    return service


def checked(detail, features, score):
    if not isinstance(features, list):
        raise TypeError("features")
    result = Candidate(
        detail=detail,
        features=[
            f.model_dump() if isinstance(f, ExtractedFeature) else f for f in features
        ],
        ad_fit_score=score,
        reason="A 추천 점수 유지 · B 근거 검증 통과",
    )
    for f in result.features:
        if (
            not f.claim.strip()
            or not f.feature_id.strip()
            or len(set(f.evidence_ids)) != len(f.evidence_ids)
        ):
            raise ValueError("invalid feature")
    return result


def analyze(service: CreativeService, detail: ProductDetail, score: float):
    raw = service.extract_features(detail.model_copy(deep=True))
    features = checked(detail, raw, score).features
    validated = service.validate_evidence(
        detail.model_copy(deep=True), [f.model_copy(deep=True) for f in features]
    )
    result = checked(detail, validated, score)
    if any(f not in features for f in result.features):
        raise ValueError("검증 단계에서 특징 변경")
    return result


def _invoke(name, detail, score):
    proc = subprocess.run(
        [sys.executable, "-m", "app.collection.creative_bridge"],
        input=json.dumps([name, detail.model_dump(mode="json"), score]),
        text=True,
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        timeout=75,
        check=True,
    )
    return Candidate.model_validate_json(proc.stdout)


def run_once(detail, score, folder, *, invoke=_invoke):
    name = configured()
    if not name:
        raise ValueError("B 미설정")
    detail = convert([detail.model_dump(mode="json")])
    for image in detail.images:
        if image.image_url != detail.product.image_url or not any(
            e.source_type == "image"
            and e.source_url == image.image_url
            and e.evidence_id in image.evidence_ids
            for e in detail.evidence
        ):
            raise ValueError("대표 이미지 근거 확인")
    key = content_hash(
        [
            name,
            os.getenv("A_CREATIVE_VERSION", "1"),
            detail.model_dump(mode="json"),
            score,
        ]
    )
    folder = Path(folder) / "team-b" / key
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    result = folder / "candidate.json"
    if result.exists():
        candidate = Candidate.model_validate_json(result.read_text())
    else:
        # Keep the marker on timeout or invalid response. Never silently rebill.
        marker = folder / "pending"
        marker.touch(exist_ok=False)
        candidate = invoke(name, detail, score)
        if candidate.detail != detail or candidate.ad_fit_score != score:
            raise ValueError("B result mismatch")
        tmp = folder / "candidate.tmp"
        tmp.write_text(candidate.model_dump_json(indent=2))
        tmp.replace(result)
        marker.unlink()
    if candidate.detail != detail or candidate.ad_fit_score != score:
        raise ValueError("cached B result mismatch")
    return candidate


def image_claims(candidate):
    ids = {eid for img in candidate.detail.images for eid in img.evidence_ids}
    image_ids = {
        e.evidence_id for e in candidate.detail.evidence if e.source_type == "image"
    }
    return [
        f.claim
        for f in candidate.features
        if ids.intersection(image_ids, f.evidence_ids)
    ]


if __name__ == "__main__":
    name, raw, score = json.load(sys.stdin)
    with contextlib.redirect_stdout(sys.stderr):
        result = analyze(load_service(name), convert([raw]), score)
    print(result.model_dump_json())
