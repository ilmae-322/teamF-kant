import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.collection.history import KST, Observation
from app.collection.source import BEST
from daily.hitl import MANUAL, READY, Conflict, Reviews, visible

DAY = date(2026, 12, 23)


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.g = Reviews(self.root)
        self.addCleanup(self.g.close)
        self.g.svc.ingest(
            [
                Observation(
                    product={
                        "product_id": str(i),
                        "rank": i,
                        "name": f"테스트 {i}",
                        "product_url": f"https://www.coupang.com/vp/products/{i}?itemId=2&vendorItemId=3",
                        "source_url": BEST,
                        "collected_at": datetime(2026, 12, 23, tzinfo=KST),
                    }
                )
                for i in range(1, 25)
            ]
        )
        self.g.svc.set_video_status("24", "old", "COMPLETED")
        self.s = self.g.prepare(DAY)
        self.job = self.s["job"]

    def test_rounds(self):
        pages = []
        for i in range(1, 4):
            s = self.g.prepare(DAY)
            pages.extend(r["product"]["product_id"] for r in visible(s))
            if i < 3:
                self.g.decide(self.job, i, "next")
        self.assertEqual((len(pages), len(set(pages))), (23, 23))
        self.assertNotIn("24", pages)
        with self.assertRaises(Conflict):
            self.g.decide(self.job, 3, "next")
        self.assertEqual(self.g.decide(self.job, 3, "back")["page"], 1)
        self.assertEqual(self.g.decide(self.job, 4, "forward")["page"], 2)

    def test_single(self):
        calls = []

        def run(ps, *args, **kwargs):
            calls.extend(p.product_id for p in ps)
            return {"selected": 1, "verified": 1, "status": {"1": "OK"}, "path": "test"}

        with self.assertRaises(Conflict):
            self.g.decide(self.job, 1, "approve", "12", runner=run)
        self.assertEqual(
            self.g.decide(self.job, 1, "approve", "1", runner=run)["status"], READY
        )
        for revision in [1, 3]:
            with self.assertRaises(Conflict):
                self.g.decide(self.job, revision, "approve", "1", runner=run)
        self.assertEqual(calls, ["1"])

    def test_cancel(self):
        self.g.decide(self.job, 1, "cancel")
        with self.assertRaises(Conflict):
            self.g.decide(self.job, 2, "approve", "1")

    def test_block(self):
        s = self.g.decide(
            self.job,
            1,
            "approve",
            "1",
            runner=lambda *a, **kw: {
                "selected": 1,
                "verified": 0,
                "status": {"1": "ACCESS_RESTRICTED"},
            },
        )
        self.assertEqual(s["status"], MANUAL)
        with self.assertRaises(Conflict):
            self.g.decide(self.job, 3, "retry", "2")
        self.assertIsNone(self.g.decide(self.job, 3, "reselect")["selected"])

    def test_ui(self):
        (self.root / "clock").mkdir()
        (self.root / "clock" / "review.key").write_text("fixture")
        ui = (
            Path("ui/hitl1.py")
            .read_text()
            .replace('ROOT = Path("artifacts")', f"ROOT = Path({str(self.root)!r})")
            .replace('if __name__ == "__main__":', "if True:")
        )
        at = AppTest.from_string(ui).run()

        def button(label):
            return next(b for b in at.button if b.label == label)

        self.assertTrue(button("상품 선택").disabled)
        at.text_input[0].set_value("wrong")
        button("검토자 인증").click().run()
        self.assertTrue(button("다른 후보 추천").disabled)
        at.text_input[0].set_value("fixture")
        button("검토자 인증").click().run()
        button("다른 후보 추천").click().run()
        self.assertEqual(self.g.load(self.job)["page"], 1)
        button("이전 후보").click().run()
        button("상품 선택").click().run()
        self.assertEqual(self.g.load(self.job)["status"], "WAITING_SELECTION")
        folder = self.root / "ad-20261223" / "search"
        folder.mkdir(parents=True)
        p = self.s["pool"][0]["product"]
        (folder / "product-details.json").write_text(
            json.dumps(
                [
                    {
                        "product": p,
                        "evidence": [
                            {
                                "evidence_id": "x",
                                "source_url": p["product_url"],
                                "source_type": "text",
                                "excerpt": "test",
                                "locator": "text",
                                "captured_at": p["collected_at"],
                            }
                        ],
                    }
                ]
            )
        )
        with patch("daily.details.run_browser", side_effect=AssertionError):
            button("선택 확정 및 상세 수집").click().run(timeout=15)
        self.assertFalse(at.exception)
        self.assertEqual(self.g.load(self.job)["selected"], "1")
        final = self.g.load(self.job)
        self.assertEqual(final["status"], READY)
        self.assertEqual(final["reason"], "BROWSER_IMPORT")
        self.assertEqual(len(json.loads(Path(final["path"]).read_text())), 1)
