import json
from datetime import timedelta
from pathlib import Path

from app.shared.schemas import Candidate

from .history import Observation
from .service import Collection


def demo():
    candidates = [
        Candidate.model_validate(x)
        for x in json.loads(
            (Path(__file__).resolve().parents[2] / "mocks/candidates.json").read_text()
        )
    ]
    service = Collection(
        ":memory:", details={c.detail.product.product_id: c.detail for c in candidates}
    )
    rows = [
        Observation(product=c.detail.product, stars=4.5, reviews=300 + i * 400)
        for i, c in enumerate(candidates)
    ]
    for days, ranks in [(2, [15, 6]), (1, [10, 4])]:
        service.ingest(
            [
                Observation(
                    product=r.product.model_copy(
                        update={
                            "rank": rank,
                            "collected_at": r.product.collected_at
                            - timedelta(days=days),
                        }
                    )
                )
                for r, rank in zip(rows, ranks)
            ]
        )
    products = service.ingest(rows)
    choices = service.filter_products(products, set())
    return service, products, service.shortlist(choices, candidates)


if __name__ == "__main__":
    service, products, choices = demo()
    print(json.dumps(service.report(products), ensure_ascii=False, indent=2))
    print("1차 검토", [c.detail.product.product_id for c in choices])
