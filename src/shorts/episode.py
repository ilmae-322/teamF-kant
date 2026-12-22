"""상품별 영상 폴더 생성과 게시 전 점검."""

import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
RANKING_BASIS = "쿠팡 카테고리 베스트 일별 순위를 7일간 자체 집계"


def create(
    root: Path, category: str, end: date, ranking: list[dict], source: str
) -> list[Path]:
    """순위에 오른 상품마다 영상 폴더를 하나씩 만든다."""
    week = root / f"{end.isoformat()}_{category}"
    week.mkdir(parents=True)  # 이미 있으면 실패시켜 작업물을 덮어쓰지 않는다.
    return [_create_one(week, category, end, item, source) for item in ranking]


def _create_one(week: Path, category: str, end: date, item: dict, source: str) -> Path:
    folder = week / f"rank-{item['rank']}"
    (folder / "assets").mkdir(parents=True)
    (folder / "output").mkdir()
    info = {
        "category": category,
        "period": [(end - timedelta(days=6)).isoformat(), end.isoformat()],
        "source": source,
        "ranking_basis": RANKING_BASIS,
        "title": "",
        "screen_disclosure": "광고 · 쿠팡 파트너스 활동으로 수수료를 받습니다",
        "description": DISCLOSURE,
        "link_page": "",
        "product": {**item, "partner_url": "", "image_source": ""},
    }
    (folder / "episode.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [f"# {item['rank']}위 {item['name']}", ""]
    for part in ("0~3초 시선 끌기", "3~8초 상품과 순위", "8~17초 특징", "17~20초 링크 안내"):
        lines += [f"## {part}", "", "- 화면: ", "- 자막: ", "- 내레이션: ", ""]
    (folder / "script.md").write_text("\n".join(lines), encoding="utf-8")
    return folder


def check(folder: Path) -> list[str]:
    """게시를 막아야 하는 문제를 돌려준다. 빈 목록이면 통과다."""
    info = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    problems = []
    if info["source"] == "sample":
        problems.append("예시 데이터로 만든 영상는 게시할 수 없습니다.")
    if not info["title"].strip():
        problems.append("제목이 비어 있습니다.")
    if "광고" not in info["screen_disclosure"] or "수수료" not in info["screen_disclosure"]:
        problems.append("화면에 넣을 광고·수수료 표시가 없습니다.")
    if DISCLOSURE not in info["description"]:
        problems.append("설명란에 쿠팡 파트너스 고지 문구가 없습니다.")
    if urlparse(info["link_page"]).scheme != "https":
        problems.append("시청자가 누를 링크 모음 페이지 주소가 없습니다.")
    item = info["product"]
    url = urlparse(item["partner_url"])
    if url.scheme != "https" or url.hostname != "link.coupang.com":
        problems.append("상품의 파트너스 링크를 확인하세요.")
    if not item["image_source"].strip():
        problems.append("상품 이미지의 출처가 없습니다.")
    if not (folder / "output" / "final.mp4").exists():
        problems.append("output/final.mp4가 없습니다.")
    return problems
