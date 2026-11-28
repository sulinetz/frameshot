"""Тесты расширения: RedGIFs/action-режим, heatmap, автообрезка полей, экспорт и ручной ROI."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from vertcut import analyze, composition, downloader, pipeline, render, utils
from vertcut.config import ffmpeg


class CompositionAndParityTest(unittest.TestCase):
    def test_short_durations_down_to_3s(self):
        opts = pipeline.normalize_options({"min_dur": 5, "max_dur": 12, "target_dur": 8})
        self.assertEqual(opts["min_dur"], 5)
        self.assertEqual(opts["max_dur"], 12)
        self.assertEqual(opts["target_dur"], 8)

        clamped = pipeline.normalize_options({"min_dur": 1, "max_dur": 2, "target_dur": 1})
        self.assertEqual(clamped["min_dur"], 3)
        self.assertGreaterEqual(clamped["max_dur"], 6)

    def test_new_settings_in_composition_pipeline_and_clip_settings(self):
        defaults = pipeline.normalize_options({})
        self.assertIs(defaults["auto_trim_bars"], False)
        self.assertEqual(defaults["facecam_rect"], "")
        self.assertEqual(defaults["content_rect"], "")

        for key in ("auto_trim_bars", "facecam_rect", "content_rect"):
            self.assertIn(key, composition.EDITABLE)
            self.assertIn(key, pipeline.CLIP_SETTING_KEYS)

    def test_norm_rect_helpers(self):
        self.assertEqual(composition.normalize_norm_rect("0.1, 0.2, 0.3, 0.4"), "0.1000,0.2000,0.3000,0.4000")
        self.assertEqual(composition.normalize_norm_rect("bad"), "")
        self.assertEqual(composition.normalize_norm_rect("0.1,0.2,0.0,0.4"), "")
        px = composition.rect_to_pixels("0.5,0.25,0.5,0.5", 1280, 720)
        self.assertEqual(px, {"x": 640, "y": 180, "w": 640, "h": 360})

    def test_select_action_accepted(self):
        self.assertEqual(pipeline.normalize_options({"select": "action"})["select"], "action")


class HeatmapAndActionTest(unittest.TestCase):
    def test_compact_heatmap(self):
        raw = [{"start_time": i * 2.0, "end_time": (i + 1) * 2.0, "value": i / 10.0} for i in range(200)]
        compact = downloader._compact_heatmap(raw, limit=80)
        self.assertEqual(len(compact), 80)
        self.assertTrue(all(0.0 <= pt["v"] <= 1.0 for pt in compact))

    def test_heatmap_boosts_window_score(self):
        sents = [{
            "start": 10.0,
            "end": 28.0,
            "text": "Тестовое предложение с достаточным количеством слов для оценки окна.",
            "words": [
                {"word": w, "start": 10.0 + i * 1.2, "end": 10.8 + i * 1.2}
                for i, w in enumerate(["Тестовое", "предложение", "с", "достаточным",
                                       "количеством", "слов", "для", "оценки", "окна."])
            ],
        }]
        base_score, _ = analyze._score_window(sents, 120.0, [], -30.0, 0.25)
        hot_map = [{"start": 8.0, "end": 30.0, "value": 0.9}]
        hot_score, parts = analyze._score_window(sents, 120.0, [], -30.0, 0.25, heatmap=hot_map)
        self.assertGreater(hot_score, base_score)
        self.assertGreater(parts.get("heatmap", 0), 0.5)

    def test_find_action_segments_real_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "action.mp4"
            # Первые 6с статичны, затем 4с быстрой цветной вспышки, затем ещё 4с тишины.
            subprocess.run([
                ffmpeg(), "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=320x180:r=15:d=6",
                "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:d=5",
                "-f", "lavfi", "-i", "color=c=black:s=320x180:r=15:d=5",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=6",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=5",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=5",
                "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a][4:a][5:a]concat=n=3:v=0:a=1[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                str(src),
            ], check=True)
            info = utils.probe(src)
            found = analyze.find_action_segments(
                src, info["duration"], count=1, min_dur=3, max_dur=8, target_dur=5,
            )
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]["tag"], "action")
            # Найденный сегмент должен перекрывать активную зону 6..11с.
            self.assertGreater(min(found[0]["end"], 11.0) - max(found[0]["start"], 6.0), 1.5)


class RenderBarsRoiExportTest(unittest.TestCase):
    def test_detect_black_bars_letterbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "letterbox.mp4"
            subprocess.run([
                ffmpeg(), "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc=size=640x240:rate=15:d=2",
                "-vf", "pad=640:480:0:120:black",
                "-c:v", "libx264", "-preset", "ultrafast", str(src),
            ], check=True)
            box = render.detect_black_bars(src, 0.0, 2.0)
            self.assertIsNotNone(box)
            self.assertLessEqual(box["h"], 270)
            self.assertGreaterEqual(box["w"], 600)

    def test_export_clip_webm_gif_and_loop_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "clip.mp4"
            subprocess.run([
                ffmpeg(), "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc=size=320x568:rate=24:d=3",
                "-f", "lavfi", "-i", "sine=frequency=500:sample_rate=44100:duration=3",
                "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(src),
            ], check=True)
            out_loop = render.export_clip(src, tdir / "loop.mp4", fmt="mp4", loop_crossfade=0.35, mute=True)
            self.assertTrue(out_loop.exists())
            loop_info = utils.probe(out_loop)
            self.assertFalse(loop_info.get("has_audio"))
            self.assertGreater(loop_info.get("duration", 0), 1.5)

            out_gif = render.export_clip(src, tdir / "clip.gif", fmt="gif", loop_crossfade=0.35)
            self.assertTrue(out_gif.exists())
            self.assertGreater(out_gif.stat().st_size, 5000)

            out_webm = render.export_clip(src, tdir / "clip.webm", fmt="webm", mute=True)
            self.assertTrue(out_webm.exists())
            self.assertGreater(out_webm.stat().st_size, 5000)

    def test_stream_chain_uses_content_rect_without_moving_facecam(self):
        facecam = {"x": 20, "y": 20, "w": 200, "h": 150, "share": 1.0, "source": [1920, 1080]}
        content_rect = {"x": 500, "y": 100, "w": 1200, "h": 800}
        chain = render._stream_chain(1080, 1920, None, facecam, "band", "universal",
                                     content_rect=content_rect)
        self.assertIn("[0:v]crop=200:150:20:20", chain)
        self.assertIn("[0:v]crop=1200:800:500:100", chain)


if __name__ == "__main__":
    unittest.main()
