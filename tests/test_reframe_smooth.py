"""Тесты сглаживания траектории трекинга лица (crop_smooth)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vertcut import composition, main, pipeline, reframe, render, timeline, utils


def test_smooth_trajectory_off_returns_exact_copy():
    pts = [100.0, 105.5, 98.2, 450.0, 120.0]
    out = reframe.smooth_trajectory(pts, frame_w=1920, mode="off")
    assert out == pts
    assert out is not pts


def test_smooth_trajectory_edge_cases():
    assert reframe.smooth_trajectory([], frame_w=1920, mode="normal") == []
    assert reframe.smooth_trajectory([500.0], frame_w=1920, mode="normal", min_val=0.0, max_val=400.0) == [400.0]
    assert reframe.smooth_trajectory([10.0, 20.0], frame_w=0, mode="normal", min_val=0.0, max_val=15.0) == [10.0, 15.0]
    assert reframe.smooth_trajectory([10.0, 20.0], frame_w=-100, mode="strong") == [10.0, 20.0]


def test_smooth_trajectory_deadzone_suppresses_jitter():
    # frame_w = 1000 => normal deadzone = 30, strong deadzone = 50
    pts = [500.0, 512.0, 488.0, 520.0, 495.0, 505.0]
    assert reframe.smooth_trajectory(pts, frame_w=1000, mode="normal") == [500.0] * len(pts)

    pts_strong = [500.0, 540.0, 460.0, 535.0, 470.0]
    assert reframe.smooth_trajectory(pts_strong, frame_w=1000, mode="strong") == [500.0] * len(pts_strong)


def test_smooth_trajectory_smooths_motion_and_clamps():
    # Плавное движение с небольшим шумом + попытка выйти за границы [50, 800]
    pts = [60.0, 120.0, 110.0, 240.0, 220.0, 400.0, 620.0, 850.0]
    out = reframe.smooth_trajectory(pts, frame_w=1000, mode="normal", min_val=50.0, max_val=800.0)
    assert len(out) == len(pts)
    assert all(50.0 <= v <= 800.0 for v in out)
    # Средний шаг сглаженной траектории меньше, чем у исходной
    raw_steps = sum(abs(b - a) for a, b in zip(pts, pts[1:]))
    smooth_steps = sum(abs(b - a) for a, b in zip(out, out[1:]))
    assert smooth_steps < raw_steps


def test_smooth_trajectory_scene_snap_breaks_smoothing():
    # frame_w = 1000 => snap_thresh = 350. Скачок 200 -> 700 (500 > 350) должен разорвать сглаживание
    pts = [200.0, 205.0, 202.0, 700.0, 705.0, 702.0]
    out = reframe.smooth_trajectory(pts, frame_w=1000, mode="strong")
    assert out[:3] == [200.0, 200.0, 200.0]
    assert out[3:] == [700.0, 700.0, 700.0]


def test_crop_smooth_registered_in_schema_and_pipeline():
    spec = composition.SPEC["crop_smooth"]
    assert spec.kind == "choice"
    assert spec.default == "off"
    assert tuple(spec.choices) == ("off", "normal", "strong")

    assert pipeline.DEFAULT_OPTIONS["crop_smooth"] == "off"
    assert "crop_smooth" in pipeline.CLIP_SETTING_KEYS
    assert pipeline.normalize_options({})["crop_smooth"] == "off"
    assert pipeline.normalize_options({"crop_smooth": "strong"})["crop_smooth"] == "strong"
    assert pipeline.normalize_options({"crop_smooth": "invalid"})["crop_smooth"] == "off"

    client = TestClient(main.app)
    resp = client.get("/api/composition/schema")
    assert resp.status_code == 200
    items = {item["key"]: item for item in resp.json()["settings"]}
    assert "crop_smooth" in items
    assert items["crop_smooth"]["choices"] == ["off", "normal", "strong"]
    assert items["crop_smooth"]["default"] == "off"


def test_render_clip_with_crop_smooth_off_and_normal(tmp_path: Path):
    import shutil
    ffmpeg_bin = utils.ffmpeg()
    if not Path(ffmpeg_bin).exists() and not shutil.which(ffmpeg_bin):
        pytest.skip("ffmpeg not found")

    src = tmp_path / "src.mp4"
    cmd = [
        ffmpeg_bin, "-y",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
        "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(src),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not src.exists():
        pytest.skip(f"ffmpeg synthetic source failed: {proc.stderr[-300:]}")

    raw_x = [40.0, 48.0, 44.0, 320.0, 325.0]
    times = [0.0, 0.5, 1.0, 1.5, 2.0]
    for mode in ("off", "normal"):
        xs = reframe.smooth_trajectory(raw_x, frame_w=640, mode=mode, min_val=0.0, max_val=438.0)
        crop_path = {
            "times": times,
            "x": [round(v, 1) for v in xs],
            "y": [0.0] * len(times),
            "crop_w": 202,
            "crop_h": 360,
            "source": [640, 360],
        }
        remapped = timeline.remap_crop_path(crop_path, [(0.0, 1.8)], speed=1.0)
        out_mp4 = tmp_path / f"out_{mode}.mp4"
        render.render_clip(
            src, 0.0, 1.8, out_mp4,
            aspect="9:16", mode="auto", crop_path=remapped,
            crf=28, preset="ultrafast",
        )
        assert out_mp4.exists() and out_mp4.stat().st_size > 1024
