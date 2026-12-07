"""Склейки: слова-паразиты, смены сцен и общий план монтажа."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vertcut import pipeline, render, timeline


def words(*items):
    return [{"word": text, "start": a, "end": b} for text, a, b in items]


class FillerSpansTest(unittest.TestCase):
    def test_hesitation_is_always_cut(self):
        spans = timeline.filler_spans(words(("ээ", 0.0, 0.4), ("да", 0.5, 0.9)), 0.0, 2.0)
        self.assertEqual(len(spans), 1)
        self.assertAlmostEqual(spans[0][0], 0.0, places=2)
        self.assertGreaterEqual(spans[0][1], 0.4)

    def test_meaningful_filler_kept_inside_phrase(self):
        # «ну» без паузы вокруг — часть фразы, трогать нельзя
        spans = timeline.filler_spans(
            words(("это", 0.0, 0.4), ("ну", 0.5, 0.7), ("давай", 0.75, 1.2)),
            0.0, 2.0)
        self.assertEqual(spans, [])

    def test_meaningful_filler_cut_next_to_pause(self):
        spans = timeline.filler_spans(
            words(("это", 0.0, 0.4), ("ну", 1.0, 1.2), ("важно", 2.0, 2.5)), 0.0, 3.0)
        self.assertEqual(len(spans), 1)
        self.assertAlmostEqual(spans[0][0], 0.98, places=2)

    def test_aggressive_mode_cuts_inside_phrase(self):
        sample = words(("это", 0.0, 0.4), ("ну", 0.5, 0.7), ("давай", 0.75, 1.2))
        safe = timeline.filler_spans(sample, 0.0, 2.0)
        all_cuts = timeline.filler_spans(sample, 0.0, 2.0, mode="all")
        self.assertEqual(safe, [])
        self.assertEqual(len(all_cuts), 1)

    def test_phrase_is_cut_as_one_span(self):
        spans = timeline.filler_spans(
            words(("это", 0.0, 0.4), ("как", 1.0, 1.3), ("бы", 1.3, 1.5),
                  ("важно", 2.0, 2.5)), 0.0, 3.0)
        self.assertEqual(len(spans), 1)
        self.assertLessEqual(spans[0][0], 1.0)
        self.assertGreaterEqual(spans[0][1], 1.5)

    def test_spans_stay_inside_clip(self):
        spans = timeline.filler_spans(words(("ээ", 0.0, 0.3)), 0.0, 1.0, pad=0.5)
        self.assertGreaterEqual(spans[0][0], 0.0)
        self.assertLessEqual(spans[0][1], 1.0)


class SubtractSpansTest(unittest.TestCase):
    def test_cut_in_middle_splits_segment(self):
        self.assertEqual(
            timeline.subtract_spans([(0.0, 5.0)], [(2.0, 3.0)]),
            [(0.0, 2.0), (3.0, 5.0)])

    def test_cut_at_edge_shortens_segment(self):
        self.assertEqual(timeline.subtract_spans([(0.0, 5.0)], [(-1.0, 1.0)]),
                         [(1.0, 5.0)])
        self.assertEqual(timeline.subtract_spans([(0.0, 5.0)], [(4.0, 9.0)]),
                         [(0.0, 4.0)])

    def test_tiny_remnant_is_dropped(self):
        self.assertEqual(timeline.subtract_spans([(0.0, 5.0)], [(0.0, 4.95)]),
                         [])


class SnapToScenesTest(unittest.TestCase):
    def test_cut_moves_to_scene_inside_pause(self):
        segs, snaps = timeline.snap_to_scenes([(0.0, 2.0), (4.0, 6.0)], [3.0])
        self.assertEqual(snaps, 1)
        self.assertEqual(segs, [(0.0, 3.0), (3.0, 6.0)])

    def test_scene_at_the_edge_is_ignored(self):
        segs, snaps = timeline.snap_to_scenes([(0.0, 2.0), (4.0, 6.0)], [2.01])
        self.assertEqual(snaps, 0)
        self.assertEqual(segs, [(0.0, 2.0), (4.0, 6.0)])

    def test_scene_outside_pause_is_ignored(self):
        _segs, snaps = timeline.snap_to_scenes([(0.0, 2.0), (4.0, 6.0)], [1.0, 5.0])
        self.assertEqual(snaps, 0)

    def test_single_segment_is_untouched(self):
        segs, snaps = timeline.snap_to_scenes([(0.0, 6.0)], [3.0])
        self.assertEqual((segs, snaps), ([(0.0, 6.0)], 0))


class BuildPlanTest(unittest.TestCase):
    def test_fillers_shorten_and_remap_words(self):
        plan = timeline.build_plan(
            words(("привет", 0.0, 1.0), ("ээ", 1.2, 1.5), ("как", 1.7, 1.9),
                  ("дела", 1.9, 2.6), ("пока", 5.0, 6.0)),
            0.0, 6.0, fillers=True)
        self.assertTrue(plan["cut"])
        self.assertGreater(plan["removed_fillers"], 0.0)
        self.assertLess(plan["duration"], 6.0)
        self.assertNotIn("ээ", [item.get("word") for item in plan["words"]])
        for item in plan["words"]:
            self.assertGreaterEqual(item["start"], 0.0)
            self.assertLessEqual(item["end"], plan["duration"] + 0.2)

    def test_filler_only_without_pauses_still_cuts(self):
        plan = timeline.build_plan(
            words(("привет", 0.0, 1.0), ("ээ", 1.1, 1.4), ("мир", 1.5, 2.0)),
            0.0, 2.0, pauses=False, fillers=True)
        self.assertTrue(plan["cut"])
        self.assertLess(plan["duration"], 2.0)

    def test_too_many_fillers_are_ignored(self):
        plan = timeline.build_plan(
            words(("ээ", 0.0, 0.5), ("ээ", 0.6, 1.1), ("ээ", 1.2, 1.7)),
            0.0, 2.0, pauses=False, fillers=True)
        self.assertFalse(plan["cut"])
        self.assertEqual(plan["duration"], 2.0)

    def test_scene_snap_moves_cut_and_keeps_words(self):
        plan = timeline.build_plan(
            words(("раз", 0.0, 1.0), ("два", 3.0, 4.0), ("три", 7.0, 8.0)),
            0.0, 8.0, scene_times=[5.5])
        self.assertTrue(plan["cut"])
        self.assertEqual(plan["scene_snaps"], 1)
        boundaries = [b for _a, b in plan["segments"][:-1]]
        self.assertIn(5.5, boundaries)
        for item in plan["words"]:
            self.assertLessEqual(item["end"], plan["duration"] + 0.2)

    def test_plan_wrapper_keeps_old_keys(self):
        plan = timeline.plan(words(("a", 0.0, 1.0), ("b", 3.0, 4.0)), 0.0, 4.0)
        for key in ("segments", "words", "duration", "cut"):
            self.assertIn(key, plan)


class ClipTimelineSceneTest(unittest.TestCase):
    def _clip(self):
        return {
            "start": 0.0, "end": 8.0,
            "words": words(("раз", 0.0, 1.0), ("два", 3.0, 4.0),
                           ("три", 7.0, 8.0)),
        }

    def test_scene_times_shift_cut_boundary(self):
        settings = {"jump_cuts": True, "scene_cuts": True, "speed": 1.0}
        plain = pipeline.clip_timeline(self._clip(), settings)
        snapped = pipeline.clip_timeline(self._clip(), settings, [5.5])
        self.assertNotEqual(plain["segments"], snapped["segments"])
        self.assertIn(5.5, [b for _a, b in snapped["segments"][:-1]])

    def test_scene_times_ignored_without_jump_cuts(self):
        settings = {"jump_cuts": False, "filler_cuts": True, "scene_cuts": True}
        plain = pipeline.clip_timeline(self._clip(), settings)
        snapped = pipeline.clip_timeline(self._clip(), settings, [5.5])
        self.assertEqual(plain["segments"], snapped["segments"])

    def test_scene_times_for_clip_computes_when_cache_missing(self):
        clip = self._clip()
        clip.update({"id": "c1", "project_id": "p1",
                     "settings": {"jump_cuts": True, "scene_cuts": True}})
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(pipeline.db, "get_project",
                                   return_value={"id": "p1", "source": "src.mp4"}), \
                 mock.patch.object(pipeline, "PROJECTS_DIR", Path(tmp)), \
                 mock.patch.object(pipeline.render, "detect_scenes",
                                   return_value=[5.5]) as detect:
                scenes = pipeline.scene_times_for_clip(clip)
            self.assertEqual(scenes, [5.5])
            detect.assert_called_once()

    def test_scene_times_for_clip_skips_live_and_disabled(self):
        base = {"id": "c1", "project_id": "p1", "start": 0.0, "end": 8.0}
        live_clip = {**base, "settings": {"jump_cuts": True, "scene_cuts": True}}
        off_clip = {**base, "settings": {"jump_cuts": True, "scene_cuts": False}}
        with mock.patch.object(pipeline.db, "get_project",
                               return_value={"id": "p1", "source": None}):
            self.assertIsNone(pipeline.scene_times_for_clip(live_clip))
        with mock.patch.object(pipeline.db, "get_project",
                               return_value={"id": "p1", "source": "src.mp4"}):
            self.assertIsNone(pipeline.scene_times_for_clip(off_clip))


class SceneSettingsTest(unittest.TestCase):
    def test_defaults_are_off(self):
        opts = pipeline.normalize_options({})
        self.assertIs(opts["filler_cuts"], False)
        self.assertIs(opts["scene_cuts"], False)

    def test_bools_accept_strings(self):
        opts = pipeline.normalize_options({"filler_cuts": "true", "scene_cuts": 1})
        self.assertIs(opts["filler_cuts"], True)
        self.assertIs(opts["scene_cuts"], True)

    def test_keys_reach_clip_settings(self):
        for key in ("filler_cuts", "scene_cuts"):
            self.assertIn(key, pipeline.CLIP_SETTING_KEYS)
            self.assertIn(key, pipeline._clip_settings(pipeline.normalize_options({})))


class SceneDetectTest(unittest.TestCase):
    def test_parses_showinfo_times_into_source_scale(self):
        proc = mock.Mock(returncode=0, stdout="",
                         stderr="[Parsed_showinfo_1] n:1 pts:100 pts_time:1.500\n"
                                "[Parsed_showinfo_1] n:2 pts:200 pts_time:4.250\n")
        with mock.patch.object(render.subprocess, "run", return_value=proc) as run:
            times = render.detect_scenes(Path("src.mp4"), 100.0, 10.0)
        self.assertEqual(times, [101.5, 104.25])
        cmd = run.call_args[0][0]
        self.assertTrue(any("select=" in str(part) for part in cmd))

    def test_ffmpeg_failure_returns_empty(self):
        proc = mock.Mock(returncode=1, stdout="", stderr="boom")
        with mock.patch.object(render.subprocess, "run", return_value=proc):
            self.assertEqual(render.detect_scenes(Path("src.mp4"), 0.0, 10.0), [])

    def test_short_span_skips_ffmpeg(self):
        with mock.patch.object(render.subprocess, "run") as run:
            self.assertEqual(render.detect_scenes(Path("src.mp4"), 0.0, 0.2), [])
        run.assert_not_called()


class SceneCacheTest(unittest.TestCase):
    def test_cache_avoids_second_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            source = workdir / "src.mp4"
            with mock.patch.object(pipeline.render, "detect_scenes",
                                   return_value=[1.0, 2.5]) as detect:
                first = pipeline.scene_times_for_span(source, workdir, 0.0, 10.0)
                second = pipeline.scene_times_for_span(source, workdir, 0.0, 10.0)
            self.assertEqual(first, [1.0, 2.5])
            self.assertEqual(second, [1.0, 2.5])
            self.assertEqual(detect.call_count, 1)
            self.assertTrue((workdir / "scenes.json").exists())

    def test_refresh_recomputes(self):
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            source = workdir / "src.mp4"
            with mock.patch.object(pipeline.render, "detect_scenes",
                                   side_effect=[[1.0], [2.0]]) as detect:
                pipeline.scene_times_for_span(source, workdir, 0.0, 10.0)
                again = pipeline.scene_times_for_span(source, workdir, 0.0, 10.0,
                                                      refresh=True)
            self.assertEqual(again, [2.0])
            self.assertEqual(detect.call_count, 2)

    def test_broken_cache_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            (workdir / "scenes.json").write_text("{not json", encoding="utf-8")
            with mock.patch.object(pipeline.render, "detect_scenes",
                                   return_value=[3.0]):
                times = pipeline.scene_times_for_span(workdir / "src.mp4", workdir,
                                                      0.0, 10.0)
            self.assertEqual(times, [3.0])
            data = json.loads((workdir / "scenes.json").read_text(encoding="utf-8"))
            self.assertEqual(data["src.mp4:0.000-10.000"], [3.0])


if __name__ == "__main__":
    unittest.main()
