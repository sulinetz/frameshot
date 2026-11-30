"""Тесты планировщика, БД очереди, генератора серий/хештегов и cookies для TikTok."""
from __future__ import annotations

import datetime as _dt
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import db, main, tiktok


class TikTokModuleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patcher_db = mock.patch.object(db, "DB_PATH", Path(self.tmp.name) / "t.db")
        self.patcher_data = mock.patch.object(tiktok, "DATA_DIR", Path(self.tmp.name))
        self.patcher_db.start()
        self.patcher_data.start()
        db.init_db()

    def tearDown(self):
        self.patcher_data.stop()
        self.patcher_db.stop()
        self.tmp.cleanup()

    def test_extract_series_tag_formats(self):
        self.assertEqual(tiktok.extract_series_tag("Show S01E02 1080p"), "s1se2")
        self.assertEqual(tiktok.extract_series_tag("anime_s1se2_dub.mkv"), "s1se2")
        self.assertEqual(tiktok.extract_series_tag("Series 2x14 final"), "s2se14")
        self.assertEqual(tiktok.extract_series_tag("Ведьмак 1 сезон 3 серия"), "s1se3")
        self.assertEqual(tiktok.extract_series_tag("Выпуск Серия 07"), "se7")
        self.assertEqual(tiktok.extract_series_tag("Обычный стрим без номера"), "")

    def test_build_tags_and_caption_include_series_and_part(self):
        tags = tiktok.build_tags(
            series_tag="s1se2",
            part_num=3,
            main_tag="экшен",
            fixed_tags="#рек, #нарезки #s1se2",
            series_part_style="underscore",
            max_tags=6,
        )
        self.assertEqual(tags, ["#s1se2", "#s1se2_3", "#экшен", "#рек", "#нарезки"])

        caption = tiktok.build_caption(
            title="Момент с боссом",
            series_tag="s1se2",
            part_num=2,
            main_tag="клатч",
            settings={"template": "{title} {part}\n{tags}", "fixed_tags": "#рек"},
        )
        self.assertIn("Момент с боссом ч.2", caption)
        self.assertIn("#s1se2 #s1se2_2 #клатч #рек", caption)

    def test_plan_slots_skips_occupied_and_keeps_min_lead(self):
        now = _dt.datetime(2026, 11, 30, 12, 0).timestamp()
        existing = [_dt.datetime(2026, 11, 30, 14, 0).timestamp()]
        slots = tiktok.plan_slots(
            3,
            {"times": ["14:00", "19:00"], "jitter_min": 0, "min_lead_min": 25},
            existing,
            now_ts=now,
            deterministic=True,
        )
        self.assertEqual(len(slots), 3)
        self.assertEqual(_dt.datetime.fromtimestamp(slots[0]).strftime("%Y-%m-%d %H:%M"), "2026-11-30 19:00")
        self.assertEqual(_dt.datetime.fromtimestamp(slots[1]).strftime("%Y-%m-%d %H:%M"), "2026-12-01 14:00")
        self.assertEqual(_dt.datetime.fromtimestamp(slots[2]).strftime("%Y-%m-%d %H:%M"), "2026-12-01 19:00")

    def test_enqueue_splits_10_day_window_and_tracks_days_ahead(self):
        now = _dt.datetime(2026, 11, 30, 10, 0).timestamp()
        proj = db.create_project("local:show_S01E02.mp4", {}, title="Сериал S01E02")
        clip_ids = []
        for i in range(12):
            p = Path(self.tmp.name) / f"c{i}.mp4"
            p.write_bytes(b"mp4")
            clip = db.add_clip(proj["id"], i, float(i * 10), float(i * 10 + 9), 0.9,
                               f"Клип {i+1}", "", "", [], {"main_tag": "драма"}, status="ready")
            db.update_clip(clip["id"], path=str(p))
            clip_ids.append(clip["id"])

        acc = tiktok.ensure_account()
        db.update_publish_account(
            acc["id"],
            settings={**acc["settings"], "times": ["18:00"], "jitter_min": 0},
        )
        res = tiktok.enqueue_project_clips(proj["id"], clip_ids=clip_ids, now_ts=now)
        self.assertEqual(res["series_tag"], "s1se2")
        self.assertEqual(res["queued"], 12)
        summary = res["summary"]
        # При 1 посте в день 12 клипов: 10 попадают в 10-дневное окно, 2 ждут окна.
        self.assertEqual(summary["queued"], 10)
        self.assertEqual(summary["waiting_window"], 2)
        self.assertEqual(summary["booked_days_ahead"], 11)

        # Защита от дублей: если первый клип уже uploaded, повторный enqueue его пропускает.
        first_job = res["jobs"][0]
        db.update_publish_job(first_job["id"], status="uploaded", uploaded_at=now)
        res2 = tiktok.enqueue_project_clips(proj["id"], clip_ids=[clip_ids[0]], now_ts=now)
        self.assertEqual(res2["queued"], 0)
        self.assertEqual(res2["skipped_uploaded"], 1)
        self.assertEqual(res2["summary"]["uploaded"], 1)

        # Когда проходит 3 дня, задачи из waiting_window переходят в queued.
        later = now + 3 * 86400
        later_summary = tiktok.queue_summary(acc["id"], now_ts=later)
        self.assertEqual(later_summary["waiting_window"], 0)

    def test_normalize_cookies_json(self):
        cookies = tiktok.normalize_cookies_json([
            {
                "name": "sessionid",
                "value": "abc",
                "domain": ".tiktok.com",
                "expirationDate": 1800000000.5,
                "sameSite": "no_restriction",
                "httpOnly": True,
                "secure": True,
            }
        ])
        self.assertEqual(len(cookies), 1)
        self.assertEqual(cookies[0]["sameSite"], "None")
        self.assertEqual(cookies[0]["expires"], 1800000000)

    def test_tiktok_api_endpoints_roundtrip(self):
        client = TestClient(main.app)
        proj = db.create_project("local:ep.mp4", {}, title="Сериал 2 сезон 4 серия")
        p = Path(self.tmp.name) / "clip1.mp4"
        p.write_bytes(b"mp4")
        clip = db.add_clip(proj["id"], 0, 0.0, 15.0, 0.85, "Эпичный финал", "", "", [],
                           {"main_tag": "экшен"}, status="ready")
        db.update_clip(clip["id"], path=str(p))

        st = client.get("/api/tiktok")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.json()["account"]["platform"], "tiktok")

        upd = client.post("/api/tiktok/settings", json={
            "times": ["12:00", "20:00"],
            "fixed_tags": "#рек #аниме",
            "series_part_style": "part",
        })
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["account"]["settings"]["times"], ["12:00", "20:00"])

        enq = client.post("/api/tiktok/enqueue", json={
            "project_id": proj["id"],
            "clip_ids": [clip["id"]],
            "start_part": 4,
        })
        self.assertEqual(enq.status_code, 200)
        body = enq.json()
        self.assertEqual(body["series_tag"], "s2se4")
        self.assertEqual(body["queued"], 1)
        job = body["jobs"][0]
        self.assertIn("#s2se4", job["caption"])
        self.assertIn("#ч4", job["caption"])

        patched = client.patch(f"/api/tiktok/jobs/{job['id']}", json={"caption": "Новый текст #s2se4"})
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["job"]["caption"], "Новый текст #s2se4")

        deleted = client.delete(f"/api/tiktok/jobs/{job['id']}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["summary"]["total"], 0)

    def test_submit_ready_respects_aria_and_data_disabled(self):
        class FakeBtn:
            def __init__(self, enabled=True, aria="false", data="false"):
                self._enabled = enabled
                self._attrs = {"aria-disabled": aria, "data-disabled": data}

            def is_enabled(self):
                return self._enabled

            def get_attribute(self, name):
                return self._attrs.get(name)

        self.assertTrue(tiktok._is_submit_ready(FakeBtn(True, "false", "false")))
        self.assertFalse(tiktok._is_submit_ready(FakeBtn(True, "true", "false")))
        self.assertFalse(tiktok._is_submit_ready(FakeBtn(True, "false", "true")))
        self.assertFalse(tiktok._is_submit_ready(FakeBtn(False, "false", "false")))

    def test_minimized_and_timeout_settings_and_summary_counts(self):
        client = TestClient(main.app)
        upd = client.post("/api/tiktok/settings", json={
            "browser_minimized": True,
            "job_timeout_min": 12,
        })
        self.assertEqual(upd.status_code, 200)
        settings = upd.json()["account"]["settings"]
        self.assertTrue(settings["browser_minimized"])
        self.assertEqual(settings["job_timeout_min"], 12)

        proj = db.create_project("https://example.com/v", options={}, title="Test")
        clip = db.add_clip(proj["id"], 0, 0.0, 15.0, 0.9, "Клип", "Хук", "Текст", [], {})
        job = db.upsert_publish_job(
            account_id=tiktok.DEFAULT_ACCOUNT_ID,
            project_id=proj["id"],
            clip_id=clip["id"],
            series_tag="",
            part_num=1,
            caption="test",
            mode="schedule",
            scheduled_at=time.time() + 3600,
            status="timeout",
        )
        summary = tiktok.queue_summary(tiktok.DEFAULT_ACCOUNT_ID)
        self.assertEqual(summary["timeout"], 1)
        self.assertIn("needs_login", summary)
        db.delete_publish_job(job["id"])

    def test_reschedule_endpoint_repacks_queued_jobs(self):
        client = TestClient(main.app)
        tiktok.ensure_account()
        proj = db.create_project("https://example.com/v", options={}, title="Test")
        clip1 = db.add_clip(proj["id"], 0, 0.0, 15.0, 0.9, "К1", "Х1", "Т1", [], {})
        clip2 = db.add_clip(proj["id"], 1, 15.0, 30.0, 0.9, "К2", "Х2", "Т2", [], {})
        far_ts = time.time() + 5 * 86400
        j1 = db.upsert_publish_job(
            account_id=tiktok.DEFAULT_ACCOUNT_ID,
            project_id=proj["id"],
            clip_id=clip1["id"],
            part_num=1,
            caption="c1",
            mode="schedule",
            scheduled_at=far_ts,
            status="queued",
        )
        j2 = db.upsert_publish_job(
            account_id=tiktok.DEFAULT_ACCOUNT_ID,
            project_id=proj["id"],
            clip_id=clip2["id"],
            part_num=2,
            caption="c2",
            mode="schedule",
            scheduled_at=far_ts + 3600,
            status="uploaded",
        )
        client.post("/api/tiktok/settings", json={"times": ["10:00", "11:00", "12:00"], "jitter_min": 0})
        res = client.post("/api/tiktok/reschedule")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["rescheduled"], 1)
        updated_j1 = db.get_publish_job(j1["id"])
        updated_j2 = db.get_publish_job(j2["id"])
        self.assertNotEqual(updated_j1["scheduled_at"], far_ts)
        self.assertEqual(updated_j2["scheduled_at"], far_ts + 3600)

    def test_enqueue_respects_chronological_order(self):
        proj = db.create_project("https://example.com/v", options={"export_order": "chrono"}, title="Show S1E1")
        # idx=0 стоит позже по таймкоду (score выше), idx=1 — раньше (start=10.0)
        c_late = db.add_clip(proj["id"], 0, 120.0, 140.0, 0.95, "Поздний", "Х1", "Т1", [], {})
        c_early = db.add_clip(proj["id"], 1, 10.0, 30.0, 0.70, "Ранний", "Х2", "Т2", [], {})
        db.update_clip(c_late["id"], status="ready", path="/tmp/late.mp4")
        db.update_clip(c_early["id"], status="ready", path="/tmp/early.mp4")

        res = tiktok.enqueue_project_clips(proj["id"], start_part=1)
        jobs = sorted(res["jobs"], key=lambda j: j["part_num"])
        self.assertEqual([j["clip_id"] for j in jobs], [c_early["id"], c_late["id"]])


if __name__ == "__main__":
    unittest.main()
