"""Тесты режима хайлайта: отбор сцен нейросетью в хронологии и пересборка."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from vertcut import db, main, pipeline, semantic


class HighlightTest(unittest.TestCase):
    def setUp(self):
        db.init_db()
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_projects = pipeline.PROJECTS_DIR
        self._orig_main_projects = main.PROJECTS_DIR
        pipeline.PROJECTS_DIR = Path(self._tmp.name)
        main.PROJECTS_DIR = Path(self._tmp.name)

    def tearDown(self):
        pipeline.PROJECTS_DIR = self._orig_projects
        main.PROJECTS_DIR = self._orig_main_projects
        self._tmp.cleanup()

    def test_find_highlight_scenes_chronological_and_budget(self):
        # Создаём длинную расшифровку (12 предложений по ~20 сек = 240 сек)
        topics = [
            "Главный герой приезжает в старый город и встречает детектива.",
            "На вокзале происходит странная встреча с незнакомцем в плаще.",
            "Они обсуждают карту сокровищ и забытую лабораторию под землёй.",
            "Внезапно начинается погоня по ночным улицам и крышам.",
            "Герой находит секретный дневник с кодом от главного сейфа.",
            "Предатель раскрывает свои планы прямо в прямом эфире.",
            "Команда собирается вместе чтобы остановить запуск ракеты.",
            "Таймер отсчитывает последние секунды перед взрывом бункера.",
            "В финальной схватке герой побеждает и спасает весь город.",
            "После титров появляется загадочное письмо из будущего.",
            "На рассвете друзья прощаются на берегу океана.",
            "Последний кадр показывает открытую дверь в новый мир.",
        ]
        segments = []
        for i, text in enumerate(topics):
            start = i * 20.0
            end = start + 18.0
            words = [{"word": w, "start": start + j * 1.5, "end": start + j * 1.5 + 1.2}
                     for j, w in enumerate(text.split())]
            segments.append({
                "start": start,
                "end": end,
                "text": text,
                "words": words,
            })
        # Имитируем ответ DeepSeek с разным score (в том числе в обратном порядке)
        fake_items = [
            {"from": 8, "to": 9, "score": 0.95, "title": "Кульминация", "why": "Развязка"},
            {"from": 0, "to": 1, "score": 0.85, "title": "Завязка", "why": "Начало"},
            {"from": 4, "to": 5, "score": 0.75, "title": "Поворот", "why": "Середина"},
            {"from": 6, "to": 7, "score": 0.30, "title": "Проходная", "why": "Не нужна"},
        ]
        with mock.patch.object(semantic.app_settings, "api_key", return_value="sk-test"), \
             mock.patch.object(semantic, "_ask_highlight", return_value=fake_items), \
             mock.patch.object(semantic.analyze, "energy_curve", return_value=([-20.0] * 1000, -20.0)):
            scenes = semantic.find_highlight_scenes(
                segments, Path("dummy.mp4"), 240.0,
                opts={"picker": "deepseek", "highlight_target_min": 2, "highlight_use_dynamics": False},
            )
        self.assertGreaterEqual(len(scenes), 2)
        # Строго хронологический порядок
        starts = [s["start"] for s in scenes]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(scenes[0]["title"], "Завязка")
        self.assertEqual(scenes[-1]["title"], "Кульминация")

    def test_highlight_rebuild_endpoint(self):
        proj = db.create_project("https://example.com/v", {"task_mode": "highlight"}, title="Test HL")
        pid = proj["id"]
        src = Path(self._tmp.name) / pid / "source.mp4"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(b"fake")
        db.update_project(pid, source=str(src), status="done")
        c1 = db.add_clip(pid, 0, 10.0, 25.0, 0.9, "Сцена 1", "Сцена 1", "", [], {"included": True})
        c2 = db.add_clip(pid, 1, 50.0, 70.0, 0.8, "Сцена 2", "Сцена 2", "", [], {"included": True})

        def fake_render(source, scenes, out_path, workdir, **kwargs):
            out_path.write_bytes(b"mp4")
            return out_path

        client = TestClient(main.app)
        with mock.patch.object(pipeline.render, "render_highlight", side_effect=fake_render), \
             mock.patch.object(pipeline.utils, "probe", return_value={"duration": 15.0, "width": 1920, "height": 1080}):
            resp = client.post(f"/api/projects/{pid}/highlight/rebuild", json={"included_ids": [c1["id"]]})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["highlight"]["scenes"], 1)
        self.assertEqual(data["highlight"]["duration"], 15.0)
        self.assertFalse(db.get_clip(c2["id"])["settings"]["included"])
        db.delete_project(pid)

    def test_llm_context_in_prompts_and_cache_key(self):
        sents = [{"start": 0.0, "end": 5.0, "text": "Привет мир", "words": []}]
        ctx = "это аниме про юмор и высмеивание сюжетов"
        p_clip = semantic._prompt(sents, [0], 60.0, {"min_dur": 15, "max_dur": 60, "target_dur": 30, "llm_context": ctx})
        p_hl = semantic._highlight_prompt(sents, [0], 60.0, 30.0, 0, 1, "", llm_context=ctx)
        self.assertIn(ctx, p_clip)
        self.assertIn(ctx, p_hl)
        k1 = semantic._cache_key("deepseek", sents, 60.0, {"llm_context": ""})
        k2 = semantic._cache_key("deepseek", sents, 60.0, {"llm_context": ctx})
        self.assertNotEqual(k1, k2)

    def test_chapters_edl_transcript_search_and_generate_copy(self):
        import json
        proj = db.create_project("https://example.com/v", {"task_mode": "highlight", "highlight_crossfade": 0.5}, title="Movie")
        pid = proj["id"]
        pdir = Path(self._tmp.name) / pid
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "transcript.json").write_text(json.dumps({
            "segments": [
                {"start": 10.0, "end": 15.0, "text": "Секретный пароль от двери"},
                {"start": 30.0, "end": 35.0, "text": "Погоня на крыше"},
            ]
        }), encoding="utf-8")
        db.add_clip(pid, 0, 10.0, 25.0, 0.9, "Завязка", "Завязка", "", [], {"included": True})
        db.add_clip(pid, 1, 50.0, 70.0, 0.8, "Погоня", "Погоня", "", [], {"included": True})

        client = TestClient(main.app)
        chap = client.get(f"/api/projects/{pid}/highlight/chapters")
        self.assertEqual(chap.status_code, 200)
        self.assertIn("00:00 Завязка", chap.json()["text"])
        self.assertIn("00:15 Погоня", chap.json()["text"])

        edl = client.get(f"/api/projects/{pid}/highlight/edl")
        self.assertEqual(edl.status_code, 200)
        self.assertIn("TITLE: Movie", edl.text)
        self.assertIn("001  AX", edl.text)

        tr = client.get(f"/api/projects/{pid}/transcript?q=пароль")
        self.assertEqual(tr.status_code, 200)
        self.assertEqual(len(tr.json()["segments"]), 1)

        added = client.post(f"/api/projects/{pid}/highlight/add-scene", json={"start": 30.0, "end": 42.0, "title": "Новая сцена"})
        self.assertEqual(added.status_code, 200)
        self.assertEqual(len(db.list_clips(pid)), 3)

        with mock.patch.object(semantic.app_settings, "api_key", return_value="sk-test"), \
             mock.patch.object(semantic, "_chat", return_value=('{"titles":["Топ развязка"],"description":"Кратко о главном","hashtags":["#кино"]}', {})):
            copy_res = client.post(f"/api/projects/{pid}/generate-copy")
        self.assertEqual(copy_res.status_code, 200)
        self.assertEqual(copy_res.json()["titles"], ["Топ развязка"])
        db.delete_project(pid)

    def test_highlight_no_speech_empty_segments(self):
        with mock.patch.object(semantic.analyze, "energy_curve", return_value=([-10.0] * 400, -20.0)), \
             mock.patch.object(semantic.analyze, "find_action_segments", return_value=[
                 {"start": 5.0, "end": 20.0, "score": 0.9, "title": "Экшен 1", "words": []}
             ]):
            scenes = semantic.find_highlight_scenes(
                [], Path("dummy.mp4"), 120.0,
                opts={"picker": "deepseek", "highlight_target_min": 1, "highlight_use_dynamics": True},
            )
        self.assertEqual(len(scenes), 1)
        self.assertEqual(scenes[0]["title"], "Экшен 1")

    def test_highlight_dynamics_with_context_and_multichunk_transcript(self):
        import json
        import re

        # Длинный транскрипт (~800 сек), как у полнометражного фильма.
        segments = []
        for i in range(40):
            text = (f"Сцена {i}: герой обсуждает важное событие, "
                    "принимает трудное решение и двигает сюжет дальше.")
            start = i * 20.0
            end = start + 18.0
            words = [{"word": w, "start": start + j * 1.2,
                      "end": start + j * 1.2 + 1.0}
                     for j, w in enumerate(text.split())]
            segments.append({"start": start, "end": end, "text": text, "words": words})
        duration = 40 * 20.0

        prompts: list[str] = []

        def fake_chat(provider, messages):
            user = messages[-1]["content"]
            prompts.append(user)
            indexes = [int(m) for m in re.findall(r"^\[(\d+)\]", user, flags=re.M)]
            first = indexes[0]
            second = indexes[1] if len(indexes) > 1 else first
            return json.dumps([{
                "from": first, "to": second, "score": 0.7,
                "title": f"Сцена {first}", "why": "важный поворот",
            }]), {}

        ctx = "Интерстеллар: команда ищет новый дом для человечества"
        # Громкость выше mean_db, чтобы loud гарантированно был > 0.
        curve = [-10.0] * int(duration / 0.25)
        with mock.patch.object(semantic.app_settings, "api_key", return_value="sk-test"), \
             mock.patch.dict(semantic.PROVIDERS["deepseek"], {"budget_chars": 400}), \
             mock.patch.object(semantic, "_chat", side_effect=fake_chat), \
             mock.patch.object(semantic.analyze, "energy_curve", return_value=(curve, -25.0)):
            scenes = semantic.find_highlight_scenes(
                segments, Path("dummy.mp4"), duration,
                opts={"picker": "deepseek", "highlight_target_min": 3,
                      "highlight_use_dynamics": True, "llm_context": ctx},
            )

        self.assertGreaterEqual(len(scenes), 1)
        self.assertEqual([s["start"] for s in scenes],
                         sorted(s["start"] for s in scenes))
        # Транскрипт разбит на несколько чанков, контекст попал в каждый промпт.
        self.assertGreater(len(prompts), 1)
        self.assertTrue(all(ctx in prompt for prompt in prompts))
        # Динамика применилась: score вырос относительно базового 0.7.
        self.assertGreater(max(s["score"] for s in scenes), 0.7)


if __name__ == "__main__":
    unittest.main()
