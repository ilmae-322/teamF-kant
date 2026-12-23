import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import HttpUrl

from app.collection.service import Collection
from tests.test_collection_a import row


class KeysTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "rank.sqlite"

    def open(self, category="ALL", mode="manual"):
        s = Collection(self.path, category_id=category, mode=mode, allow_live=True)
        self.addCleanup(s.history.close)
        return s

    def test_day_options(self):
        s = self.open()
        for day, rank in [(20, 5), (21, 15)]:
            r = row(1, rank, day)
            r.product.product_url = HttpUrl(
                f"https://www.coupang.com/vp/products/1?itemId={day}&vendorItemId=9{day}"
            )
            r.product.price_krw = day * 100
            p = s.ingest([r])
        self.assertEqual(s.report(p)[0]["delta"], -10)
        db = s.history.db
        self.assertEqual(db.execute("select count(*) from products").fetchone()[0], 1)
        self.assertEqual(
            db.execute(
                "select rank,item_id,vendor_item_id,price_krw from ranking_history order by ranking_date"
            ).fetchall(),
            [(5, "20", "920", 2000), (15, "21", "921", 2100)],
        )

    def test_categories(self):
        a = self.open()
        b = self.open("FOOD")
        p = a.ingest([row(1, 5, 20)])
        b.ingest([row(1, 8, 20)])
        q = b.ingest([row(1, 3, 21)])
        self.assertEqual(b.report(q)[0]["delta"], 5)
        self.assertEqual(a.report(p)[0]["rank"], 5)
        self.assertEqual(
            a.history.db.execute("select count(*) from ranking_history").fetchone()[0],
            3,
        )

    def test_swap_manual_live(self):
        a = self.open()
        b = self.open(mode="live")
        a.ingest([row(1, 1, 21), row(2, 2, 21)])
        p = b.ingest([row(2, 1, 21, 12), row(1, 2, 21, 12)])
        a.ingest([row(2, 1, 21, 12), row(1, 2, 21, 12)])
        self.assertEqual([x["product_id"] for x in a.report(p)], ["2", "1"])
        self.assertEqual(
            a.history.db.execute("select count(*) from ranking_history").fetchone()[0],
            2,
        )

    def test_video(self):
        s = self.open()
        p = s.ingest([row(1, 1, 21)])
        s.set_video_status("1", "job", "PROCESSING")
        self.assertFalse(s.filter_products(p, set()))
        with self.assertRaises(sqlite3.IntegrityError):
            s.set_video_status("1", "race", "PROCESSING")
        s.set_video_status("1", "job", "FAILED")
        self.assertEqual(s.filter_products(p, set()), p)
        s.set_video_status("1", "new", "PROCESSING")
        for _ in range(2):
            s.set_video_status("1", "new", "COMPLETED")
        self.assertFalse(s.filter_products(p, set()))
        self.assertEqual(
            s.history.db.execute("select count(*) from video_history").fetchone()[0], 2
        )

    def legacy(self, collision=False):
        db = sqlite3.connect(self.path)
        db.executescript(
            "CREATE TABLE batches(scope,day,stamp,complete);CREATE TABLE daily(scope,day,id,rank,body);CREATE TABLE finished(mode,id,job);"
        )
        r = row(1, 5, 21)
        for mode in ["manual", "live"] if collision else ["manual"]:
            scope = mode + "|" + str(r.product.source_url)
            db.execute(
                "INSERT INTO batches VALUES(?,?,?,0)",
                (scope, r.day.isoformat(), r.product.collected_at.timestamp()),
            )
            db.execute(
                "INSERT INTO daily VALUES(?,?,?,?,?)",
                (scope, r.day.isoformat(), "1", 5, r.model_dump_json()),
            )
        db.execute("INSERT INTO finished VALUES('manual','1','video1')")
        db.commit()
        db.close()

    def test_migration(self):
        self.legacy()
        s = self.open()
        self.assertTrue(s.report([row(1, 5, 21).product])[0]["finished"])
        self.assertEqual(
            self.open().history.db.execute("pragma foreign_key_check").fetchall(), []
        )

    def test_conflict_rolls_back(self):
        self.legacy(True)
        with self.assertRaises(sqlite3.IntegrityError):
            self.open()
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("select count(*) from daily").fetchone()[0], 2)
        self.assertEqual(db.execute("pragma user_version").fetchone()[0], 0)
        self.assertFalse(
            db.execute(
                "select name from sqlite_master where name='products'"
            ).fetchall()
        )
