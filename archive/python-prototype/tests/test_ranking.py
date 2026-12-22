import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from shorts.ranking.manual import record
from shorts.ranking.weekly import aggregate, load_week

SAMPLE = Path(__file__).parents[1] / "data" / "sample"
END = date(2026, 12, 21)


class RankingTests(unittest.TestCase):
    def test_steady_product_beats_one_day_winner(self):
        def day(*ids):
            return {"products": [{"rank": r, "product_id": i, "name": i} for r, i in enumerate(ids, 1)]}

        result = aggregate([day("A", "B"), day("C", "B"), day("C", "B")], top=3, depth=3)
        self.assertEqual([p["product_id"] for p in result], ["B", "C", "A"])
        self.assertEqual([p["score"] for p in result], [6, 6, 3])

    def test_missing_day_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "2026-12-22"):
            load_week(SAMPLE, "sample", date(2026, 12, 22))


class ManualRecordTests(unittest.TestCase):
    def test_csv_becomes_snapshot_and_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "today.csv"
            source.write_text("rank,product_id,name\n1,11,가\n2,22,나\n", encoding="utf-8-sig")
            path = record(source, Path(tmp), "test", END)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["products"][1], {"rank": 2, "product_id": "22", "name": "나"})
            with self.assertRaises(FileExistsError):
                record(source, Path(tmp), "test", END)

    def test_wrong_ranks_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "today.csv"
            source.write_text("rank,product_id,name\n1,11,가\n3,22,나\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                record(source, Path(tmp), "test", END)


if __name__ == "__main__":
    unittest.main()
