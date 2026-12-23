import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from app.collection.history import KST
from app.collection.search import Missing, find_link, parse_detail, query
from app.collection.source import BEST
from app.shared.schemas import Product
from daily.details import collect

URL = "https://www.coupang.com/vp/products/123?itemId=456&vendorItemId=789"
TEXT = "총 수량: 6개\n종류: 분말\n쿠팡상품번호: 123 - 456\n필수 표기 정보\n제품명\t분말\n더보기\n상품 리뷰\n비공개"
P = Product(
    product_id="123",
    name="분말, 6개",
    rank=1,
    source_url=BEST,
    product_url=URL,
    collected_at=datetime.now(KST),
)


class SearchTests(unittest.TestCase):
    def test_search(self):
        self.assertEqual(query(P), "분말 6개")
        hit = URL + "&sourceType=search"
        self.assertEqual(
            find_link(
                P, [(URL.replace("789", "780"), P.name), (hit, "혜택\n분말, 6개\n99원")]
            ),
            hit,
        )

    def test_wrong_options(self):
        for url, name in [
            (URL, "분말, 1개"),
            (URL + "&itemId=456", P.name),
            (URL.replace("456", "457"), P.name),
            (URL.replace("www.coupang.com", "example.org"), P.name),
        ]:
            with self.assertRaises(Missing):
                find_link(P, [(url, name)])

    def test_parse(self):
        d = parse_detail(P, URL, TEXT)
        self.assertEqual(
            [e.excerpt for e in d.evidence],
            ["총 수량: 6개", "종류: 분말", "제품명\t분말"],
        )

    def test_reject(self):
        for url, text in [
            (URL, TEXT.replace("456", "457")),
            (URL.replace("789", "788"), TEXT),
            (URL, "사용권한이 없습니다"),
            (URL, "쿠팡상품번호: 123 - 456"),
        ]:
            with self.assertRaises(Missing):
                parse_detail(P, url, text)

    def test_partial(self):
        other = P.model_copy(update={"product_id": "111"})

        def run(ps, save, deadline):
            save(other, None, "NO_EXACT_MATCH")
            save(P, parse_detail(P, URL, TEXT), "OK")

        with TemporaryDirectory() as tmp:
            first = collect([other, P], Path(tmp), monotonic() + 90, run)
            self.assertEqual(first["pending"], 1)
            called = []
            result = collect(
                [other, P],
                Path(tmp),
                monotonic() + 90,
                lambda ps, *args: called.extend(ps),
            )
            self.assertEqual(called, [other])
            self.assertEqual(result["cached"], 1)

    def test_manual_date_and_source(self):
        import json
        from datetime import timedelta

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "search").mkdir()
            dest = folder / "search/product-details.json"
            d = parse_detail(P, URL, TEXT)
            dest.write_text(json.dumps([d.model_dump(mode="json")]))
            result = collect([P], folder, 0)
            self.assertEqual((result["imported"], result["automatic"]), (1, 0))
            d.evidence[0].captured_at -= timedelta(days=1)
            dest.write_text(json.dumps([d.model_dump(mode="json")]))
            self.assertEqual(collect([P], folder, 0)["pending"], 1)
