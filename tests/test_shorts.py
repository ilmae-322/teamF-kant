import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from shorts import episode
from shorts.collect.manual import record
from shorts.collect.ranking import aggregate, load_week
from shorts.workflow.routing import next_step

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


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ranking = aggregate(load_week(SAMPLE, "sample", END))

    def test_new_episode_is_blocked_until_complete(self):
        folders = episode.create(self.root, "test", END, self.ranking, "coupang")
        self.assertEqual([f.name for f in folders], [f"rank-{i}" for i in range(1, 6)])
        folder = folders[0]
        self.assertTrue(episode.check(folder))
        path = folder / "episode.json"
        info = json.loads(path.read_text(encoding="utf-8"))
        info.update(title="제목", link_page="https://example.com/links")
        info["product"].update(
            partner_url="https://link.coupang.com/a/test", image_source="직접 촬영"
        )
        path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        (folder / "output" / "final.mp4").touch()
        self.assertEqual(episode.check(folder), [])
        info["description"] = ""
        path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(len(episode.check(folder)), 1)

    def test_existing_episode_is_not_overwritten(self):
        episode.create(self.root, "test", END, self.ranking, "coupang")
        with self.assertRaises(FileExistsError):
            episode.create(self.root, "test", END, self.ranking, "coupang")


class RoutingTests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(next_step("WAITING_SCRIPT", "approve", 1, 1), "render")
        self.assertEqual(next_step("WAITING_PUBLISH", "reject", 1, 1), "publish_cancelled")
        with self.assertRaises(ValueError):
            next_step("WAITING_PUBLISH", "approve", 2, 1)


if __name__ == "__main__":
    unittest.main()
