"""매일 저장한 베스트 순위를 모아 최근 7일 집계 순위를 만든다.

판매량이 아니라 순위를 점수로 바꾼 값이다. 하루 1위는 depth점, 2위는 depth-1점이다.
"""

import json
from datetime import date, timedelta
from pathlib import Path


def load_week(folder: Path, category: str, end: date, days: int = 7) -> list[dict]:
    wanted = [end - timedelta(days=i) for i in reversed(range(days))]
    paths = [folder / f"{day.isoformat()}_{category}.json" for day in wanted]
    missing = [path.name for path in paths if not path.exists()]
    if missing:
        raise ValueError(f"수집 기록이 빠진 날짜가 있습니다: {', '.join(missing)}")
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def aggregate(snapshots: list[dict], top: int = 5, depth: int = 20) -> list[dict]:
    totals: dict[str, dict] = {}
    for snapshot in snapshots:
        seen = set()
        for product in snapshot["products"]:
            key = str(product["product_id"])
            rank = product["rank"]
            if key in seen or not 1 <= rank <= depth:
                continue
            seen.add(key)
            item = totals.setdefault(key, {"score": 0, "days": 0, "best_rank": rank})
            item["score"] += depth + 1 - rank
            item["days"] += 1
            item["best_rank"] = min(item["best_rank"], rank)
            item.update(product_id=key, name=product["name"])
    ordered = sorted(
        totals.values(), key=lambda x: (-x["score"], -x["days"], x["best_rank"], x["product_id"])
    )
    if len(ordered) < top:
        raise ValueError(f"상품이 {len(ordered)}개뿐이라 TOP {top}을 만들 수 없습니다.")
    return [{"rank": i, **item} for i, item in enumerate(ordered[:top], 1)]
