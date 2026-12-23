"""Bind the selected listing thumbnail to its observation, never to an approval."""

from hashlib import sha256
from urllib.parse import urlsplit

from app.shared.schemas import Evidence, ProductDetail, ProductImage


def with_images(detail: ProductDetail) -> ProductDetail:
    p = detail.product
    if detail.images:
        if any(not img.evidence_ids for img in detail.images):
            raise ValueError("이미지 근거 ID 필요")
        return detail
    if not p.image_url:
        return detail
    url = urlsplit(str(p.image_url))
    if url.scheme != "https" or url.netloc != "thumbnail.coupangcdn.com":
        raise ValueError("허용되지 않은 대표 이미지 주소")
    digest = sha256(f"{p.product_url}|{p.image_url}".encode()).hexdigest()[:20]
    evidence = list(detail.evidence)
    source = next(
        (
            e
            for e in evidence
            if e.source_type == "image" and e.source_url == p.image_url
        ),
        None,
    )
    if source is None:
        source = Evidence(
            evidence_id=f"E-IMG-{digest}",
            source_type="image",
            source_url=p.image_url,
            locator="베스트 목록의 선택 상품 카드",
            excerpt="선택 상품의 대표 이미지 URL",
            captured_at=p.collected_at,
        )
        evidence.append(source)
    image = ProductImage(
        image_id=f"IMG-{p.product_id}-{digest}",
        product_id=p.product_id,
        image_url=p.image_url,
        evidence_ids=[source.evidence_id],
    )
    return ProductDetail(product=p, evidence=evidence, images=[image])
