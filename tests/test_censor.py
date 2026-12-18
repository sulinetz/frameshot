"""Тесты авто-цензуры и запикивания мата / стоп-слов (censor.py + render.py)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from vertcut import censor, composition, pipeline, render, utils


def test_censor_matches_default_and_custom_words_and_merges_spans():
    words = [
        {"word": "Привет,", "start": 10.0, "end": 10.3},
        {"word": "блядь!", "start": 10.4, "end": 10.7},
        {"word": "смерть", "start": 10.72, "end": 11.1},
        {"word": "просто", "start": 11.5, "end": 11.8},
        {"word": "казино", "start": 12.0, "end": 12.4},
    ]
    masked, spans = censor.apply_censor(words, custom_words="казино, ставки", clip_start=10.0)
    assert masked[0]["word"] == "Привет,"
    assert masked[1]["word"] == "б***!"
    assert masked[2]["word"] == "с***"
    assert masked[3]["word"] == "просто"
    assert masked[4]["word"] == "к***"
    # Соседние слова 10.4..10.7 и 10.72..11.1 сливаются в один интервал
    assert len(spans) == 2
    assert spans[0][0] < 0.4 and spans[0][1] > 1.1
    assert "between(t," in censor.censor_enable_expr(spans)


def test_censor_registered_in_spec_and_pipeline():
    assert "censor_enabled" in composition.SPEC
    assert "censor_mode" in composition.SPEC
    assert "censor_words" in composition.SPEC
    assert pipeline.DEFAULT_OPTIONS["censor_enabled"] is False
    assert pipeline.DEFAULT_OPTIONS["censor_mode"] == "beep"
    assert "censor_enabled" in pipeline.CLIP_SETTING_KEYS
    assert pipeline.normalize_options({"censor_mode": "mute"})["censor_mode"] == "mute"
    assert pipeline.normalize_options({"censor_mode": "invalid"})["censor_mode"] == "beep"


def test_render_clip_with_censor_beep_and_mute(tmp_path: Path):
    ffmpeg_bin = utils.ffmpeg()
    if not Path(ffmpeg_bin).exists() and not shutil.which(ffmpeg_bin):
        pytest.skip("ffmpeg not found")

    src = tmp_path / "src.mp4"
    proc = subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
            "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(src),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not src.exists():
        pytest.skip("ffmpeg synthetic source failed")

    for mode in ("beep", "mute"):
        out_mp4 = tmp_path / f"censored_{mode}.mp4"
        render.render_clip(
            src, 0.0, 1.8, out_mp4,
            aspect="9:16", mode="crop",
            censor_spans=[(0.4, 0.9)],
            censor_mode=mode,
            crf=28, preset="ultrafast",
        )
        assert out_mp4.exists() and out_mp4.stat().st_size > 1024
