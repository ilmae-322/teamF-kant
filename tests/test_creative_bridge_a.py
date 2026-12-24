import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from app.collection.creative_bridge import analyze, configured, image_claims, run_once
from app.collection.search import parse_detail
from app.shared.schemas import ExtractedFeature
from tests.test_search_a import TEXT, URL, P


class Bridge(unittest.TestCase):
    def setUp(self):
        product = P.model_validate(
            {**P.model_dump(), "image_url": "https://thumbnail.coupangcdn.com/item.jpg"}
        )
        self.d = parse_detail(product, URL, TEXT)
        self.f = ExtractedFeature(
            feature_id="f",
            product_id=P.product_id,
            claim="이미지 후보",
            evidence_ids=self.d.images[0].evidence_ids,
        )
        self.s = Mock()
        self.s.extract_features.return_value = [self.f]
        self.s.validate_evidence.side_effect = lambda d, fs: fs
        env = patch.dict(os.environ, A_CREATIVE_FACTORY="app.creative.sample:build")
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name

    def test_handoff(self):
        candidate = analyze(self.s, self.d, 31)
        self.assertEqual(image_claims(candidate), [self.f.claim])
        self.assertEqual(candidate.detail, self.d)
        self.s.generate_script.assert_not_called()

    def test_invalid_features(self):
        for attrs in [
            {"product_id": "wrong"},
            {"evidence_ids": ["bad"]},
            {"claim": " "},
            {"evidence_ids": []},
        ]:
            self.s.extract_features.return_value = [self.f.model_copy(update=attrs)]
            with self.assertRaises(ValueError):
                analyze(self.s, self.d, 31)
        self.s.validate_evidence.assert_not_called()

    def test_changed_claim(self):
        self.s.validate_evidence.side_effect = lambda d, fs: [
            self.f.model_copy(update={"claim": "new"})
        ]
        with self.assertRaises(ValueError):
            analyze(self.s, self.d, 31)

    def test_cache_and_version(self):
        invoke = Mock(return_value=analyze(self.s, self.d, 31))
        for _ in range(2):
            run_once(self.d, 31, self.folder, invoke=invoke)
        self.assertEqual(invoke.call_count, 1)
        with patch.dict(os.environ, A_CREATIVE_VERSION="other-version"):
            run_once(self.d, 31, self.folder, invoke=invoke)
        self.assertEqual(invoke.call_count, 2)

    def test_no_blind_retry(self):
        invoke = Mock(side_effect=TimeoutError())
        for error in [TimeoutError, FileExistsError]:
            with self.assertRaises(error):
                run_once(self.d, 31, self.folder, invoke=invoke)
        invoke.assert_called_once()

    def test_factory(self):
        with (
            patch.dict(os.environ, A_CREATIVE_FACTORY="os:system"),
            self.assertRaises(ValueError),
        ):
            configured()
        with patch.dict(os.environ, A_CREATIVE_FACTORY=""):
            self.assertEqual(configured(), "")
            with self.assertRaises(ValueError):
                run_once(self.d, 31, self.folder)

    def test_subprocess_handoff(self):
        import shutil
        from pathlib import Path

        import app.collection.creative_bridge as bridge

        # Isolate the test provider from the actual creative package.
        root = Path(self.folder)
        app = Path(bridge.__file__).resolve().parents[1]
        for part in ("collection", "shared"):
            shutil.copytree(
                app / part,
                root / "app" / part,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        (root / "app" / "__init__.py").touch()
        creative = root / "app" / "creative"
        creative.mkdir()
        (creative / "__init__.py").touch()
        (creative / "sample.py").write_text(
            """from app.shared.schemas import ExtractedFeature
class Stub:
    def extract_features(self, detail):
        print('fixture')
        return [ExtractedFeature(feature_id='fixture', product_id=detail.product.product_id,
                claim='image', evidence_ids=detail.images[0].evidence_ids)]
    def validate_evidence(self, detail, features):
        return features
def build():
    return Stub()
"""
        )
        with patch.object(
            bridge, "__file__", str(root / "app/collection/creative_bridge.py")
        ):
            result = run_once(self.d, 31, root)
        self.assertEqual(image_claims(result), ["image"])
        self.assertEqual(result.detail, self.d)
