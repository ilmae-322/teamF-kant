import unittest

from if_story.workflow.routing import next_step


class RoutingTests(unittest.TestCase):
    def test_approval_targets(self):
        self.assertEqual(next_step("WAITING_PRODUCTION", "approve", 1, 1), "submit_video")
        self.assertEqual(next_step("WAITING_STORAGE", "approve", 1, 1), "upload_drive")

    def test_rejection(self):
        self.assertEqual(next_step("WAITING_PRODUCTION", "reject", 1, 1), "rejected")
        self.assertEqual(next_step("WAITING_STORAGE", "reject", 1, 1), "storage_cancelled")

    def test_revision_requires_new_plan(self):
        self.assertEqual(next_step("WAITING_STORAGE", "revise", 2, 2), "revise_storyboard")

    def test_stale_version(self):
        with self.assertRaises(ValueError):
            next_step("WAITING_STORAGE", "approve", 2, 1)

    def test_invalid_transition(self):
        for status, decision in [("SUCCEEDED", "approve"), ("WAITING_STORAGE", "skip")]:
            with self.assertRaises(ValueError):
                next_step(status, decision, 1, 1)
