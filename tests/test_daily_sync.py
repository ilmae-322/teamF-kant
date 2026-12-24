"""Offline checks for the daily Sheets sync. No browser or Google call is made."""

import os
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from app.collection.history import KST
from daily import sync

NOW = datetime(2026, 12, 23, 13, tzinfo=KST)


def cards(count=60, price=1000):
    return [
        {
            "url": f"https://www.coupang.com/vp/products/{i}?itemId=2&vendorItemId=3",
            "raw": f"테스트 {i}\n{price:,}원\n(1,234)",
            "image": "https://thumbnail.coupangcdn.com/x.jpg",
            "description": [f"테스트 {i}", "4.5"],
        }
        for i in range(1, count + 1)
    ]


def target(at, **kwargs):
    return sync.tables(sync.parse(cards(**kwargs), at), at.date().isoformat())


class DailySyncTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"DAILY_SHEET_ID": "fixture"})
        env.start()
        self.addCleanup(env.stop)
        self.db = [[head] + rows for head, rows in zip(sync.HEADS, target(NOW))]
        self.baseline = deepcopy(self.db)
        self.api = MagicMock()
        self.api.get.return_value.execute.return_value = {
            "sheets": [
                {
                    "properties": {
                        "title": tab,
                        "sheetId": i,
                        "gridProperties": {"rowCount": 1000},
                    }
                }
                for i, tab in enumerate(sync.TABS)
            ]
        }
        self.api.batchUpdate.side_effect = self.commit
        # Return copies so the concurrent-edit check compares real snapshots.
        reader = patch("daily.sync.read", side_effect=lambda s: deepcopy(self.db))
        reader.start()
        self.addCleanup(reader.stop)

    def commit(self, spreadsheetId, body):
        self.assertEqual(spreadsheetId, "fixture")
        for request in body["requests"]:
            if "updateCells" not in request:
                continue
            update = request["updateCells"]
            tab = self.db[update["start"]["sheetId"]]
            self.assertEqual(len(tab), update["start"]["rowIndex"])
            for row in update["rows"]:
                tab.append(
                    [
                        next(iter(c.get("userEnteredValue", {}).values()), "")
                        for c in row["values"]
                    ]
                )
        return MagicMock()

    def test_parse(self):
        rows = sync.parse(cards(), NOW)
        first = rows[0]
        self.assertEqual(
            (first.product.price_krw, first.stars, first.reviews), (1000, 4.5, 1234)
        )
        with self.assertRaises(ValueError):
            sync.parse(cards(59), NOW)
        self.assertEqual(len(sync.parse(cards() + cards(1), NOW)), 60)

    def test_next_day_appends_once(self):
        at = NOW + timedelta(days=1)
        day = at.date().isoformat()
        rows = target(at)
        self.assertEqual(sync.write(self.api, deepcopy(self.db), rows, day), 120)
        self.assertEqual(sync.write(self.api, deepcopy(self.db), rows, day), 0)
        self.assertEqual([tab[:61] for tab in self.db], self.baseline)
        self.assertEqual(self.api.batchUpdate.call_count, 1)

    def test_same_day_conflict_and_header_change_stop(self):
        day = NOW.date().isoformat()
        with self.assertRaises(ValueError):
            sync.write(self.api, deepcopy(self.db), target(NOW, price=2000), day)
        self.db[0][0] = ["changed"]
        with self.assertRaises(ValueError):
            sync.write(self.api, deepcopy(self.db), target(NOW), day)
        self.api.batchUpdate.assert_not_called()

    def test_concurrent_edit_stops(self):
        at = NOW + timedelta(days=1)
        stale = deepcopy(self.db)
        self.db[0].append(["edited"])
        with self.assertRaises(ValueError):
            sync.write(self.api, stale, target(at), at.date().isoformat())
        self.api.batchUpdate.assert_not_called()

    def test_missing_sheet_id_stops_before_browser(self):
        with (
            patch.dict(os.environ, {"DAILY_SHEET_ID": ""}),
            patch("daily.sync.capture") as capture,
            self.assertRaises(ValueError),
        ):
            sync.sync()
        capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()
