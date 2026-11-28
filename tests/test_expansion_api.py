"""API-тесты расширения: экспорт RedGIFs, пакетный ререндер/удаление, пресеты и очередь ссылок."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import db, jobs, main
from vertcut.config import ffmpeg


class ExpansionApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tpath = Path(self.tmp.name)
        self.patches = [
            mock.patch.object(main, "DATA_DIR", tpath),
            mock.patch.object(main, "PROJECTS_DIR", tpath / "projects"),
            mock.patch.object(db, "DB_PATH", tpath / "test.db"),
        ]
        for p in self.patches:
            p.start()
        (tpath / "projects").mkdir(parents=True, exist_ok=True)
        db.init_db()
        self.client = TestClient(main.app)

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_presets_crud(self):
        r = self.client.get("/api/presets")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["presets"], [])

        r = self.client.post("/api/presets", json={
            "name": "Anime RedGIFs",
            "options": {"min_dur": 5, "max_dur": 15, "target_dur": 10, "subtitles": False, "select": "action"},
        })
        self.assertEqual(r.status_code, 200)
        pid = r.json()["preset"]["id"]
        self.assertEqual(r.json()["preset"]["options"]["min_dur"], 5)
        self.assertEqual(r.json()["preset"]["options"]["select"], "action")

        r = self.client.get("/api/presets")
        self.assertEqual(len(r.json()["presets"]), 1)

        r = self.client.delete(f"/api/presets/{pid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["presets"], [])

    def test_batch_projects_endpoint(self):
        submitted = []
        with mock.patch.object(jobs, "submit_project", lambda pid: submitted.append(pid)):
            r = self.client.post("/api/projects/batch", json={
                "urls": ["https://youtube.com/watch?v=1", "https://youtube.com/watch?v=2"],
                "options": {"select": "action", "min_dur": 5, "max_dur": 15, "target_dur": 10},
            })
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(len(body["projects"]), 2)
        self.assertEqual(len(submitted), 2)

        bad = self.client.post("/api/projects/batch", json={"urls": ["not-a-url"]})
        self.assertEqual(bad.status_code, 400)

    def test_clip_edit_validates_roi_and_bars(self):
        r = self.client.post("/api/clips/nonexistent/rerender", json={"facecam_rect": "bad"})
        self.assertEqual(r.status_code, 404)

        proj = db.create_project("https://example.com/v", {})
        db.update_project(proj["id"], source=str(Path(self.tmp.name) / "src.mp4"), duration=60.0)
        clip = db.add_clip(proj["id"], 0, 0.0, 10.0, 0.8, "t", "", "", [], {}, status="ready")
        bad = self.client.post(f"/api/clips/{clip['id']}/rerender", json={"facecam_rect": "oops"})
        self.assertEqual(bad.status_code, 400)

        with mock.patch.object(jobs, "submit_rerender", lambda *_a: None):
            ok = self.client.post(f"/api/clips/{clip['id']}/rerender", json={
                "auto_trim_bars": True,
                "facecam_rect": "0.1,0.1,0.3,0.3",
                "content_rect": "0.2,0.0,0.8,1.0",
            })
        self.assertEqual(ok.status_code, 200)

    def test_batch_rerender_and_batch_delete_clips(self):
        proj = db.create_project("https://example.com/v", {})
        c1 = db.add_clip(proj["id"], 0, 0.0, 10.0, 0.8, "c1", "", "", [], {}, status="ready")
        c2 = db.add_clip(proj["id"], 1, 10.0, 20.0, 0.7, "c2", "", "", [], {}, status="ready")
        calls = []
        with mock.patch.object(jobs, "submit_rerender", lambda cid, patch: calls.append((cid, patch))):
            r = self.client.post(f"/api/projects/{proj['id']}/clips/batch-rerender", json={
                "clip_ids": [c1["id"], c2["id"]],
                "patch": {"subtitles": False, "auto_trim_bars": True},
            })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["queued"], 2)
        self.assertEqual(len(calls), 2)

        d = self.client.post(f"/api/projects/{proj['id']}/clips/batch-delete", json={
            "clip_ids": [c1["id"]],
        })
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d.json()["deleted"], [c1["id"]])
        self.assertEqual(len(db.list_clips(proj["id"])), 1)

    def test_clip_download_webm_and_gif(self):
        proj = db.create_project("https://example.com/v", {})
        pdir = Path(self.tmp.name) / "projects" / proj["id"] / "clips"
        pdir.mkdir(parents=True, exist_ok=True)
        mp4 = pdir / "clip_01.mp4"
        subprocess.run([
            ffmpeg(), "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=180x320:rate=15:d=2",
            "-c:v", "libx264", "-preset", "ultrafast", str(mp4),
        ], check=True)
        clip = db.add_clip(proj["id"], 0, 0.0, 2.0, 0.9, "Anime", "", "", [], {}, status="ready")
        db.update_clip(clip["id"], path=str(mp4))

        rw = self.client.get(f"/api/clips/{clip['id']}/download?format=webm&mute=true")
        self.assertEqual(rw.status_code, 200)
        self.assertIn("video/webm", rw.headers["content-type"])
        self.assertGreater(len(rw.content), 2000)

        rg = self.client.get(f"/api/clips/{clip['id']}/download?format=gif")
        self.assertEqual(rg.status_code, 200)
        self.assertIn("image/gif", rg.headers["content-type"])
        self.assertGreater(len(rg.content), 2000)


if __name__ == "__main__":
    unittest.main()
