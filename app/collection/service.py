import json
from datetime import datetime
from pathlib import Path

from app.integrations.n8n_client import call_n8n
from app.shared.contracts import row_key
from app.shared.schemas import Candidate, FinalResult, ProductDetail

from .history import KST, History, Observation
from .images import with_images
from .source import BEST, fetch, parse_listing, product_id
from .storage import category_key


class Collection:
    def __init__(
        self,
        db,
        *,
        mode="mock",
        category_id="ALL",
        snapshot=None,
        details=None,
        allow_live=False,
        send=call_n8n,
    ):
        if mode not in ("mock", "manual", "live"):
            raise ValueError("mode 오류")
        if mode == "live" and not allow_live:
            raise ValueError("실시간 수집 허용 범위를 확인하세요")
        self.mode = mode
        self.scope = category_key(mode, category_id)
        self.history = History(db)
        self.snapshot = snapshot
        self.details = details or {}
        self.send = send
        self.stats = {}

    def collect_products(self, source_url, limit=100):
        if self.mode == "live" and self.scope != "ALL":
            raise ValueError("실시간 수집은 전체 카테고리만 지원합니다")
        if source_url != BEST or not 1 <= limit <= 100:
            raise ValueError("전체 베스트 URL과 1~100만 허용")
        if self.mode == "mock" and not self.snapshot:
            path = Path(__file__).resolve().parents[2] / "mocks/candidates.json"
            candidates = [
                Candidate.model_validate(x) for x in json.loads(path.read_text())
            ][:limit]
            self.details = {c.detail.product.product_id: c.detail for c in candidates}
            return self.ingest(
                [Observation(product=c.detail.product) for c in candidates]
            )
        if self.mode == "live":
            rows, self.stats = parse_listing(
                fetch(source_url), datetime.now(KST), limit
            )
            return self.ingest(rows)
        if not self.snapshot:
            raise ValueError("입력 파일 필요")
        payload = json.loads(Path(self.snapshot).read_text())
        rows = [Observation.model_validate(x) for x in payload["rows"]]
        return self.ingest(
            rows[:limit],
            complete=payload.get("complete") is True and len(rows) <= limit,
        )

    def ingest(self, rows, *, complete=False):
        for r in rows:
            p = r.product
            if self.mode != "mock" and (
                str(p.source_url) != BEST or product_id(p.product_url) != p.product_id
            ):
                raise ValueError("출처/ID 불일치")
        self.history.record(self.scope, rows, mode=self.mode, complete=complete)
        return [r.product for r in sorted(rows, key=lambda x: x.product.rank)]

    def report(self, products):
        if not products:
            return []
        day = Observation(product=products[0]).day
        known = {
            r.product.product_id: r.product for r in self.history.rows(self.scope, day)
        }
        if any(known.get(p.product_id) != p for p in products):
            raise ValueError("수집본이 변경됨. 재조회 필요")
        return self.history.report(self.scope, day)

    def filter_products(self, products, excluded_ids, limit=10):
        allowed = {
            p.product_id: p for p in products if p.product_id not in excluded_ids
        }
        eligible = [
            r
            for r in self.report(products)
            if r["rank"] and not r["video_status"] and r["product_id"] in allowed
        ]
        eligible.sort(key=lambda r: (-r["score"], r["rank"]))
        return [allowed[r["product_id"]] for r in eligible[: max(0, min(limit, 10))]]

    def collect_detail(self, product):
        if product.product_id in self.details:
            detail = ProductDetail.model_validate(self.details[product.product_id])
            if detail.product != product or not detail.evidence:
                raise ValueError("현재 상품 근거 필요")
            return with_images(detail)
        if self.mode != "live":
            raise ValueError("수동 상세 근거 필요")
        if product_id(product.product_url) != product.product_id:
            raise ValueError("상품 ID 불일치")
        from time import monotonic

        from .search import Missing, run_browser

        results = []
        run_browser(
            [product],
            lambda _, d, status: results.append((d, status)),
            monotonic() + 75,
        )
        if not results or results[0][0] is None:
            raise Missing(results[0][1] if results else "TIMEOUT")
        return results[0][0]

    def shortlist(self, products, candidates):
        selected = {p.product_id: p for p in products}
        if len(selected) > 10:
            raise ValueError("후보 최대 10개")
        scores = {
            r["product_id"]: r["base_score"]
            for r in self.report(products)
            if r["rank"] and not r["video_status"]
        }
        result = []
        for item in candidates:
            c = Candidate.model_validate(item)
            p = c.detail.product
            if selected.pop(p.product_id, None) != p or p.product_id not in scores:
                raise ValueError("후보 불일치")
            result.append((scores[p.product_id] + 0.15 * c.ad_fit_score, p.rank, c))
        return [t[2] for t in sorted(result, key=lambda t: (-t[0], t[1]))[:5]]

    def request(self, path, job, operation, **body):
        return self.send(
            path,
            dict(job_id=job, operation_id=f"{job}:{operation}", mode=self.mode, **body),
        )

    def get_products(self, job_id):
        from app.shared.schemas import Product

        return [
            Product.model_validate(p)
            for p in self.request("get-products", job_id, "read")["products"]
        ]

    def save_products(self, job_id, products):
        # Called only by C after authorization. Refuse stale or mixed batches.
        if not products or len({p.product_id for p in products}) != len(products):
            raise ValueError("상품 목록 오류")
        report = {r["product_id"]: r for r in self.report(products)}
        items = [p.model_dump(mode="json") for p in products]
        data = self.request(
            "save-products",
            job_id,
            "products:v1",
            products=items,
            ranking=[report[p.product_id] for p in products],
        )
        if type(data.get("saved_count")) is not int or data["saved_count"] != len(
            items
        ):
            raise RuntimeError("저장 수 대조 필요")
        return len(items)

    def set_video_status(self, product_id, job_id, status):
        self.history.set_video_status(self.mode, product_id, job_id, status)

    def update_results(self, result):
        r = FinalResult.model_validate(result)
        data = self.request(
            "update-results",
            r.job_id,
            f"result:{r.product_id}:{r.video_version}",
            result=r.model_dump(mode="json"),
        )
        if (
            data.get("row_key") != row_key(r.job_id, r.product_id)
            or data.get("updated") is not True
        ):
            raise RuntimeError("결과 갱신 대조 필요")
        self.history.finish(self.mode, r.product_id, r.job_id)
