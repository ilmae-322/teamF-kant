import copy
import tempfile
import unittest
from pathlib import Path

from shorts import contracts as c
from shorts import demo
from shorts.approval import decision, pipeline
from shorts.approval.sheet import LocalSheet

APPROVERS = {"가", "나"}


class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sheet = LocalSheet(Path(tmp.name) / "sheet.json")
        self.sheet.save(c.new_row("V001", "https://link.coupang.com/a/test", [], "가"))
        self.agents = {"product": demo.product, "script": demo.script, "video": demo.video}
        self.sent = []

    def run_flow(self):
        return pipeline.run(self.sheet, "V001", self.agents, self.sent.append)

    def answer(self, answer, version=1, by="나", comment=""):
        row = self.sheet.get("V001")
        decision.decide(row, answer, by, version, APPROVERS, comment)
        self.sheet.save(row)

    def test_two_approvals_reach_upload(self):
        self.assertEqual(self.run_flow()["status"], c.SCRIPT_REVIEW)
        self.run_flow()  # 답을 기다리는 동안에는 진행하지도, 또 알리지도 않는다.
        self.assertEqual(len(self.sent), 1)
        self.answer("approve")
        self.assertEqual(self.run_flow()["status"], c.VIDEO_REVIEW)
        self.answer("approve")
        row = self.run_flow()
        self.assertEqual(row["status"], c.UPLOAD_READY)
        decision.verify_approved(row, "video")
        self.assertEqual([a["stage"] for a in row["approvals"]], ["script", "video"])

    def test_script_revision_uses_comment_and_new_version(self):
        self.run_flow()
        self.answer("revise", comment="더 짧게")
        row = self.run_flow()
        self.assertEqual(row["script_version"], 2)
        self.assertIn("더 짧게", row["script"]["scenes"][0]["caption"])
        with self.assertRaisesRegex(ValueError, "버전"):
            self.answer("approve", version=1)

    def test_video_revision_needs_first_approval_again(self):
        self.run_flow()
        self.answer("approve")
        self.run_flow()
        self.answer("revise", comment="자막 수정")
        self.assertEqual(self.run_flow()["status"], c.SCRIPT_REVIEW)

    def test_reject_stops(self):
        self.run_flow()
        self.answer("reject", comment="상품 부적합")
        self.assertEqual(self.run_flow()["status"], c.REJECTED)

    def test_invalid_decisions_are_blocked(self):
        with self.assertRaisesRegex(ValueError, "기다리는"):
            self.answer("approve")
        self.run_flow()
        for kwargs in ({"by": "가"}, {"by": "모르는 사람"}, {"answer": "revise"}):
            with self.assertRaises(ValueError):
                self.answer(**{"answer": "approve", **kwargs})
        self.assertEqual(self.sheet.get("V001")["status"], c.SCRIPT_REVIEW)

    def test_edit_while_waiting_needs_new_request(self):
        self.run_flow()
        row = self.sheet.get("V001")
        row["script"]["title"] = "바꾼 제목"
        self.sheet.save(row)
        with self.assertRaisesRegex(ValueError, "바뀌었습니다"):
            self.answer("approve")
        pipeline.request_again(self.sheet, "V001", self.sent.append)
        self.answer("approve", version=2)

    def test_edit_after_approval_blocks_video(self):
        self.run_flow()
        self.answer("approve")
        row = self.sheet.get("V001")
        row["script"]["title"] = "바꾼 제목"
        self.sheet.save(row)
        self.assertEqual(self.run_flow()["status"], c.NEEDS_CHECK)

    def test_bad_script_is_retried_twice_then_stops_and_can_resume(self):
        calls = []

        def bad(row):
            calls.append(row["feedback"])
            script = demo.script(row)
            script["scenes"][1]["caption"] = "50cm"
            return script

        good = self.agents["script"]
        self.agents["script"] = bad
        row = self.run_flow()
        self.assertEqual((row["status"], len(calls)), (c.NEEDS_CHECK, 3))
        self.assertIn("50", calls[1])
        self.agents["script"] = good
        pipeline.retry(self.sheet, "V001")
        self.assertEqual(self.run_flow()["status"], c.SCRIPT_REVIEW)

    def test_failed_notification_is_sent_next_time_without_rework(self):
        def broken(text):
            raise OSError("연결 실패")

        row = pipeline.run(self.sheet, "V001", self.agents, broken)
        self.assertEqual(row["status"], c.SCRIPT_REVIEW)
        self.assertIn("연결 실패", row["error"])
        row = self.run_flow()
        self.assertEqual((row["script_version"], row["error"], len(self.sent)), (1, "", 1))

    def test_running_row_is_not_started_twice(self):
        row = self.sheet.get("V001")
        row["status"] = c.PRODUCT_RUNNING
        self.sheet.save(row)
        self.assertEqual(self.run_flow()["status"], c.PRODUCT_RUNNING)


class ContractTests(unittest.TestCase):
    def test_only_coupang_links(self):
        for url in ("http://link.coupang.com/a", "https://fakecoupang.com/a", "링크"):
            with self.assertRaises(ValueError):
                c.new_row("V001", url, [], "가")

    def test_product_and_script_need_evidence(self):
        product = demo.product({})
        self.assertEqual(c.check_product(product), [])
        few = copy.deepcopy(product)
        few["facts"].pop()
        self.assertTrue(c.check_product(few))
        script = demo.script({"feedback": ""})
        self.assertEqual(c.check_script(script, product), [])
        script["scenes"][1]["fact_ids"] = ["F9"]
        self.assertTrue(c.check_script(script, product))

    def test_video_needs_disclosure(self):
        video = demo.video({"id": "V001", "video_version": 0})
        self.assertEqual(c.check_video(video), [])
        self.assertTrue(c.check_video({**video, "disclosure_end": False}))


if __name__ == "__main__":
    unittest.main()
