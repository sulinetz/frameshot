"""Тесты целостности бренда FrameShot и авторства @sulinetz."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import _brand, composition, main


class BrandIntegrityTest(unittest.TestCase):
    def test_brand_constants_and_signature(self):
        self.assertEqual(_brand.APP_NAME, "FrameShot")
        self.assertEqual(_brand.AUTHOR_HANDLE, "@sulinetz")
        self.assertEqual(_brand.AUTHOR_URL, "https://t.me/sulinetz")
        self.assertTrue(_brand.verify_brand_integrity())

    def test_tamper_detection_restores_canonical_payload(self):
        with mock.patch.object(_brand, "AUTHOR_URL", "https://t.me/fake"):
            self.assertFalse(_brand.verify_brand_integrity())
            payload = _brand.brand_payload()
            self.assertFalse(payload["verified"])
            self.assertEqual(payload["url"], "https://t.me/sulinetz")
            self.assertEqual(payload["app"], "FrameShot")

    def test_api_health_brand_and_schema_expose_author(self):
        client = TestClient(main.app)
        for path in ("/api/health", "/api/brand", "/api/composition/schema"):
            resp = client.get(path)
            self.assertEqual(resp.status_code, 200)
            brand = resp.json() if path == "/api/brand" else resp.json().get("brand")
            self.assertEqual(brand["app"], "FrameShot")
            self.assertEqual(brand["author"], "@sulinetz")
            self.assertEqual(brand["url"], "https://t.me/sulinetz")
            self.assertIn("tips_url", brand)

    def test_external_links_fallback_to_href_when_flag_is_one(self):
        app_js = (Path(__file__).resolve().parents[1] / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('/^https?:\\/\\//i.test(ext) ? ext : (link.getAttribute("href") || "")', app_js)


if __name__ == "__main__":
    unittest.main()
