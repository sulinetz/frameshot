"""Тесты проверки обновлений из GitHub Releases."""
from __future__ import annotations

import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import app_settings, main, updater


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_state = updater.STATE_FILE
        self._orig_settings_file = app_settings.FILE
        self._env_patch = mock.patch.dict(os.environ, {"FRAMESHOT_NO_UPDATE_CHECK": "0"})
        self._env_patch.start()
        updater.STATE_FILE = Path(self._tmp.name) / "update_cache.json"
        app_settings.FILE = Path(self._tmp.name) / "app_settings.json"

    def tearDown(self):
        self._env_patch.stop()
        updater.STATE_FILE = self._orig_state
        app_settings.FILE = self._orig_settings_file
        self._tmp.cleanup()

    def test_version_parsing_and_comparison(self):
        self.assertTrue(updater.is_newer("v0.10.0", "0.9.4"))
        self.assertTrue(updater.is_newer("1.0.0", "v0.9.4"))
        self.assertTrue(updater.is_newer("v0.9.1", "0.9.0"))
        self.assertFalse(updater.is_newer("v0.9.4", "0.9.4"))
        self.assertFalse(updater.is_newer("0.9.0-rc1", "0.9.0"))

    def test_ignores_draft_and_prerelease(self):
        with mock.patch.object(updater, "_is_git_checkout", return_value=False):
            for flag in ("draft", "prerelease"):
                fake = {
                    "tag_name": "v99.0.0",
                    "html_url": "https://github.com/sulinetz/frameshot/releases/tag/v99.0.0",
                    flag: True,
                    "assets": [],
                }
                with mock.patch.object(updater, "_fetch", return_value=fake):
                    res = updater.check(force=True)
                self.assertFalse(res["available"])
                self.assertIsNone(res["latest"])

    def test_cache_ttl_and_force_refresh(self):
        fake1 = {
            "tag_name": "v99.0.0",
            "html_url": "https://github.com/sulinetz/frameshot/releases/tag/v99.0.0",
            "body": "Первый релиз",
            "assets": [],
        }
        fake2 = {
            "tag_name": "v100.0.0",
            "html_url": "https://github.com/sulinetz/frameshot/releases/tag/v100.0.0",
            "body": "Второй релиз",
            "assets": [],
        }
        with mock.patch.object(updater, "_is_git_checkout", return_value=False), \
             mock.patch.object(updater, "_fetch", side_effect=[fake1, fake2]) as m_fetch:
            r1 = updater.check(force=False)
            r2 = updater.check(force=False)
            self.assertEqual(m_fetch.call_count, 1)
            self.assertEqual(r1["latest"], "v99.0.0")
            self.assertEqual(r2["latest"], "v99.0.0")
            self.assertEqual(r2["notes_short"], "Первый релиз")

            r3 = updater.check(force=True)
            self.assertEqual(m_fetch.call_count, 2)
            self.assertEqual(r3["latest"], "v100.0.0")

    def test_disabled_by_env_and_app_settings(self):
        with mock.patch.dict(os.environ, {"FRAMESHOT_NO_UPDATE_CHECK": "1"}), \
             mock.patch.object(updater, "_fetch") as m_fetch:
            res = updater.check(force=True)
        self.assertFalse(m_fetch.called)
        self.assertFalse(res["available"])

        app_settings.save({"check_updates": False})
        with mock.patch.dict(os.environ, {"FRAMESHOT_NO_UPDATE_CHECK": "0"}), \
             mock.patch.object(updater, "_fetch") as m_fetch:
            res = updater.check(force=False)
        self.assertFalse(m_fetch.called)
        self.assertFalse(res["enabled"])

    def test_safe_fallback_on_network_error_or_403(self):
        err_403 = urllib.error.HTTPError(
            "https://api.github.com", 403, "rate limit", {}, None
        )
        with mock.patch.object(updater, "_is_git_checkout", return_value=False), \
             mock.patch.object(updater, "_fetch", side_effect=err_403):
            res = updater.check(force=True)
        self.assertFalse(res["available"])
        self.assertTrue(res["error"])

        with mock.patch.object(updater, "_is_git_checkout", return_value=False), \
             mock.patch.object(updater, "_fetch", side_effect=TimeoutError("timed out")):
            res2 = updater.check(force=True)
        self.assertFalse(res2["available"])
        self.assertIn("timed out", res2["error"])

    def test_api_routes_get_and_post_check(self):
        fake = {
            "tag_name": "v99.0.0",
            "html_url": "https://github.com/sulinetz/frameshot/releases/tag/v99.0.0",
            "body": "Новое обновление\nДетали",
            "assets": [
                {
                    "name": "FrameShot-99.0.0-windows-x64.zip",
                    "browser_download_url": "https://github.com/sulinetz/frameshot/releases/download/v99.0.0/FrameShot-99.0.0-windows-x64.zip",
                }
            ],
        }
        client = TestClient(main.app)
        with mock.patch.dict(os.environ, {"FRAMESHOT_NO_UPDATE_CHECK": "0"}), \
             mock.patch.object(updater, "_is_git_checkout", return_value=False), \
             mock.patch.object(updater, "_fetch", return_value=fake):
            resp = client.post("/api/update/check")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["available"])
        self.assertEqual(data["latest"], "v99.0.0")
        self.assertEqual(data["notes_short"], "Новое обновление")

        resp_get = client.get("/api/update")
        self.assertEqual(resp_get.status_code, 200)
        self.assertEqual(resp_get.json()["latest"], "v99.0.0")


if __name__ == "__main__":
    unittest.main()
