"""Подкаст-раскладка и диаризация по двум аудиодорожкам."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vertcut import composition, pipeline, render, speakers, subtitles, timeline


class RmsTest(unittest.TestCase):
    def test_silence_hits_floor(self):
        pcm = b"\x00\x00" * 800
        levels = speakers.rms_levels(pcm, rate=8000, window=0.1)
        self.assertEqual(len(levels), 1)
        self.assertLessEqual(levels[0], -89.0)

    def test_loud_signal_is_above_silence(self):
        import array

        samples = array.array("h", [20000] * 800)
        levels = speakers.rms_levels(samples.tobytes(), rate=8000, window=0.1)
        self.assertGreater(levels[0], -12.0)


class TurnsTest(unittest.TestCase):
    def test_alternating_speakers(self):
        a = [-20.0] * 5 + [-60.0] * 5
        b = [-60.0] * 5 + [-20.0] * 5
        turns = speakers.turns_from_levels(a, b, window=0.2)
        self.assertEqual([who for _, _, who in turns], ["A", "B"])
        self.assertAlmostEqual(turns[0][0], 0.0)
        self.assertAlmostEqual(turns[1][0], 1.0)

    def test_silence_ends_turn_after_gap(self):
        a = [-20.0] * 5 + [-90.0] * 10 + [-20.0] * 5
        b = [-90.0] * 20
        turns = speakers.turns_from_levels(a, b, window=0.2)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0][2], "A")
        self.assertEqual(turns[1][2], "A")

    def test_short_blip_is_ignored(self):
        a = [-90.0] * 3 + [-20.0] + [-90.0] * 20
        b = [-90.0] * 24
        self.assertEqual(speakers.turns_from_levels(a, b, window=0.2), [])

    def test_label_words_by_middle(self):
        words = [{"word": "a", "start": 0.0, "end": 0.4},
                 {"word": "b", "start": 1.0, "end": 1.4},
                 {"word": "c", "start": 2.0, "end": 2.4}]
        turns = [(0.0, 0.8, "A"), (0.8, 1.8, "B"), (1.8, 3.0, "A")]
        labeled = speakers.label_words(words, turns)
        self.assertEqual([w.get("speaker") for w in labeled], ["A", "B", "A"])
        self.assertNotIn("speaker", words[0])

    def test_remap_turns_splits_and_merges(self):
        turns = [(0.0, 5.0, "A")]
        segments = [(0.0, 2.0), (3.0, 5.0)]
        mapped = timeline.remap_turns(turns, segments)
        # Части одной реплики после склейки сливаются обратно.
        self.assertEqual(mapped, [(0.0, 4.0, "A")])

    def test_has_two_tracks(self):
        self.assertFalse(speakers.has_two_tracks({}))
        self.assertFalse(speakers.has_two_tracks({"audio_streams": [{"index": 0}]}))
        self.assertTrue(speakers.has_two_tracks({"audio_streams": [{}, {}]}))


class PodcastChainTest(unittest.TestCase):
    def test_chain_stacks_halves(self):
        chain = render._podcast_chain(1080, 1920, 0.5)
        text = ";".join(chain)
        self.assertIn("split=2", text)
        self.assertIn("crop=iw/2:ih:0:0", text)
        self.assertIn("crop=iw/2:ih:iw/2:0", text)
        self.assertIn("vstack=inputs=2", text)

    def test_swap_changes_order(self):
        chain = ";".join(render._podcast_chain(1080, 1920, 0.5, swap=True))
        self.assertIn("[pleft]crop=iw/2:ih:iw/2:0", chain)
        self.assertIn("[pright]crop=iw/2:ih:0:0", chain)

    def test_focus_dims_other_speaker(self):
        turns = [(0.0, 1.0, "A"), (1.0, 2.0, "B")]
        chain = ";".join(render._podcast_chain(1080, 1920, 0.5, turns=turns, focus=True))
        self.assertIn("enable='between(t,1.000,2.000)'", chain)

    def test_layout_registry(self):
        self.assertEqual(set(render.PODCAST_LAYOUTS), {"podcast"})


class FakeProc:
    def __init__(self, cmd, fail=False, **_kwargs):
        self.cmd = cmd
        self.returncode = 1 if fail else 0
        self.stdout = iter(["out_time_us=1000000\n"])
        self.stderr = iter([])
        if not fail:
            target = Path(cmd[-1])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"x" * 20000)

    def wait(self):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = -1


def _probe(_path):
    return {"width": 1920, "height": 1080, "duration": 60.0, "fps": 30.0,
            "has_audio": True, "height_ok": True,
            "audio_streams": [{"index": 0}, {"index": 1}]}


class PodcastRenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "src.mp4"
        self.src.write_bytes(b"x" * 100)
        self.out = self.dir / "out.mp4"

    def tearDown(self):
        self.tmp.cleanup()

    def _render(self, **kwargs):
        made = []

        def fake(cmd, **kw):
            proc = FakeProc(cmd, **kw)
            made.append(proc.cmd)
            return proc

        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "_measure_loudness", lambda *a, **k: None), \
             mock.patch.object(render, "hw_decode", lambda: None), \
             mock.patch.object(render, "hw_encoder", lambda: None), \
             mock.patch.object(render, "subprocess") as sub:
            sub.Popen.side_effect = fake
            sub.PIPE = -1
            render.render_clip(self.src, 0.0, 10.0, self.out, **kwargs)
        return made[0]

    def test_podcast_forces_vertical(self):
        cmd = self._render(layout="podcast")
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("vstack=inputs=2", graph)
        self.assertIn("scale=1080:", graph)
        self.assertIn("crop=iw/2:ih", graph)

    def test_podcast_swap_passes_through(self):
        cmd = self._render(layout="podcast", podcast_swap=True)
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("[pleft]crop=iw/2:ih:iw/2:0", graph)


class PodcastSettingsTest(unittest.TestCase):
    def test_normalize_defaults(self):
        opts = pipeline.normalize_options({})
        self.assertEqual(opts["podcast_ratio"], 0.5)
        self.assertFalse(opts["podcast_swap"])
        self.assertFalse(opts["speaker_focus"])
        self.assertFalse(opts["speaker_labels"])

    def test_ratio_clamped(self):
        self.assertEqual(pipeline.normalize_options({"podcast_ratio": 0.1})["podcast_ratio"], 0.3)
        self.assertEqual(pipeline.normalize_options({"podcast_ratio": 0.9})["podcast_ratio"], 0.7)

    def test_layout_accepts_podcast(self):
        self.assertEqual(pipeline.normalize_options({"layout": "podcast"})["layout"], "podcast")

    def test_spec_has_podcast_keys(self):
        for key in ("podcast_ratio", "podcast_swap", "speaker_focus", "speaker_labels"):
            self.assertIn(key, composition.SPEC)
            self.assertIn(key, pipeline.CLIP_SETTING_KEYS)
        self.assertIn("podcast", composition.SPEC["layout"].choices)

    def test_bools_from_strings(self):
        opts = pipeline.normalize_options({"podcast_swap": "true", "speaker_focus": "1",
                                           "speaker_labels": "yes"})
        self.assertTrue(opts["podcast_swap"])
        self.assertTrue(opts["speaker_focus"])
        self.assertTrue(opts["speaker_labels"])


class SpeakerSubtitleTest(unittest.TestCase):
    words = [
        {"word": "привет", "start": 0.0, "end": 0.4, "speaker": "A"},
        {"word": "как", "start": 0.4, "end": 0.6, "speaker": "A"},
        {"word": "дела", "start": 0.6, "end": 0.9, "speaker": "B"},
        {"word": "хорошо", "start": 0.9, "end": 1.3, "speaker": "B"},
    ]

    def test_cues_split_on_speaker_change(self):
        cues = subtitles._cues(self.words, split_speakers=True)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0][0]["speaker"], "A")
        self.assertEqual(cues[1][0]["speaker"], "B")

    def test_cues_ignore_speaker_without_flag(self):
        cues = subtitles._cues(self.words)
        self.assertEqual(len(cues), 1)

    def test_ass_contains_labels(self):
        ass = subtitles.build_ass(self.words, 0.0, 2.0, show_hook=False,
                                  speaker_labels=True)
        self.assertIn("A: ", ass)
        self.assertIn("B: ", ass)
        self.assertIn("ПРИВЕТ", ass)

    def test_ass_without_labels_has_no_prefix(self):
        ass = subtitles.build_ass(self.words, 0.0, 2.0, show_hook=False)
        self.assertNotIn("A: ", ass)


if __name__ == "__main__":
    unittest.main()
