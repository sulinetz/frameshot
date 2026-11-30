"""Tier 1 E2E Tests: Feature Coverage (5 opaque-box tests per feature x 15 features = 75 tests)."""
from __future__ import annotations

import inspect
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

import pytest

from vertcut import (
    ads,
    composition,
    config,
    db,
    live,
    main,
    pipeline,
    reframe,
    render,
    timeline,
    utils,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

PROMO_KEYS = (
    "promo_footage",
    "promo_mode",
    "promo_scale",
    "promo_pos",
    "promo_x",
    "promo_y",
    "promo_fill",
    "promo_key_color",
    "promo_timing",
    "promo_start_sec",
    "promo_duration_sec",
    "promo_period_sec",
    "promo_audio_vol",
    "promo_split_ratio",
)


def _extract_js_block(text: str, start_marker: str, next_marker: str | None = None) -> str:
    idx = text.find(start_marker)
    assert idx != -1, f"Missing JS marker: {start_marker}"
    if next_marker:
        end = text.find(next_marker, idx + len(start_marker))
        if end != -1:
            return text[idx:end]
    return text[idx:]


class FakePopen:
    def __init__(self, cmd: List[str], *, fail: bool = False):
        self.cmd = list(cmd)
        self.returncode = 1 if fail else 0
        self.stdout = iter(["out_time_us=1000000\n"])
        self.stderr = iter(["simulated ffmpeg failure\n"] if fail else [])
        if not fail:
            out_path = Path(self.cmd[-1])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"0" * 20000)

    def wait(self) -> int:
        return self.returncode

    def poll(self) -> int:
        return self.returncode

    def kill(self) -> None:
        self.returncode = -1


# ===========================================================================
# Feature 1 (1.1): _measure_loudness audio-only decode (-vn -sn -dn)
# ===========================================================================


def test_t1_1_1_01_measure_loudness_passes_vn_sn_dn_before_af(media_assets: Dict[str, Path]):
    seen_cmds: List[List[str]] = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    with mock.patch.object(render.subprocess, "run", side_effect=spy_run):
        res = render._measure_loudness(media_assets["src_mp4"], 0.0, 3.0)

    assert res is not None
    assert len(seen_cmds) == 1
    cmd = seen_cmds[0]
    af_idx = cmd.index("-af")
    for flag in ("-vn", "-sn", "-dn"):
        assert flag in cmd, f"Missing {flag} in loudness command: {cmd}"
        assert cmd.index(flag) < af_idx, f"{flag} must appear before -af"
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        assert math.isfinite(float(res[key]))


def test_t1_1_1_02_measure_loudness_real_audio_metrics_valid(media_assets: Dict[str, Path]):
    res = render._measure_loudness(media_assets["src_mp4"], 0.5, 2.5)
    assert isinstance(res, dict)
    assert -99.0 <= float(res["input_i"]) <= 0.0
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        assert math.isfinite(float(res[key]))


def test_t1_1_1_03_measure_loudness_with_explicit_audio_track(media_assets: Dict[str, Path]):
    seen_cmds: List[List[str]] = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    with mock.patch.object(render.subprocess, "run", side_effect=spy_run):
        res = render._measure_loudness(media_assets["multi_audio_mp4"], 0.0, 2.5, audio_track=1)

    assert res is not None
    cmd = seen_cmds[0]
    assert "-map" in cmd
    assert cmd[cmd.index("-map") + 1] == "0:a:1"
    for flag in ("-vn", "-sn", "-dn"):
        assert flag in cmd and cmd.index(flag) < cmd.index("-af")


def test_t1_1_1_04_measure_loudness_on_audio_only_file(media_assets: Dict[str, Path]):
    seen_cmds: List[List[str]] = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    with mock.patch.object(render.subprocess, "run", side_effect=spy_run):
        res = render._measure_loudness(media_assets["music_wav"], 0.0, 2.0)

    assert res is not None
    assert -99.0 <= float(res["input_i"]) <= 0.0
    for flag in ("-vn", "-sn", "-dn"):
        assert flag in seen_cmds[0]


def test_t1_1_1_05_measure_loudness_subslice_start_duration(media_assets: Dict[str, Path]):
    seen_cmds: List[List[str]] = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    with mock.patch.object(render.subprocess, "run", side_effect=spy_run):
        res = render._measure_loudness(media_assets["long_mp4"], 2.0, 3.0)

    assert res is not None
    cmd = seen_cmds[0]
    assert cmd[cmd.index("-ss") + 1] == "2.000"
    assert cmd[cmd.index("-t") + 1] == "3.000"
    for flag in ("-vn", "-sn", "-dn"):
        assert flag in cmd


# ===========================================================================
# Feature 2 (1.2): hw_decode() & 2-step CUDA fallback
# ===========================================================================


