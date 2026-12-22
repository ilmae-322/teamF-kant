"""네 파트가 함께 쓰는 약속. 시트 한 줄의 모양과 각 에이전트의 결과 형식을 정한다.

이 파일을 바꾸면 모든 파트에 영향이 있으므로 팀에 먼저 알린다.
"""

import re
from typing import Any, TypedDict
from urllib.parse import urlparse

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
SCREEN_DISCLOSURE = "광고 · 쿠팡 파트너스 활동으로 수수료를 받습니다"

# 시트의 '상태' 칸에 들어가는 값
PRODUCT_READY = "상품 분석 대기"
PRODUCT_RUNNING = "상품 분석 중"
SCRIPT_READY = "대본 작성 대기"
SCRIPT_RUNNING = "대본 작성 중"
SCRIPT_REVIEW = "1차 승인 대기"
VIDEO_READY = "영상 제작 대기"
VIDEO_RUNNING = "영상 제작 중"
VIDEO_REVIEW = "2차 승인 대기"
UPLOAD_READY = "업로드 대기"
NEEDS_CHECK = "확인 필요"
REJECTED = "거절"

Row = dict[str, Any]


class ProductLink(TypedDict):  # 베스트 목록에서 정리한 상품 하나
    name: str
    url: str


class Fact(TypedDict):
    id: str  # F1, F2 ...
    item: str  # 재질, 크기 ...
    value: str  # 실리콘, 30×40cm ...
    source: str  # 확인한 캡처나 페이지 주소


class Feature(TypedDict):
    text: str
    fact_ids: list[str]


class Product(TypedDict):  # 1번 에이전트의 결과
    name: str
    facts: list[Fact]
    features: list[Feature]


class Scene(TypedDict):
    time: str
    caption: str
    narration: str
    fact_ids: list[str]  # 상품 설명이 아닌 도입 문구는 빈 목록


class Script(TypedDict):  # 2번 에이전트의 결과
    title: str
    scenes: list[Scene]
    description: str


class Video(TypedDict):  # 3번 에이전트의 결과
    url: str  # 파일 경로 또는 Drive 주소
    seconds: float
    disclosure_start: bool
    disclosure_end: bool


def new_row(row_id: str, url: str, captures: list[str], registered_by: str) -> Row:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not (host == "coupang.com" or host.endswith(".coupang.com")):
        raise ValueError("https로 시작하는 쿠팡 링크를 넣어야 합니다.")
    if not registered_by.strip():
        raise ValueError("등록한 사람을 적어야 합니다.")
    return {
        "id": row_id,
        "url": url,
        "captures": captures,
        "registered_by": registered_by.strip(),
        "status": PRODUCT_READY,
        "product": None,
        "script": None,
        "script_version": 0,
        "video": None,
        "video_version": 0,
        "feedback": "",  # 승인자가 남긴 수정 요청
        "request": None,  # 지금 기다리는 승인 요청
        "approvals": [],  # 승인·수정·거절 기록
        "resume_from": "",
        "error": "",
    }


def check_product(product: Product) -> list[str]:
    problems = []
    facts = product["facts"]
    ids = [f["id"] for f in facts]
    if not product["name"].strip():
        problems.append("상품명이 없습니다.")
    if len(facts) < 3:
        problems.append("확인한 상품 정보가 3개보다 적습니다.")
    if len(set(ids)) != len(ids):
        problems.append("정보 번호가 겹칩니다.")
    if not all(f["value"].strip() and f["source"].strip() for f in facts):
        problems.append("내용이나 출처가 빈 정보가 있습니다.")
    if not product["features"]:
        problems.append("정리한 특징이 없습니다.")
    for feature in product["features"]:
        if not feature["fact_ids"] or not set(feature["fact_ids"]) <= set(ids):
            problems.append(f"근거가 없는 특징입니다: {feature['text']}")
    return problems


def check_script(script: Script, product: Product) -> list[str]:
    """근거 번호와 숫자만 검사한다. 과장이나 뜻이 바뀐 문장은 1차 승인에서 사람이 본다."""
    problems = []
    facts = {f["id"]: f["value"] for f in product["facts"]}
    if not script["title"].strip() or not script["scenes"]:
        problems.append("제목이나 장면이 없습니다.")
    if DISCLOSURE not in script["description"]:
        problems.append("설명란에 쿠팡 파트너스 고지 문구가 없습니다.")
    for number, scene in enumerate(script["scenes"], 1):
        unknown = [i for i in scene["fact_ids"] if i not in facts]
        if unknown:
            problems.append(f"{number}번 장면: 없는 근거 번호 {', '.join(unknown)}")
        evidence = _numbers(" ".join(facts.get(i, "") for i in scene["fact_ids"]))
        extra = _numbers(f"{scene['caption']} {scene['narration']}") - evidence
        if extra:
            problems.append(f"{number}번 장면: 근거에 없는 숫자 {', '.join(sorted(extra))}")
    return problems


def check_video(video: Video) -> list[str]:
    problems = []
    if not video["url"].strip():
        problems.append("영상 주소가 없습니다.")
    if not 0 < video["seconds"] <= 60:
        problems.append("영상 길이는 60초 이하여야 합니다.")
    if not (video["disclosure_start"] and video["disclosure_end"]):
        problems.append("영상 시작과 끝에 광고 표시가 필요합니다.")
    return problems


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))
