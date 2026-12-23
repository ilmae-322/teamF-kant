"""Convert one selected ProductDetail to v0.2 without changing the input."""

import argparse
import json
from pathlib import Path

from app.shared.schemas import ProductDetail

from .images import with_images
from .source import product_id


def convert(rows):
    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError("HITL 1에서 선택한 상품 한 건만 전달하세요")
    detail = ProductDetail.model_validate(rows[0])
    p = detail.product
    if product_id(p.product_url) != p.product_id or not detail.evidence:
        raise ValueError("상품 번호와 상세 근거가 필요합니다")
    for e in detail.evidence:
        if e.source_url != p.product_url and not (
            e.source_type == "image" and e.source_url == p.image_url
        ):
            raise ValueError("선택한 상품의 근거가 아닙니다")
    return with_images(detail)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = convert(json.loads(args.input.read_text(encoding="utf-8")))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(
            [result.model_dump(mode="json")], stream, ensure_ascii=False, indent=2
        )
