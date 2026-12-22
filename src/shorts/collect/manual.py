"""API 승인 전, 사람이 화면에서 보고 적은 순위 CSV를 하루치 기록으로 저장한다."""

import csv
import json
from datetime import date
from pathlib import Path


def record(source: Path, folder: Path, category: str, day: date) -> Path:
    with source.open(encoding="utf-8-sig", newline="") as file:
        try:
            products = [
                {
                    "rank": int(row["rank"]),
                    "product_id": row["product_id"].strip(),
                    "name": row["name"].strip(),
                }
                for row in csv.DictReader(file)
            ]
        except (KeyError, AttributeError) as exc:
            raise ValueError("CSV 첫 줄은 rank,product_id,name이어야 하고 빈칸이 없어야 합니다.") from exc
    if not products or [p["rank"] for p in products] != list(range(1, len(products) + 1)):
        raise ValueError("순위는 1부터 빠짐없이 차례대로 적어야 합니다.")
    if not all(p["product_id"] and p["name"] for p in products):
        raise ValueError("상품 ID와 이름을 모두 적어야 합니다.")
    if len({p["product_id"] for p in products}) != len(products):
        raise ValueError("같은 상품 ID가 두 번 있습니다.")
    snapshot = {
        "collected_on": day.isoformat(),
        "category": category,
        "source": "manual",
        "products": products,
    }
    path = folder / f"{day.isoformat()}_{category}.json"
    with path.open("x", encoding="utf-8") as file:  # 이미 저장한 날짜는 덮어쓰지 않는다.
        json.dump(snapshot, file, ensure_ascii=False, indent=2)
    return path
