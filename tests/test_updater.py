"""Тесты проверки обновлений и автообновления из GitHub Releases."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import main, updater


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_state = updater.STATE_FILE
        updater.STATE_FILE = Path(self._tmp.name) / "update.json"

    def tearDown(self):
        updater.STATE_FILE = self._orig_state
        self._tmp.cleanup()

    def test_version_parsing_and_comparison(self):
        self.assertTrue(updater.is_newer("v0.9.1", "0.9.0"))
        self.assertTrue(updater.is_newer("0.10.0", "0.9.9"))
        self.assertFalse(updater.is_newer("0.9.0", "0.9.0"))
        self.assertFalse(updater.is_newer("0.9.0-rc1", "0.9.0"))

    def test_check_extracts_windows_zip_asset(self):
        fake_release = {
            "tag_name": "v99.0.0",
            "html_url": "https://github.com/sulinetz/frameshot/releases/tag/v99.0.0",
            "body": "Новое обновление",
            "assets": [
                {
                    "name": "FrameShot-99.0.0-windows-x64.zip",
                    "browser_download_url": "https://github.com/sulinetz/frameshot/releases/download/v99.0.0/FrameShot-99.0.0-windows-x64.zip",
                }
            ],
        }
        with mock.patch.object(updater, "_fetch", return_value=fake_release):
            res = updater.check(force=True)
        self.assertTrue(res["available"])
        self.assertEqual(res["latest"], "v99.0.0")
        self.assertEqual(res["mode"], "release")
        self.assertTrue(res["asset_url"].endswith("FrameShot-99.0.0-windows-x64.zip"))
        self.assertTrue(res["can_apply"])

    def test_check_detects_git_commits_when_release_not_newer(self):
        fake_release = {
            "tag_name": f"v{updater.__version__}",
            "html_url": "https://github.com/sulinetz/frameshot/releases/latest",
            "assets": [],
        }
        git_info = {
            "git_behind": 2,
            "git_latest": "abc1234",
            "git_notes": "Whisper: проверка модели",
        }
        with mock.patch.object(updater, "_fetch", return_value=fake_release), \
             mock.patch.object(updater, "_is_git_checkout", return_value=True), \
             mock.patch.object(updater, "_check_git_updates", return_value=git_info):
            res = updater.check(force=True)
        self.assertTrue(res["available"])
        self.assertEqual(res["mode"], "git")
        self.assertEqual(res["latest"], "abc1234")
        self.assertEqual(res["git_behind"], 2)
        self.assertEqual(res["notes"], "Whisper: проверка модели")
        self.assertTrue(res["can_apply"])

    def test_apply_endpoint_when_already_up_to_date(self):
        fake_release = {
            "tag_name": f"v{updater.__version__}",
            "html_url": "https://github.com/sulinetz/frameshot/releases/latest",
            "assets": [],
        }
        client = TestClient(main.app)
        with mock.patch.object(updater, "_fetch", return_value=fake_release), \
             mock.patch.object(updater, "_check_git_updates", return_value={"git_behind": 0, "git_latest": "", "git_notes": ""}):
            resp = client.post("/api/update/apply")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["ok"])


if __name__ == "__main__":
    unittest.main()
