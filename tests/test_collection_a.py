import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from streamlit.testing.v1 import AppTest

from app.collection.demo import demo
from app.collection.history import KST, Observation
from app.collection.service import Collection
from app.collection.source import BEST, detail_from_html, parse_listing
from app.shared.schemas import FinalResult, Product


def row(pid, rank, day, hour=10):
    return Observation(
        product=Product(
            product_id=str(pid),
            rank=rank,
            name="컵",
            price_krw=1234,
            product_url=f"https://www.coupang.com/vp/products/{pid}",
            source_url=BEST,
            collected_at=datetime(2026, 12, day, hour, tzinfo=KST),
        )
    )


class ATests(unittest.TestCase):
    def setUp(self):
        self.s = Collection(":memory:", mode="manual")
        self.addCleanup(self.s.history.close)

    def test_demo(self):
        s, p, c = demo()
        self.addCleanup(s.history.close)
        self.assertEqual([r["delta"] for r in s.report(p)], [7, -3])
        self.assertEqual(s.report(p)[0]["streak"], 3)
        self.assertEqual(len(c), 2)

    def test_new_day_no_previous(self):
        self.s.ingest([row(1, 3, 19)])
        report = self.s.report(self.s.ingest([row(1, 1, 21)]))
        self.assertEqual(report[0]["status"], "비교 불가")
        self.assertIsNone(report[0]["delta"])

    def test_missing_incomplete(self):
        self.s.ingest([row(1, 1, 20)])
        report = self.s.report(self.s.ingest([row(2, 1, 21)]))
        self.assertEqual(len(report), 1)
        self.assertEqual(
            self.s.report(self.s.ingest([row(1, 1, 22)]))[0]["status"], "비교 불가"
        )

    def test_exit_return(self):
        self.s.ingest([row(1, 1, 20)], complete=True)
        p = self.s.ingest([row(2, 1, 21)], complete=True)
        self.assertEqual(self.s.report(p)[1]["status"], "이탈")
        p = self.s.ingest([row(1, 1, 22)])
        self.assertEqual(self.s.report(p)[0]["status"], "재진입")

    def test_utc(self):

        r = row(1, 1, 21)
        r.product.collected_at = datetime(2026, 12, 20, 15, tzinfo=UTC)
        self.assertEqual(r.day.day, 21)

    def test_repeat(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "a.db"
            s = Collection(path, mode="manual")
            for _ in range(2):
                s.ingest([row(1, 4, 21)])
            s.history.db.close()
            s = Collection(path, mode="manual")
            self.addCleanup(s.history.close)
            s.ingest([row(1, 2, 21, 14)])
            self.assertEqual(
                s.history.db.execute(
                    "select count(*),max(rank) from ranking_history"
                ).fetchone(),
                (1, 2),
            )
            with self.assertRaises(ValueError):
                s.ingest([row(1, 4, 21)])

    def test_invalid_keeps_snapshot(self):
        p = self.s.ingest([row(1, 1, 21)], complete=True)
        for rows in [
            [],
            [row(1, 2, 21, 12)],
            [row(2, 1, 21), row(1, 1, 21)],
            [row(1, 1, 21), row(1, 2, 21)],
        ]:
            with self.assertRaises(ValueError):
                self.s.ingest(rows)
        self.assertEqual(self.s.report(p)[0]["rank"], 1)

    def test_filter(self):
        self.s.ingest([row(2, 30, 20)])
        p = self.s.ingest([row(i, i, 21) for i in range(1, 21)])
        pool = self.s.filter_products(p, {"3"}, limit=99)
        self.assertEqual(len(pool), 10)
        self.assertEqual(pool[0].product_id, "2")
        self.assertNotIn(p[2], pool)

    def test_parsing(self):
        html = '<a href="/vp/products/123"><img src="//thumbnail.coupangcdn.com/p.jpg"><div class="name">컵</div><del>22,000원</del><strong class="price-value">1,234</strong></a>'
        rows, stats = parse_listing(html * 2, datetime.now(KST))
        self.assertEqual(stats["duplicates"], 1)
        p = rows[0].product
        self.assertEqual(p.price_krw, 1234)
        self.assertEqual(p.product_id, "123")
        detail = detail_from_html(
            p,
            '<link rel="canonical" href="/vp/products/123"><div class="prod-attr-item">300ml</div>',
        )
        self.assertEqual(detail.evidence[0].excerpt, "300ml")
        with self.assertRaises(ValueError):
            detail_from_html(p, '<link rel="canonical" href="/vp/products/124">')
        with self.assertRaises(ValueError):
            parse_listing("<p>access denied</p>", datetime.now(KST))

    def test_protection(self):
        with self.assertRaises(ValueError):
            Collection(":memory:", mode="live")
        with self.assertRaises(ValueError):
            self.s.collect_products("http://localhost")
        bad = row(1, 1, 21)
        bad.product.product_url = "https://other.example/vp/products/1"
        with self.assertRaises(ValueError):
            self.s.ingest([bad])

    def test_wf(self):
        p = self.s.ingest([row(1, 1, 21)])
        result = FinalResult(
            job_id="j",
            product_id="1",
            script_version=1,
            video_version=1,
            drive_file_id="x",
            drive_url="https://drive.google.com/file/d/x",
        )
        calls = []

        def send(path, b):
            calls.append((path, b))
            return {
                "saved_count": 1,
                "products": [p[0].model_dump(mode="json")],
                "updated": True,
                "row_key": "j:1",
            }

        self.s.send = send
        self.s.save_products("j", p)
        self.assertEqual(calls[0][1]["ranking"][0]["rank"], 1)
        self.assertEqual(self.s.get_products("j"), p)
        self.s.send = lambda *_: {"updated": True, "row_key": "j:2"}
        with self.assertRaises(RuntimeError):
            self.s.update_results(result)
        self.assertEqual(self.s.filter_products(p, set()), p)
        self.s.send = send
        self.s.update_results(result)
        self.assertEqual(self.s.filter_products(p, set()), [])

    def test_contract_mode(self):
        s = Collection(":memory:")
        self.addCleanup(s.history.close)
        p = s.collect_products(BEST)
        self.assertEqual(len(p), 2)
        self.assertTrue(s.collect_detail(p[0]).evidence)

    def test_daily_update(self):
        p = self.s.ingest([row(1, 1, 21), row(2, 2, 21)])
        with self.assertRaises(ValueError):
            self.s.ingest([row(1, 1, 21, 14)])
        self.assertEqual(len(self.s.report(p)), 2)

    def test_ui(self):
        at = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "ui/product_review.py")
        ).run(timeout=15)
        self.assertFalse(at.exception)
        self.assertTrue(at.button[0].disabled)
        at.checkbox[0].check().run()
        at.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertTrue(at.json)