def test_t1_1_2_01_hw_decode_detects_cuda_and_caches(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    hw_decode_fn = getattr(render, "hw_decode")
    decode_cache = getattr(render, "_HW_DECODE_CACHE")
    decode_cache.clear()

    first = hw_decode_fn()
    assert first in ("cuda", None)
    assert "value" in decode_cache

    with mock.patch.object(render, "run", side_effect=AssertionError("should use cache")), \
         mock.patch.object(render.subprocess, "run", side_effect=AssertionError("should use cache")):
        second = hw_decode_fn()
    assert second == first


def test_t1_1_2_02_hw_decode_probe_verifies_real_3frame_h264(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    hw_decode_fn = getattr(render, "hw_decode")
    getattr(render, "_HW_DECODE_CACHE").clear()

    seen_cmds: List[List[str]] = []
    real_sub_run = subprocess.run

    def spy_sub(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_sub_run(cmd, *args, **kwargs)

    with mock.patch.object(utils.subprocess, "run", side_effect=spy_sub), \
         mock.patch.object(render.subprocess, "run", side_effect=spy_sub):
        hw_decode_fn()

    flat_cmds = [" ".join(str(x) for x in c) for c in seen_cmds]
    assert any("-hwaccel cuda" in c and "-frames:v 1" in c and "-f null -" in c for c in flat_cmds), (
        f"Expected real CUDA decode probe with '-hwaccel cuda ... -frames:v 1 -f null -', got: {flat_cmds}"
    )


def test_t1_1_2_03_render_clip_uses_hwaccel_cuda_before_source_input(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    getattr(render, "_HW_DECODE_CACHE").clear()
    hw_dec = getattr(render, "hw_decode")()
    if hw_dec != "cuda":
        pytest.skip("CUDA hw_decode not available on this host")

    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out_path = tmp_path / "cuda_out.mp4"
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        res = render.render_clip(
            media_assets["src_mp4"], 0.0, 2.5, out_path, aspect="9:16", mode="blur"
        )

    assert res["hw_decode"] == "cuda"
    assert out_path.is_file()
    cmd = seen_cmds[0]
    assert "-hwaccel" in cmd
    hw_idx = cmd.index("-hwaccel")
    assert cmd[hw_idx + 1] == "cuda"
    src_i_idx = cmd.index("-i")
    assert hw_idx < src_i_idx
    assert "-hwaccel_output_format" not in cmd

    info = ffprobe_json(out_path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t1_1_2_04_render_clip_hw_decode_disabled_returns_none(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "0")
    getattr(render, "_HW_DECODE_CACHE").clear()
    assert getattr(render, "hw_decode")() is None

    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out_path = tmp_path / "no_hwdec.mp4"
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        res = render.render_clip(
            media_assets["src_mp4"], 0.0, 2.5, out_path, aspect="9:16", mode="blur"
        )

    assert res["hw_decode"] is None
    assert "-hwaccel" not in seen_cmds[0]
    info = ffprobe_json(out_path)
    assert any(s["codec_type"] == "video" for s in info["streams"])


def test_t1_1_2_05_render_clip_two_step_fallback_succeeds_to_libx264(tmp_path: Path):
    attempts: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        attempts.append(list(cmd))
        fail = len(attempts) < 3
        return FakePopen(cmd, fail=fail)

    src = tmp_path / "src.mp4"
    src.write_bytes(b"0" * 100)
    out = tmp_path / "out.mp4"

    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"), \
         mock.patch.object(render, "hw_decode", return_value="cuda"), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        res = render.render_clip(src, 0.0, 3.0, out, aspect="9:16", mode="blur")

    assert len(attempts) == 3
    assert "-hwaccel" in attempts[0] and "h264_nvenc" in attempts[0]
    assert "-hwaccel" not in attempts[1] and "h264_nvenc" in attempts[1]
    assert "-hwaccel" not in attempts[2] and "libx264" in attempts[2]
    assert res["encoder"] == "libx264"
    assert res["fallback"] is True
    assert res["hw_decode"] is None
    for cmd in attempts:
        assert "-t" in cmd
        assert "-map_metadata" in cmd and "-1" in cmd
        assert "-map_chapters" in cmd


# ===========================================================================
# Feature 3 (1.3): make_preview GPU encoding & fallback
# ===========================================================================


def test_t1_1_3_01_make_preview_produces_valid_540p_mp4(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "preview.mp4"
    got = render.make_preview(media_assets["preview_src_mp4"], out, width=540)
    assert got == out and out.is_file()
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert v["codec_name"] == "h264"
    assert v["width"] == 540
    assert v["height"] % 2 == 0
    assert a["codec_name"] == "aac"


def test_t1_1_3_02_make_preview_uses_hw_encoder_with_fast_nvenc_preset(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    render._HW_CACHE.clear()
    if render.hw_encoder() != "h264_nvenc":
        pytest.skip("h264_nvenc not available on this host")

    seen_cmds: List[List[str]] = []
    real_run = render.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    out = tmp_path / "prev_nvenc.mp4"
    with mock.patch.object(render, "run", side_effect=spy_run):
        got = render.make_preview(media_assets["preview_src_mp4"], out, width=540)

    assert got == out and out.is_file()
    cmd = seen_cmds[0]
    assert cmd[cmd.index("-c:v") + 1] == "h264_nvenc"
    assert cmd[cmd.index("-preset") + 1] == "p4"
    assert cmd[cmd.index("-rc") + 1] == "vbr"
    assert cmd[cmd.index("-cq") + 1] == "30"
    assert cmd[cmd.index("-b:v") + 1] == "0"


def test_t1_1_3_03_make_preview_cpu_when_hw_encode_disabled(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("VERTCUT_HW_ENCODE", "0")
    render._HW_CACHE.clear()

    seen_cmds: List[List[str]] = []
    real_run = render.run

    def spy_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    out = tmp_path / "prev_cpu.mp4"
    with mock.patch.object(render, "run", side_effect=spy_run):
        got = render.make_preview(media_assets["preview_src_mp4"], out, width=540)

    assert got == out and out.is_file()
    cmd = seen_cmds[0]
    assert cmd[cmd.index("-c:v") + 1] == "libx264"
    assert cmd[cmd.index("-crf") + 1] == "30"
    info = ffprobe_json(out)
    assert next(s for s in info["streams"] if s["codec_type"] == "video")["codec_name"] == "h264"


def test_t1_1_3_04_make_preview_falls_back_to_libx264_on_gpu_failure(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    seen_cmds: List[List[str]] = []
    real_run = render.run

    def fake_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        if len(seen_cmds) == 1:
            return subprocess.CompletedProcess(cmd, 1, "", "nvenc simulated error")
        return real_run(cmd, *args, **kwargs)

    out = tmp_path / "prev_fb.mp4"
    with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"), \
         mock.patch.object(render, "run", side_effect=fake_run):
        got = render.make_preview(media_assets["preview_src_mp4"], out, width=540)

    assert got == out and out.is_file()
    assert len(seen_cmds) == 2
    assert "h264_nvenc" in seen_cmds[0]
    assert "libx264" in seen_cmds[1]


def test_t1_1_3_05_make_preview_custom_width_and_parent_creation(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "nested" / "sub" / "prev_360.mp4"
    got = render.make_preview(media_assets["preview_src_mp4"], out, width=360)
    assert got == out and out.is_file()
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 360
    assert v["height"] % 2 == 0


# ===========================================================================
# Feature 4 (1.4): _bg_chain downscale blur & scale flags
# ===========================================================================


def test_t1_1_4_01_bg_chain_downscales_4x_blurs_8_5_upscales_bilinear():
    chain = render._bg_chain(1080, 1920)
    assert "270:480" in chain
    assert "gblur=sigma=8.5" in chain
    assert "scale=1080:1920:flags=bilinear" in chain
    assert "eq=brightness=-0.12:saturation=0.8" in chain
    assert "sigma=34" not in chain


def test_t1_1_4_02_bg_chain_real_render_blur_mode_1080x1920(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, frame_mean_luma
):
    out = tmp_path / "blur_9_16.mp4"
    render.render_clip(media_assets["src_mp4"], 0.0, 2.5, out, aspect="9:16", mode="blur")
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920
    assert v["pix_fmt"] == "yuv420p"
    assert frame_mean_luma(out, 1.0) > 10.0


def test_t1_1_4_03_bg_chain_1_to_1_and_4_to_5_aspects(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    chain_1_1 = render._bg_chain(1080, 1080)
    assert "270:270" in chain_1_1

    chain_4_5 = render._bg_chain(1080, 1350)
    assert "270:336" in chain_4_5

    out = tmp_path / "blur_4_5.mp4"
    render.render_clip(media_assets["src_mp4"], 0.0, 2.5, out, aspect="4:5", mode="blur")
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1350


def test_t1_1_4_04_bg_chain_sharpen_flag_adds_unsharp_to_fg_only():
    plain = render._bg_chain(1080, 1920, sharpen=False)
    sharp = render._bg_chain(1080, 1920, sharpen=True)
    assert "unsharp=" not in plain
    assert "unsharp=5:5:0.7:5:5:0.0" in sharp
    bg_part, fg_part = sharp.split("[bgb];")
    assert "unsharp" not in bg_part
    assert "unsharp" in fg_part


def test_t1_1_4_05_intermediate_scales_use_bicubic_while_final_impactful_uses_lanczos(tmp_path: Path):
    seen_cmds: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        seen_cmds.append(list(cmd))
        return FakePopen(cmd)

    src = tmp_path / "src.mp4"
    src.write_bytes(b"0" * 100)
    bg = tmp_path / "bg.mp4"
    bg.write_bytes(b"0" * 100)
    out = tmp_path / "out.mp4"
    crop_path = {"x": [100.0, 100.0], "y": [0.0, 0.0], "times": [0.0, 2.0], "crop_w": 608, "crop_h": 1080}

    with mock.patch.object(render, "probe", return_value={
        "width": 1920, "height": 1080, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(
            src, 0.0, 3.0, out, mode="auto", layout="adhd", bg_path=bg,
            crop_path=crop_path, adhd_bottom_scale=1.2,
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "sigma=34" not in graph
    assert "flags=lanczos" in graph
    assert "flags=bicubic" in graph or "flags=bilinear" in graph


# ===========================================================================
# Feature 5 (1.5): _render_workers() GPU worker cap
# ===========================================================================


def test_t1_1_5_01_render_workers_gpu_caps_at_2_on_high_cpu(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=16):
        assert pipeline._render_workers() == 2


def test_t1_1_5_02_render_workers_gpu_returns_1_on_8_or_fewer_cores(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"):
        with mock.patch.object(pipeline.os, "cpu_count", return_value=8):
            assert pipeline._render_workers() == 1
        with mock.patch.object(pipeline.os, "cpu_count", return_value=4):
            assert pipeline._render_workers() == 1


def test_t1_1_5_03_render_workers_cpu_uses_prior_formula(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    with mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=9):
        assert pipeline._render_workers() == 3


def test_t1_1_5_04_render_workers_env_override_respected_with_gpu(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_RENDER_WORKERS", "4")
    with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=16):
        assert pipeline._render_workers() == 4


def test_t1_1_5_05_render_workers_env_override_respected_with_cpu(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_RENDER_WORKERS", "5")
    with mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=4):
        assert pipeline._render_workers() == 5


# ===========================================================================
# Feature 6 (1.6): reframe.py max_width=640 & info=None
# ===========================================================================


def test_t1_1_6_01_detect_facecam_default_max_width_640():
    sig = inspect.signature(reframe.detect_facecam)
    assert sig.parameters["max_width"].default == 640
    assert "info" in sig.parameters
    assert sig.parameters["info"].default is None


def test_t1_1_6_02_build_crop_path_default_max_width_640():
    sig = inspect.signature(reframe.build_crop_path)
    assert sig.parameters["max_width"].default == 640
    assert "info" in sig.parameters
    assert sig.parameters["info"].default is None


def test_t1_1_6_03_detect_facecam_skips_probe_when_info_passed(media_assets: Dict[str, Path]):
    info = {"width": 640, "height": 360, "duration": 4.0, "fps": 15.0, "has_audio": True}
    with mock.patch.object(utils, "probe", side_effect=AssertionError("probe must not be called")):
        res = reframe.detect_facecam(media_assets["src_mp4"], 0.0, 2.0, info=info)
    assert res is None or isinstance(res, dict)


def test_t1_1_6_04_build_crop_path_skips_probe_when_info_passed(media_assets: Dict[str, Path]):
    info = {"width": 640, "height": 360, "duration": 4.0, "fps": 15.0, "has_audio": True}
    with mock.patch.object(utils, "probe", side_effect=AssertionError("probe must not be called")):
        res = reframe.build_crop_path(media_assets["src_mp4"], 0.0, 2.0, info=info)
    assert res is None or (isinstance(res, dict) and res["crop_w"] > 0 and res["crop_h"] > 0)


def test_t1_1_6_05_pipeline_render_one_probes_once_and_passes_info(
    seed_project_and_clip, isolated_env: Dict[str, Path]
):
    proj, clip = seed_project_and_clip(
        source_key="src_mp4",
        project_options={"mode": "auto", "layout": "band", "subtitles": False},
    )
    workdir = isolated_env["projects_dir"] / proj["id"]
    source = Path(proj["source"])

    probe_calls: List[Path] = []
    real_probe = utils.probe

    def spy_probe(path):
        probe_calls.append(Path(path))
        return real_probe(path)

    detect_infos: List[Any] = []
    crop_infos: List[Any] = []
    real_detect = reframe.detect_facecam
    real_crop = reframe.build_crop_path

    def spy_detect(*args, **kwargs):
        detect_infos.append(kwargs.get("info"))
        return {"x": 10.0, "y": 10.0, "w": 120.0, "h": 120.0, "share": 0.9, "source": [640, 360]}

    def spy_crop(*args, **kwargs):
        crop_infos.append(kwargs.get("info"))
        return real_crop(*args, **kwargs)

    with mock.patch.object(pipeline.utils, "probe", side_effect=spy_probe), \
         mock.patch.object(reframe, "detect_facecam", side_effect=spy_detect), \
         mock.patch.object(reframe, "build_crop_path", side_effect=spy_crop), \
         mock.patch.object(render, "render_clip", return_value={
             "path": workdir / "clips" / "clip_01.mp4", "duration": 4.0, "width": 1080, "height": 1920,
             "encoder": "libx264", "fallback": False, "hw_decode": None,
         }), \
         mock.patch.object(render, "make_thumb", return_value=None), \
         mock.patch.object(render, "make_preview", return_value=None):
        pipeline._render_one(source, workdir, clip, dict(clip["settings"]))

    src_probes = [p for p in probe_calls if p.resolve() == source.resolve()]
    assert len(src_probes) <= 1
    assert len(detect_infos) == 1 and isinstance(detect_infos[0], dict)
    assert len(crop_infos) == 1 and isinstance(crop_infos[0], dict)


# ===========================================================================
# Feature 7 (2.1a): Promo 14 settings & 7-point composition integration
# ===========================================================================


def test_t1_2_1a_01_all_14_promo_keys_in_spec_and_clip_setting_keys():
    for key in PROMO_KEYS:
        assert key in composition.SPEC, f"Missing {key} in composition.SPEC"
        item = composition.SPEC[key]
        assert item.layer == "ads"
        assert item.clip is True
        assert key in pipeline.CLIP_SETTING_KEYS
        assert key in pipeline.DEFAULT_OPTIONS
        assert pipeline.DEFAULT_OPTIONS[key] == item.default


def test_t1_2_1a_02_composition_schema_api_exposes_all_14_promo_settings(client):
    resp = client.get("/api/composition/schema")
    assert resp.status_code == 200
    data = resp.json()
    ads_layer = next(layer for layer in data["layers"] if layer["name"] == "ads")
    by_key = {s["key"]: s for s in data["settings"]}
    for key in PROMO_KEYS:
        assert key in ads_layer["settings"]
        assert key in by_key
        entry = by_key[key]
        assert entry["label"] and entry["hint"]
        assert entry["type"] in ("text", "choice", "int", "float")


def test_t1_2_1a_03_pipeline_normalize_options_and_live_settings_include_promo():
    raw = {
        "promo_footage": "random",
        "promo_mode": "split_bottom",
        "promo_scale": 75,
        "promo_pos": "custom",
        "promo_x": 0.25,
        "promo_y": 0.8,
        "promo_fill": "contain",
        "promo_key_color": "green",
        "promo_timing": "periodic",
        "promo_start_sec": 3.5,
        "promo_duration_sec": 5.0,
        "promo_period_sec": 25.0,
        "promo_audio_vol": 45,
        "promo_split_ratio": 0.65,
    }
    norm = pipeline.normalize_options(raw)
    live_cfg = live._settings(norm)
    for k, v in raw.items():
        assert norm[k] == v
        assert live_cfg[k] == v


def test_t1_2_1a_04_clip_edit_and_clean_clip_edit_accept_all_14_promo_fields():
    body = main.ClipEdit(
        promo_footage="abc123",
        promo_mode="overlay",
        promo_scale=80,
        promo_pos="top",
        promo_x=0.3,
        promo_y=0.7,
        promo_fill="cover",
        promo_key_color="black",
        promo_timing="end",
        promo_start_sec=1.5,
        promo_duration_sec=6.0,
        promo_period_sec=15.0,
        promo_audio_vol=30,
        promo_split_ratio=0.75,
    )
    cleaned = main._clean_clip_edit(body)
    for key in PROMO_KEYS:
        assert key in cleaned
        assert cleaned[key] == getattr(body, key)


def test_t1_2_1a_05_rerender_clip_persists_all_14_promo_settings(
    client, seed_project_and_clip, wait_clip_ready
):
    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    payload = {
        "promo_footage": "",
        "promo_mode": "split_bottom",
        "promo_scale": 55,
        "promo_pos": "custom",
        "promo_x": 0.2,
        "promo_y": 0.9,
        "promo_fill": "contain",
        "promo_key_color": "green",
        "promo_timing": "start",
        "promo_start_sec": 1.0,
        "promo_duration_sec": 2.0,
        "promo_period_sec": 12.0,
        "promo_audio_vol": 25,
        "promo_split_ratio": 0.65,
    }
    resp = client.post(f"/api/clips/{clip['id']}/rerender", json=payload)
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"
    for k, v in payload.items():
        assert done["settings"][k] == v


# ===========================================================================
# Feature 8 (2.1b): Ad events key_color & backward compatibility
# ===========================================================================


def test_t1_2_1b_01_normalize_events_supports_key_color_green_black_none():
    events = ads.normalize_events([
        {"asset": "a1", "kind": "overlay", "key_color": "green"},
        {"asset": "a2", "kind": "overlay", "key_color": "black"},
        {"asset": "a3", "kind": "overlay", "key_color": "none"},
    ])
    assert [e["key_color"] for e in events] == ["green", "black", "none"]


def test_t1_2_1b_02_legacy_ad_events_without_key_color_backward_compatible():
    legacy = {
        "id": "old1",
        "asset": "logo1",
        "kind": "overlay",
        "start": 1.5,
        "duration": 2.0,
        "x": 0.5,
        "y": 0.1,
        "w": 0.3,
        "h": 0.3,
    }
    norm = ads.normalize_events([legacy])
    assert len(norm) == 1
    assert norm[0]["key_color"] == "none"
    assert norm[0]["id"] == "old1"
    assert norm[0]["asset"] == "logo1"
    opts = pipeline.normalize_options({"ad_events": [legacy]})
    assert opts["ad_events"][0]["key_color"] == "none"


def test_t1_2_1b_03_rerender_api_accepts_ad_events_with_key_color(
    client, seed_project_and_clip, media_assets: Dict[str, Path], wait_clip_ready
):
    with open(media_assets["green_png"], "rb") as fh:
        up = client.post("/api/ads", files={"file": ("green.png", fh, "image/png")})
    assert up.status_code == 200
    asset_id = up.json()["asset"]["id"]

    _proj, clip = seed_project_and_clip(source_key="blue_mp4", start=0.0, end=4.0)
    ev = {"id": "ev_g", "asset": asset_id, "kind": "overlay", "start": 0.5, "duration": 2.5, "key_color": "green"}
    resp = client.post(f"/api/clips/{clip['id']}/rerender", json={"ad_events": [ev]})
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"
    assert done["settings"]["ad_events"][0]["key_color"] == "green"


def test_t1_2_1b_04_ad_event_colorkey_green_renders_transparent_background(
    tmp_path: Path, media_assets: Dict[str, Path], extract_frame_rgb
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "ad_green_key.mp4"
    ev = {
        "id": "evg",
        "asset": "green_box",
        "kind": "overlay",
        "start": 0.2,
        "duration": 3.0,
        "x": 0.25,
        "y": 0.25,
        "w": 0.5,
        "h": 0.28125,
        "opacity": 1.0,
        "anim_in": "none",
        "anim_out": "none",
        "anim_dur": 0.0,
        "z": 0,
        "key_color": "green",
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["blue_mp4"], 0.0, 3.5, out, aspect="9:16", mode="crop",
            ad_events=[ev], ad_files={"green_box": media_assets["green_png"]},
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "colorkey=0x00FF00:0.25:0.1" in graph
    assert "format=rgba" in graph

    r_c, g_c, b_c = extract_frame_rgb(out, 1.5, 540, 750)
    assert r_c > 180 and g_c > 180 and b_c > 180, f"Expected white box center, got {(r_c, g_c, b_c)}"
    r_b, g_b, b_b = extract_frame_rgb(out, 1.5, 320, 530)
    assert b_b > 140 and r_b < 80 and g_b < 80, f"Expected keyed blue border, got {(r_b, g_b, b_b)}"


def test_t1_2_1b_05_ad_event_colorkey_black_renders_transparent_background(
    tmp_path: Path, media_assets: Dict[str, Path], extract_frame_rgb
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "ad_black_key.mp4"
    ev = {
        "id": "evb",
        "asset": "black_box",
        "kind": "overlay",
        "start": 0.2,
        "duration": 3.0,
        "x": 0.25,
        "y": 0.25,
        "w": 0.5,
        "h": 0.28125,
        "opacity": 1.0,
        "anim_in": "none",
        "anim_out": "none",
        "anim_dur": 0.0,
        "z": 0,
        "key_color": "black",
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["blue_mp4"], 0.0, 3.5, out, aspect="9:16", mode="crop",
            ad_events=[ev], ad_files={"black_box": media_assets["black_png"]},
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "colorkey=0x000000:0.15:0.1" in graph
    assert "format=rgba" in graph

    r_c, g_c, b_c = extract_frame_rgb(out, 1.5, 540, 750)
    assert r_c > 160 and g_c < 80 and b_c < 80, f"Expected red box center, got {(r_c, g_c, b_c)}"
    r_b, g_b, b_b = extract_frame_rgb(out, 1.5, 320, 530)
    assert b_b > 140 and r_b < 80 and g_b < 80, f"Expected keyed blue border, got {(r_b, g_b, b_b)}"


# ===========================================================================
# Feature 9 (2.2): GIF support & deterministic random promo selection
# ===========================================================================


def test_t1_2_2_01_ads_add_file_accepts_animated_gif_and_metadata(media_assets: Dict[str, Path]):
    asset = ads.add_file("promo.gif", media_assets["anim_gif"])
    assert asset["kind"] == "image"
    assert asset["animated"] is True
    assert asset["frames"] == 6
    assert asset["width"] == 120 and asset["height"] == 120
    assert asset["duration"] == pytest.approx(0.6, abs=0.15)


def test_t1_2_2_02_api_ads_upload_list_and_serve_gif_mime(client, media_assets: Dict[str, Path]):
    with open(media_assets["anim_gif"], "rb") as fh:
        up = client.post("/api/ads", files={"file": ("promo.gif", fh, "image/gif")})
    assert up.status_code == 200
    asset = up.json()["asset"]
    assert asset["animated"] is True

    lst = client.get("/api/ads")
    assert lst.status_code == 200
    assert any(a["id"] == asset["id"] for a in lst.json()["assets"])

    file_resp = client.get(f"/api/ads/{asset['id']}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"].startswith("image/gif")


def test_t1_2_2_03_api_ads_delete_gif_removes_file_and_index(client, media_assets: Dict[str, Path]):
    with open(media_assets["anim_gif"], "rb") as fh:
        up = client.post("/api/ads", files={"file": ("promo.gif", fh, "image/gif")})
    aid = up.json()["asset"]["id"]
    path = ads.asset_path(aid)
    assert path is not None and path.is_file()

    dl = client.delete(f"/api/ads/{aid}")
    assert dl.status_code == 200
    assert dl.json() == {"ok": True}
    assert not path.exists()
    assert client.get(f"/api/ads/{aid}/file").status_code == 404


def test_t1_2_2_04_pick_promo_asset_random_is_deterministic_per_clip_id(media_assets: Dict[str, Path]):
    ads.add_file("g1.gif", media_assets["anim_gif"])
    ads.add_file("g2.gif", media_assets["anim_gif_alt"])
    ads.add_file("v1.mp4", media_assets["red_mp4"])
    pick_fn = getattr(ads, "pick_promo_asset")

    first = pick_fn("random", "clip_abc")
    second = pick_fn("random", "clip_abc")
    assert first is not None and second is not None
    assert first["id"] == second["id"]
    assert first["kind"] == "video" or first.get("animated") is True


def test_t1_2_2_05_pick_promo_asset_random_excludes_static_png_and_text(media_assets: Dict[str, Path]):
    ads.add_file("s1.png", media_assets["alpha_png"])
    ads.add_file("s2.png", media_assets["green_png"])
    ads.add_text("PROMO", name="badge")
    gif_asset = ads.add_file("anim.gif", media_assets["anim_gif"])
    pick_fn = getattr(ads, "pick_promo_asset")

    for i in range(20):
        picked = pick_fn("random", f"clip_{i}")
        assert picked is not None
        assert picked["id"] == gif_asset["id"]


# ===========================================================================
# Feature 10 (2.3): timeline.py promo_windows & map_windows_to_base
# ===========================================================================


def test_t1_2_3_01_promo_windows_loop_returns_full_clip_span():
    fn = getattr(timeline, "promo_windows")
    assert fn("loop", duration=30.0, start=2.0, length=4.0, period=20.0) == [(0.0, 30.0)]


def test_t1_2_3_02_promo_windows_start_returns_single_window():
    fn = getattr(timeline, "promo_windows")
    assert fn("start", duration=30.0, start=2.5, length=4.0, period=20.0) == [(2.5, 6.5)]


def test_t1_2_3_03_promo_windows_periodic_generates_repeated_intervals():
    fn = getattr(timeline, "promo_windows")
    got = fn("periodic", duration=45.0, start=2.0, length=4.0, period=20.0)
    assert got == [(2.0, 6.0), (22.0, 26.0), (42.0, 45.0)]


def test_t1_2_3_04_promo_windows_end_anchors_to_clip_end():
    fn = getattr(timeline, "promo_windows")
    assert fn("end", duration=25.0, start=2.0, length=5.0, period=20.0) == [(20.0, 25.0)]


def test_t1_2_3_05_map_windows_to_base_adjusts_for_replace_inserts():
    map_fn = getattr(timeline, "map_windows_to_base")
    inserts = [{"at": 4.0, "final_start": 4.0, "duration": 3.0}]

    assert map_fn([(0.0, 3.0)], inserts) == [(0.0, 3.0)]
    assert map_fn([(8.0, 11.0)], inserts) == [(5.0, 8.0)]

    spanning = map_fn([(2.0, 9.0)], inserts)
    assert spanning
    covered = sum(b - a for a, b in spanning)
    assert covered == pytest.approx(4.0, abs=0.01)
    for a, b in spanning:
        assert 0.0 <= a < b <= 10.0


# ===========================================================================
# Feature 11 (2.4a): render.py promo overlay, colorkey, timing, audio
# ===========================================================================


def test_t1_2_4a_01_neutral_promo_none_keeps_exact_command_and_filter_complex(tmp_path: Path):
    captured: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        captured.append(list(cmd))
        return FakePopen(cmd)

    src = tmp_path / "src.mp4"
    src.write_bytes(b"0" * 100)
    out = tmp_path / "out.mp4"

    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(src, 0.0, 4.0, out, aspect="9:16", mode="blur")
        render.render_clip(src, 0.0, 4.0, out, aspect="9:16", mode="blur", promo=None)

    assert len(captured) == 2
    assert captured[0] == captured[1]


def test_t1_2_4a_02_promo_gif_overlay_uses_ignore_loop_and_colorkey(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "promo_gif_ov.mp4"
    promo = {
        "path": media_assets["green_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 60,
        "pos": "center",
        "x": 0.5,
        "y": 0.5,
        "key_color": "green",
        "windows": [(0.5, 2.5)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(media_assets["blue_mp4"], 0.0, 3.5, out, aspect="9:16", mode="crop", promo=promo)

    cmd = seen_cmds[0]
    assert "-ignore_loop" in cmd and cmd[cmd.index("-ignore_loop") + 1] == "0"
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "colorkey=0x00FF00:0.25:0.1" in graph
    assert "format=rgba" in graph
    assert "eof_action=pass" in graph
    assert "between(t,0.500,2.500)" in graph
    info = ffprobe_json(out)
    assert next(s for s in info["streams"] if s["codec_type"] == "video")["width"] == 1080


def test_t1_2_4a_03_promo_video_overlay_periodic_and_stream_loop(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "promo_vid_periodic.mp4"
    promo = {
        "path": media_assets["wide_red_mp4"],
        "mode": "overlay",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "scale": 60,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(1.0, 2.0), (3.0, 3.8)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(media_assets["src_mp4"], 0.0, 4.0, out, aspect="9:16", mode="blur", promo=promo)

    cmd = seen_cmds[0]
    assert "-stream_loop" in cmd and cmd[cmd.index("-stream_loop") + 1] == "-1"
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "between(t,1.000,2.000)+between(t,3.000,3.800)" in graph
    assert ffprobe_json(out)["format"]["duration"]


def test_t1_2_4a_04_promo_static_png_uses_loop_1_framerate_30(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "promo_png_top.mp4"
    promo = {
        "path": media_assets["alpha_png"],
        "mode": "overlay",
        "is_image": True,
        "animated": False,
        "has_audio": False,
        "scale": 50,
        "pos": "top",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="blur", promo=promo)

    cmd = seen_cmds[0]
    assert "-loop" in cmd and cmd[cmd.index("-loop") + 1] == "1"
    assert "-framerate" in cmd and cmd[cmd.index("-framerate") + 1] == "30"
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "scale=540:" in graph


def test_t1_2_4a_05_promo_audio_mixes_via_amix_without_extending_clip(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "promo_audio.mp4"
    promo = {
        "path": media_assets["red_mp4"],  # 12s long promo
        "mode": "overlay",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.5, 2.5)],
        "audio_vol": 70,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(media_assets["src_mp4"], 0.0, 4.0, out, aspect="9:16", mode="blur", promo=promo)

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "atrim=" in graph
    assert "volume=0.700" in graph
    assert "adelay=" in graph
    assert "amix=" in graph
    dur = float(ffprobe_json(out)["format"]["duration"])
    assert dur == pytest.approx(4.0, abs=0.3)


# ===========================================================================
# Feature 12 (2.4b): render.py split_bottom (incl. layout="adhd")
# ===========================================================================


def test_t1_2_4b_01_split_bottom_vstack_1080x1920_and_ratio(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, extract_frame_rgb
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "split_bottom.mp4"
    promo = {
        "path": media_assets["red_mp4"],
        "mode": "split_bottom",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 4.0)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(media_assets["blue_mp4"], 0.0, 4.0, out, aspect="9:16", mode="crop", promo=promo)

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "vstack=inputs=2" in graph
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920

    r_top, g_top, b_top = extract_frame_rgb(out, 1.5, 540, 400)
    assert b_top > 150 and r_top < 80, f"Expected blue top, got {(r_top, g_top, b_top)}"
    r_bot, g_bot, b_bot = extract_frame_rgb(out, 1.5, 540, 1650)
    assert r_bot > 150 and b_bot < 80, f"Expected red bottom, got {(r_bot, g_bot, b_bot)}"


def test_t1_2_4b_02_split_bottom_fill_cover_vs_contain(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    for fill in ("cover", "contain"):
        out = tmp_path / f"split_{fill}.mp4"
        promo = {
            "path": media_assets["wide_red_mp4"],
            "mode": "split_bottom",
            "is_image": False,
            "animated": False,
            "has_audio": True,
            "fill": fill,
            "split_ratio": 0.7,
            "key_color": "none",
            "windows": [(0.0, 3.0)],
            "audio_vol": 0,
        }
        with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
            render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop", promo=promo)
        v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
        assert v["width"] == 1080 and v["height"] == 1920

    g_cover = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    g_contain = seen_cmds[1][seen_cmds[1].index("-filter_complex") + 1]
    assert "force_original_aspect_ratio=increase" in g_cover
    assert "force_original_aspect_ratio=decrease" in g_contain


def test_t1_2_4b_03_split_bottom_works_with_layout_adhd(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "split_adhd.mp4"
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "split_bottom",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(
        media_assets["src_mp4"], 0.0, 3.0, out,
        aspect="9:16", mode="crop", layout="adhd", split_ratio=0.5,
        bg_path=media_assets["red_mp4"], promo=promo,
    )
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t1_2_4b_04_split_bottom_does_not_apply_main_style_to_promo(
    tmp_path: Path, media_assets: Dict[str, Path], extract_frame_rgb
):
    out = tmp_path / "split_style_isolation.mp4"
    promo = {
        "path": media_assets["asym_promo_mp4"],
        "mode": "split_bottom",
        "is_image": False,
        "animated": False,
        "has_audio": False,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(
        media_assets["blue_mp4"], 0.0, 3.0, out,
        aspect="9:16", mode="crop", hflip=True, look="cinematic", vignette=True, promo=promo,
    )
    # Left half of asym_promo_mp4 is white; if hflip affected promo it would be red.
    r_l, g_l, b_l = extract_frame_rgb(out, 1.5, 150, 1650)
    r_r, g_r, b_r = extract_frame_rgb(out, 1.5, 930, 1650)
    assert r_l > 180 and g_l > 180 and b_l > 180, f"Expected white left half of promo, got {(r_l, g_l, b_l)}"
    assert r_r > 180 and g_r < 80 and b_r < 80, f"Expected red right half of promo, got {(r_r, g_r, b_r)}"


def test_t1_2_4b_05_split_bottom_with_gif_and_audio(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out_gif = tmp_path / "split_gif.mp4"
    promo_gif = {
        "path": media_assets["anim_gif"],
        "mode": "split_bottom",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out_gif, aspect="9:16", mode="crop", promo=promo_gif)
    assert float(ffprobe_json(out_gif)["format"]["duration"]) == pytest.approx(3.0, abs=0.3)

    out_aud = tmp_path / "split_aud.mp4"
    promo_aud = {
        "path": media_assets["red_mp4"],
        "mode": "split_bottom",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.5)],
        "audio_vol": 50,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.5, out_aud, aspect="9:16", mode="crop", promo=promo_aud)
    info = ffprobe_json(out_aud)
    assert float(info["format"]["duration"]) == pytest.approx(3.5, abs=0.3)
    assert any(s["codec_type"] == "audio" for s in info["streams"])


# ===========================================================================
# Feature 13 (2.5): composition.promo_plan(), rerender_clip, /ad-timeline
# ===========================================================================


def test_t1_2_5_01_promo_plan_resolves_explicit_asset_overlay_geometry(media_assets: Dict[str, Path]):
    asset = ads.add_file("promo.gif", media_assets["anim_gif"])
    plan_fn = getattr(composition, "promo_plan")
    plan = plan_fn(
        "c1",
        {
            "ads_enabled": True,
            "promo_footage": asset["id"],
            "promo_mode": "overlay",
            "promo_scale": 60,
            "promo_pos": "bottom",
            "promo_key_color": "green",
            "promo_timing": "start",
            "promo_start_sec": 1.0,
            "promo_duration_sec": 3.0,
            "promo_audio_vol": 40,
        },
        10.0,
    )
    assert plan is not None
    assert plan["mode"] == "overlay"
    assert Path(plan["path"]).exists()
    assert plan["windows"] == [(1.0, 4.0)]
    assert plan["key_color"] == "green"
    assert plan["audio_vol"] == 40


def test_t1_2_5_02_composition_layers_marks_ads_active_for_promo_without_ad_events(media_assets: Dict[str, Path]):
    asset = ads.add_file("promo.gif", media_assets["anim_gif"])
    layers_on = {l["name"]: l for l in composition.layers({
        "ad_events": [],
        "promo_footage": asset["id"],
        "ads_enabled": True,
    })}
    assert layers_on["ads"]["active"] is True

    layers_off = {l["name"]: l for l in composition.layers({
        "ad_events": [],
        "promo_footage": asset["id"],
        "ads_enabled": False,
    })}
    assert layers_off["ads"]["active"] is False


def test_t1_2_5_03_ad_timeline_endpoint_includes_promo_windows_without_mutating_ad_events(
    client, seed_project_and_clip, media_assets: Dict[str, Path]
):
    with open(media_assets["alpha_png"], "rb") as fh:
        png_id = client.post("/api/ads", files={"file": ("logo.png", fh, "image/png")}).json()["asset"]["id"]
    with open(media_assets["anim_gif"], "rb") as fh:
        gif_id = client.post("/api/ads", files={"file": ("p.gif", fh, "image/gif")}).json()["asset"]["id"]

    ev = {"id": "e_orig", "asset": png_id, "kind": "overlay", "start": 0.5, "duration": 1.5}
    _proj, clip = seed_project_and_clip(
        source_key="long_mp4", start=0.0, end=6.0,
        settings={
            "ads_enabled": True,
            "ad_events": [ev],
            "promo_footage": gif_id,
            "promo_mode": "overlay",
            "promo_timing": "periodic",
            "promo_start_sec": 0.5,
            "promo_duration_sec": 1.0,
            "promo_period_sec": 2.5,
        },
    )
    resp = client.get(f"/api/clips/{clip['id']}/ad-timeline")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data.get("promo_windows"), list)
    assert len(data["promo_windows"]) >= 2
    assert len(data["events"]) == 1
    assert data["events"][0]["id"] == "e_orig"


def test_t1_2_5_04_rerender_clip_renders_promo_and_updates_file(
    client, seed_project_and_clip, media_assets: Dict[str, Path], wait_clip_ready, ffprobe_json
):
    with open(media_assets["anim_gif"], "rb") as fh:
        gif_id = client.post("/api/ads", files={"file": ("promo.gif", fh, "image/gif")}).json()["asset"]["id"]

    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={"promo_footage": gif_id, "promo_mode": "overlay", "promo_timing": "loop"},
    )
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"
    out_file = Path(done["path"])
    assert out_file.is_file()
    v = next(s for s in ffprobe_json(out_file)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t1_2_5_05_project_options_do_not_expose_promo_as_project_setting_in_ui(client):
    draft = client.post("/api/projects/draft", json={"title": "Neutral Check", "options": {}})
    assert draft.status_code == 200
    assert draft.json()["options"]["promo_footage"] == ""

    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    hero_block = _extract_js_block(app_js, "function heroHTML()", "function streamHomeHTML")
    assert "promo_footage" not in hero_block
    tmpl_block = _extract_js_block(app_js, "function openTemplate(", "function ")
    assert "promo_footage" not in tmpl_block


# ===========================================================================
# Feature 14 (2.6): Clip Editor UI & Cache-Busting (web/)
# ===========================================================================


def test_t1_2_6_01_web_js_syntax_valid_node_check():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed on PATH")
    for rel in ("web/app.js", "web/wizard.js", "web/geometry.js"):
        path = REPO_ROOT / rel
        text = path.read_text(encoding="utf-8")
        assert "\ufffd" not in text, f"Replacement character found in {rel}"
        proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"node --check failed for {rel}: {proc.stderr}"


def test_t1_2_6_02_clip_editor_contains_promo_block_and_all_data_schema_attrs():
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    editor_block = _extract_js_block(app_js, "function openEditor(", "function closeModal(")
    assert "Рекламный футаж" in editor_block
    assert "edAdsBlock" in editor_block
    for key in (
        "promo_mode",
        "promo_scale",
        "promo_pos",
        "promo_x",
        "promo_y",
        "promo_fill",
        "promo_key_color",
        "promo_timing",
        "promo_start_sec",
        "promo_duration_sec",
        "promo_period_sec",
        "promo_audio_vol",
        "promo_split_ratio",
    ):
        assert f'data-schema="{key}"' in editor_block or f"data-schema='{key}'" in editor_block, (
            f"Missing data-schema binding for {key} in openEditor"
        )
    save_idx = editor_block.find("#edSave")
    assert save_idx != -1
    save_tail = editor_block[save_idx:]
    for key in PROMO_KEYS:
        assert key in save_tail, f"Missing {key} in #edSave payload"


def test_t1_2_6_03_clip_editor_split_bottom_disables_timing_and_timeline_shows_promo():
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    editor_block = _extract_js_block(app_js, "function openEditor(", "function closeModal(")
    assert "split_bottom" in editor_block
    assert "disabled" in editor_block
    for timing_key in ("promo_timing", "promo_start_sec", "promo_duration_sec", "promo_period_sec"):
        assert timing_key in editor_block
    assert "edAdTimeline" in editor_block
    assert "promo_windows" in editor_block


def test_t1_2_6_04_cache_busters_bumped_and_synchronized_between_index_and_apply_theme(client):
    index_html = (REPO_ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")

    m_app = re.search(r"/static/app\.js\?v=(\d+)", index_html)
    m_wiz = re.search(r"/static/wizard\.js\?v=(\d+)", index_html)
    m_dark = re.search(r"/static/styles\.css\?v=(\d+)", index_html)
    m_light = re.search(r"/static/styles-light\.css\?v=(\d+)", index_html)
    assert m_app and int(m_app.group(1)) > 34
    assert m_wiz and int(m_wiz.group(1)) >= 19
    assert m_dark and int(m_dark.group(1)) > 28
    assert m_light and int(m_light.group(1)) > 6

    apply_block = _extract_js_block(app_js, "function applyTheme(", "function syncThemeButton(")
    assert f"styles.css?v={m_dark.group(1)}" in apply_block
    assert f"styles-light.css?v={m_light.group(1)}" in apply_block

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert f"app.js?v={m_app.group(1)}" in root_resp.text


def test_t1_2_6_05_wizard_and_hero_have_no_promo_footage_controls():
    wizard_js = (REPO_ROOT / "web" / "wizard.js").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "promo_footage" not in wizard_js
    assert "Рекламный футаж" not in wizard_js

    hero_block = _extract_js_block(app_js, "function heroHTML()", "function streamHomeHTML")
    assert "promo_footage" not in hero_block
    assert "Рекламный футаж" not in hero_block

    for css_name in ("styles.css", "styles-light.css"):
        css_text = (REPO_ROOT / "web" / css_name).read_text(encoding="utf-8")
        assert "\ufffd" not in css_text
        assert "promo" in css_text.lower()


# ===========================================================================
# Feature 15 (Docs): Project Documentation
# ===========================================================================


def test_t1_docs_01_docs_composition_documents_promo_settings_and_order():
    text = (REPO_ROOT / "docs" / "COMPOSITION.md").read_text(encoding="utf-8")
    for token in ("promo_footage", "promo_mode", "split_bottom", "key_color"):
        assert token in text, f"Missing {token} in docs/COMPOSITION.md"


def test_t1_docs_02_changelog_documents_perf_and_promo_changes():
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "hw_decode" in text or "декодирование" in text.lower()
    assert "split_bottom" in text or "футаж" in text.lower()
    assert "gif" in text.lower()


def test_t1_docs_03_project_context_updated_for_new_modules_and_features():
    text = (REPO_ROOT / "PROJECT_CONTEXT.md").read_text(encoding="utf-8")
    assert "hw_decode" in text or "CUDA" in text
    assert "gif" in text.lower() or "футаж" in text.lower() or "promo" in text.lower()


def test_t1_docs_04_docs_valid_utf8_no_mojibake():
    for rel in ("docs/COMPOSITION.md", "CHANGELOG.md", "PROJECT_CONTEXT.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert text.strip()
        assert "\ufffd" not in text, f"Replacement character in {rel}"


def test_t1_docs_05_docs_api_and_env_vars_match_implementation():
    comp = (REPO_ROOT / "docs" / "COMPOSITION.md").read_text(encoding="utf-8")
    ctx = (REPO_ROOT / "PROJECT_CONTEXT.md").read_text(encoding="utf-8")
    combined = comp + "\n" + ctx
    assert "/api/composition/schema" in combined
    assert "/api/ads" in combined
    assert "ad-timeline" in combined or "promo_plan" in combined
    assert "VERTCUT_HW_DECODE" in combined or "hw_decode" in combined
