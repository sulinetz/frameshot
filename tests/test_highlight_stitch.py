"""Склейка хайлайта: прогресс, отмена, faststart и жёсткая склейка без перекодирования."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vertcut import render
from vertcut.errors import Cancelled


def _probe(_path):
    return {"duration": 10.0, "width": 1920, "height": 1080, "fps": 24.0,
            "has_audio": True}


class FakeProc:
    def __init__(self, cmd, returncode=0):
        self.cmd = cmd
        self.returncode = returncode
        self.stderr = ""

    def wait(self):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = -1


class StitchCrossfadeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.parts = []
        for i in range(3):
            part = self.dir / f"part{i}.mp4"
            part.write_bytes(b"x" * 20000)
            self.parts.append(part)
        self.out = self.dir / "highlight.mp4"

    def tearDown(self):
        self._tmp.cleanup()

    def _fake_run(self, fail_first=False):
        calls = []
        state = {"n": 0}

        def fake(cmd, duration, on_progress=None, is_cancelled=None, **_kw):
            calls.append(cmd)
            state["n"] += 1
            if on_progress:
                on_progress(0.0)
                on_progress(0.5)
                on_progress(1.0)
            if fail_first and state["n"] == 1:
                return {"returncode": 1, "tail": "boom", "killed": "", "cancelled": False}
            Path(cmd[-1]).write_bytes(b"x" * 20000)
            return {"returncode": 0, "tail": "", "killed": "", "cancelled": False}

        return fake, calls

    def test_progress_pipe_and_faststart(self):
        fake, calls = self._fake_run()
        progress = []
        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "_run_ffmpeg", side_effect=fake):
            render._stitch_crossfade_batch(
                self.parts, self.out, 0.35, encoder="h264_nvenc",
                on_progress=progress.append,
            )
        cmd = calls[0]
        self.assertIn("-progress", cmd)
        self.assertEqual(cmd[cmd.index("-progress") + 1], "pipe:1")
        self.assertIn("+faststart", cmd)
        self.assertTrue(self.out.exists())
        self.assertEqual(progress, [0.0, 0.5, 1.0])

    def test_faststart_disabled_for_intermediate_batch(self):
        fake, calls = self._fake_run()
        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "_run_ffmpeg", side_effect=fake):
            render._stitch_crossfade_batch(
                self.parts, self.out, 0.35, encoder="h264_nvenc", faststart=False,
            )
        cmd = calls[0]
        self.assertNotIn("+faststart", cmd)
        self.assertNotIn("-movflags", cmd)

    def test_cancel_raises(self):
        def fake(cmd, duration, on_progress=None, is_cancelled=None, **_kw):
            return {"returncode": -1, "tail": "", "killed": "отменено", "cancelled": True}

        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "_run_ffmpeg", side_effect=fake):
            with self.assertRaises(Cancelled):
                render._stitch_crossfade_batch(
                    self.parts, self.out, 0.35, encoder="h264_nvenc",
                )

    def test_encoder_failure_falls_back_to_libx264(self):
        fake, calls = self._fake_run(fail_first=True)
        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "_run_ffmpeg", side_effect=fake):
            render._stitch_crossfade_batch(
                self.parts, self.out, 0.35, encoder="h264_nvenc",
            )
        self.assertEqual(len(calls), 2)
        self.assertIn("h264_nvenc", calls[0])
        self.assertIn("libx264", calls[1])


class HighlightHardCutTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.workdir = self.dir / "work"
        self.workdir.mkdir()
        self.source = self.dir / "src.mp4"
        self.source.write_bytes(b"x" * 100)
        self.out = self.workdir / "highlight.mp4"
        parts_dir = self.workdir / "hl_parts"
        parts_dir.mkdir()
        for cid in ("a", "b"):
            (parts_dir / f"{cid}_raw.mp4").write_bytes(b"x" * 20000)
        self.scenes = [
            {"id": "a", "start": 0.0, "end": 10.0},
            {"id": "b", "start": 20.0, "end": 30.0},
        ]

    def tearDown(self):
        self._tmp.cleanup()

    def test_hard_cut_uses_concat_copy(self):
        made = []

        def fake_run(cmd, *args, **kwargs):
            made.append(cmd)
            tmp = Path(cmd[-1])
            tmp.write_bytes(b"x" * 20000)
            return FakeProc(cmd)

        with mock.patch.object(render, "probe", _probe), \
             mock.patch.object(render, "hw_encoder", lambda: "h264_nvenc"), \
             mock.patch.object(render, "run", side_effect=fake_run):
            render.render_highlight(
                self.source, self.scenes, self.out, self.workdir, crossfade=0.0,
            )
        self.assertEqual(len(made), 1)
        cmd = made[0]
        self.assertIn("concat", cmd)
        self.assertIn("copy", cmd)
        self.assertNotIn("xfade", " ".join(cmd))
        self.assertTrue(self.out.exists())


if __name__ == "__main__":
    unittest.main()
