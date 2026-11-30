"""Tier 2 E2E Tests: Boundary & Corner Cases (5 tests per feature x 15 features = 75 tests)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

import pytest

from vertcut import (
    ads,
    composition,
    db,
    main,
    pipeline,
    reframe,
    render,
    timeline,
    utils,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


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
        self.stderr = iter(["simulated error\n"] if fail else [])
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
# Feature 1 (1.1): _measure_loudness boundaries
# ===========================================================================


def test_t2_1_1_01_measure_loudness_video_without_audio_returns_none(media_assets: Dict[str, Path]):
    assert render._measure_loudness(media_assets["silent_mp4"], 0.0, 2.0) is None


def test_t2_1_1_02_measure_loudness_corrupt_or_missing_file_returns_none(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    assert render._measure_loudness(tmp_path / "does_not_exist.mp4", 0.0, 2.0) is None
    assert render._measure_loudness(media_assets["corrupt_mp4"], 0.0, 2.0) is None


def test_t2_1_1_03_measure_loudness_digital_silence_input_i_minus_inf_returns_none(
    media_assets: Dict[str, Path]
):
    assert render._measure_loudness(media_assets["digital_silence_mp4"], 0.0, 2.5) is None


def test_t2_1_1_04_measure_loudness_very_short_duration_0_1s(media_assets: Dict[str, Path]):
    res = render._measure_loudness(media_assets["src_mp4"], 0.0, 0.1)
    assert res is None or isinstance(res, dict)


def test_t2_1_1_05_measure_loudness_timeout_expired_returns_none(media_assets: Dict[str, Path]):
    with mock.patch.object(
        render.subprocess,
        "run",
        side_effect=subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=30),
    ):
        assert render._measure_loudness(media_assets["src_mp4"], 0.0, 2.0) is None


# ===========================================================================
# Feature 2 (1.2): hw_decode() & 2-step fallback boundaries
# ===========================================================================


def test_t2_1_2_01_hw_decode_env_false_no_off_variants(monkeypatch: pytest.MonkeyPatch):
    hw_decode_fn = getattr(render, "hw_decode")
    cache = getattr(render, "_HW_DECODE_CACHE")
    for val in ("0", "false", "no", "off", " FALSE "):
        cache.clear()
        monkeypatch.setenv("VERTCUT_HW_DECODE", val)
        with mock.patch.object(render.subprocess, "run", side_effect=AssertionError("must not probe")):
            assert hw_decode_fn() is None


def test_t2_1_2_02_hw_decode_probe_fails_when_cuvid_stderr_or_nonzero(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    hw_decode_fn = getattr(render, "hw_decode")
    cache = getattr(render, "_HW_DECODE_CACHE")
    cache.clear()

    fail_proc = subprocess.CompletedProcess([], 1, "", "cuvidCreateDecoder failed")
    with mock.patch.object(render, "run", return_value=fail_proc), \
         mock.patch.object(render.subprocess, "run", return_value=fail_proc), \
         mock.patch.object(utils.subprocess, "run", return_value=fail_proc):
        assert hw_decode_fn() is None
    assert cache.get("value") is None


def test_t2_1_2_03_render_clip_stage1_succeeds_without_hwaccel_on_nvenc(tmp_path: Path):
    attempts: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        attempts.append(list(cmd))
        return FakePopen(cmd, fail=(len(attempts) == 1))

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

    assert len(attempts) == 2
    assert "-hwaccel" in attempts[0] and "h264_nvenc" in attempts[0]
    assert "-hwaccel" not in attempts[1] and "h264_nvenc" in attempts[1]
    assert res["encoder"] == "h264_nvenc"
    assert res["hw_decode"] is None


def test_t2_1_2_04_render_clip_all_attempts_fail_raises_media_error(tmp_path: Path):
    attempts: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        attempts.append(list(cmd))
        return FakePopen(cmd, fail=True)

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
        with pytest.raises(utils.MediaError):
            render.render_clip(src, 0.0, 3.0, out, aspect="9:16", mode="blur")

    assert len(attempts) == 3
    assert not out.exists()


def test_t2_1_2_05_render_clip_preserves_exact_t_count_and_tail_args_across_fallbacks(tmp_path: Path):
    attempts: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        attempts.append(list(cmd))
        return FakePopen(cmd, fail=(len(attempts) < 3))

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
        render.render_clip(src, 0.0, 3.0, out, bitrate=8, fps=30.0, mode="blur")

    t_counts = [cmd.count("-t") for cmd in attempts]
    assert len(set(t_counts)) == 1
    for cmd in attempts:
        assert cmd[-1] == str(out)
        assert cmd[-2] == "-shortest"
        assert "-movflags" in cmd and "+faststart" in cmd
        assert "-map_metadata" in cmd and "-map_chapters" in cmd
        assert "-r" in cmd and "30.0" in cmd


# ===========================================================================
# Feature 3 (1.3): make_preview boundaries
# ===========================================================================


def test_t2_1_3_01_make_preview_missing_input_returns_none(tmp_path: Path):
    out = tmp_path / "prev.mp4"
    assert render.make_preview(tmp_path / "missing.mp4", out) is None
    assert not out.exists()


def test_t2_1_3_02_make_preview_corrupt_input_returns_none(tmp_path: Path, media_assets: Dict[str, Path]):
    out = tmp_path / "prev_bad.mp4"
    assert render.make_preview(media_assets["corrupt_mp4"], out) is None


def test_t2_1_3_03_make_preview_video_without_audio(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "prev_silent.mp4"
    got = render.make_preview(media_assets["silent_mp4"], out, width=320)
    assert got == out and out.is_file()
    info = ffprobe_json(out)
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert len(v) == 1 and v[0]["width"] == 320
    assert len(a) == 0


def test_t2_1_3_04_make_preview_width_boundary_small_even(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    for width in (120, 320):
        out = tmp_path / f"prev_{width}.mp4"
        got = render.make_preview(media_assets["preview_src_mp4"], out, width=width)
        assert got == out
        v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
        assert v["width"] == width
        assert v["height"] % 2 == 0


def test_t2_1_3_05_make_preview_overwrites_existing_output(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "prev_overwrite.mp4"
    out.write_bytes(b"stale garbage bytes")
    got = render.make_preview(media_assets["preview_src_mp4"], out, width=360)
    assert got == out
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 360


# ===========================================================================
# Feature 4 (1.4): _bg_chain boundaries
# ===========================================================================


def test_t2_1_4_01_bg_chain_tiny_dimensions_clamp_to_even_min_2():
    chain = render._bg_chain(4, 4)
    m = re.search(r"\[bg\].*?scale=(\d+):(\d+)", chain)
    assert m is not None
    sw, sh = int(m.group(1)), int(m.group(2))
    assert sw >= 2 and sh >= 2
    assert sw % 2 == 0 and sh % 2 == 0


def test_t2_1_4_02_bg_chain_odd_quarter_dimensions_round_to_even():
    chain = render._bg_chain(100, 150)
    assert "24:36" in chain


def test_t2_1_4_03_bg_chain_portrait_source_in_9_16_blur_mode(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "portrait_blur.mp4"
    render.render_clip(media_assets["portrait_mp4"], 0.0, 2.5, out, aspect="9:16", mode="blur")
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t2_1_4_04_bg_chain_square_source_in_16_9_blur_mode(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "square_blur.mp4"
    render.render_clip(media_assets["square_mp4"], 0.0, 2.5, out, aspect="16:9", mode="blur")
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1920 and v["height"] == 1080


def test_t2_1_4_05_bg_chain_no_sigma_34_in_generated_graph(tmp_path: Path):
    for w, h in ((1080, 1920), (1080, 1080), (1920, 1080), (1080, 1350)):
        assert "sigma=34" not in render._bg_chain(w, h)

    captured: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        captured.append(list(cmd))
        return FakePopen(cmd)

    src = tmp_path / "src.mp4"
    src.write_bytes(b"0" * 100)
    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(src, 0.0, 2.5, tmp_path / "out.mp4", mode="blur")

    assert "sigma=34" not in captured[0][captured[0].index("-filter_complex") + 1]


# ===========================================================================
# Feature 5 (1.5): _render_workers() boundaries
# ===========================================================================


def test_t2_1_5_01_render_workers_env_zero_or_negative_clamps_to_1(monkeypatch: pytest.MonkeyPatch):
    for raw in ("0", "-3"):
        monkeypatch.setenv("VERTCUT_RENDER_WORKERS", raw)
        assert pipeline._render_workers() == 1


def test_t2_1_5_02_render_workers_env_above_8_clamps_to_8(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_RENDER_WORKERS", "64")
    assert pipeline._render_workers() == 8


def test_t2_1_5_03_render_workers_env_non_numeric_falls_back_to_auto(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VERTCUT_RENDER_WORKERS", "many")
    with mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=9):
        assert pipeline._render_workers() == 3


def test_t2_1_5_04_render_workers_cpu_count_none_fallback(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    with mock.patch.object(pipeline.os, "cpu_count", return_value=None):
        with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"):
            assert pipeline._render_workers() == 1
        with mock.patch.object(render, "hw_encoder", return_value=None):
            assert pipeline._render_workers() == 1


def test_t2_1_5_05_render_workers_gpu_very_high_cpu_still_capped_at_2(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    with mock.patch.object(render, "hw_encoder", return_value="h264_nvenc"), \
         mock.patch.object(pipeline.os, "cpu_count", return_value=128):
        assert pipeline._render_workers() == 2


# ===========================================================================
# Feature 6 (1.6): reframe.py boundaries
# ===========================================================================


def test_t2_1_6_01_detect_facecam_with_info_zero_dimensions_returns_none(media_assets: Dict[str, Path]):
    with mock.patch.object(utils, "probe", side_effect=AssertionError("must not probe")):
        assert reframe.detect_facecam(media_assets["src_mp4"], 0.0, 2.0, info={"width": 0, "height": 0}) is None


def test_t2_1_6_02_build_crop_path_with_info_on_nonexistent_file_returns_none(tmp_path: Path):
    info = {"width": 1280, "height": 720, "duration": 5.0, "fps": 30.0, "has_audio": True}
    with mock.patch.object(utils, "probe", side_effect=AssertionError("must not probe")):
        assert reframe.build_crop_path(tmp_path / "missing.mp4", 0.0, 2.0, info=info) is None


def test_t2_1_6_03_detect_facecam_no_faces_returns_none(media_assets: Dict[str, Path]):
    info = {"width": 640, "height": 360, "duration": 4.0, "fps": 15.0, "has_audio": True}
    assert reframe.detect_facecam(media_assets["blue_mp4"], 0.0, 2.0, info=info) is None


def test_t2_1_6_04_build_crop_path_no_faces_returns_center_crop_with_coverage_0(media_assets: Dict[str, Path]):
    info = {"width": 640, "height": 360, "duration": 4.0, "fps": 15.0, "has_audio": True}
    res = reframe.build_crop_path(media_assets["blue_mp4"], 0.0, 2.0, info=info)
    assert res is not None
    assert res["faces"] == 0
    assert res["coverage"] == 0.0
    assert res["crop_w"] > 0 and res["crop_h"] > 0


def test_t2_1_6_05_build_crop_path_explicit_max_width_override(media_assets: Dict[str, Path]):
    info = {"width": 640, "height": 360, "duration": 4.0, "fps": 15.0, "has_audio": True}
    res = reframe.build_crop_path(media_assets["src_mp4"], 0.0, 2.0, max_width=320, info=info)
    assert res is not None
    assert all(0.0 <= x <= 640.0 for x in res["x"])
    assert all(0.0 <= y <= 360.0 for y in res["y"])


# ===========================================================================
# Feature 7 (2.1a): Promo 14 settings & 7-point integration boundaries
# ===========================================================================


def test_t2_2_1a_01_promo_numeric_lower_bounds_exact_accepted():
    lows = {
        "promo_scale": 30,
        "promo_x": 0.0,
        "promo_y": 0.0,
        "promo_start_sec": 0.0,
        "promo_duration_sec": 0.5,
        "promo_period_sec": 2.0,
        "promo_audio_vol": 0,
        "promo_split_ratio": 0.4,
    }
    norm = pipeline.normalize_options(lows)
    cleaned = main._clean_clip_edit(main.ClipEdit(**lows))
    for k, v in lows.items():
        assert norm[k] == v
        assert cleaned[k] == v


def test_t2_2_1a_02_promo_numeric_upper_bounds_exact_accepted():
    highs = {
        "promo_scale": 100,
        "promo_x": 1.0,
        "promo_y": 1.0,
        "promo_start_sec": 7200.0,
        "promo_duration_sec": 300.0,
        "promo_period_sec": 600.0,
        "promo_audio_vol": 100,
        "promo_split_ratio": 0.85,
    }
    norm = pipeline.normalize_options(highs)
    cleaned = main._clean_clip_edit(main.ClipEdit(**highs))
    for k, v in highs.items():
        assert norm[k] == v
        assert cleaned[k] == v


def test_t2_2_1a_03_promo_out_of_range_values_clamp_consistently():
    cases = [
        ("promo_scale", 10, 30),
        ("promo_scale", 999, 100),
        ("promo_split_ratio", 0.1, 0.4),
        ("promo_split_ratio", 0.99, 0.85),
        ("promo_duration_sec", 0.1, 0.5),
        ("promo_duration_sec", 999.0, 300.0),
        ("promo_audio_vol", -5, 0),
        ("promo_audio_vol", 200, 100),
        ("promo_period_sec", 0.5, 2.0),
        ("promo_period_sec", 999.0, 600.0),
    ]
    for key, raw, expected in cases:
        assert composition.clamp_value(key, raw) == expected
        assert pipeline.normalize_options({key: raw})[key] == expected
        assert main._clean_clip_edit(main.ClipEdit(**{key: raw}))[key] == expected


def test_t2_2_1a_04_clip_edit_rejects_invalid_promo_choices_and_types_with_400(
    client, seed_project_and_clip
):
    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    bad_payloads = [
        {"promo_mode": "diagonal"},
        {"promo_timing": "never"},
        {"promo_key_color": "blue"},
        {"promo_fill": "stretch"},
        {"promo_pos": "corner"},
        {"promo_scale": "abc"},
    ]
    for payload in bad_payloads:
        resp = client.post(f"/api/clips/{clip['id']}/rerender", json=payload)
        assert resp.status_code in (400, 422), f"Expected 400/422 for {payload}, got {resp.status_code}"
        if not isinstance(payload.get("promo_scale"), str):
            assert resp.status_code == 400


def test_t2_2_1a_05_normalize_options_falls_back_gracefully_on_garbage_promo_values():
    norm = pipeline.normalize_options({
        "promo_mode": "bad",
        "promo_scale": "not_a_number",
        "promo_timing": 123,
        "promo_key_color": None,
        "promo_split_ratio": "oops",
    })
    assert norm["promo_mode"] == "overlay"
    assert norm["promo_scale"] == 60
    assert norm["promo_timing"] == "loop"
    assert norm["promo_key_color"] == "none"
    assert norm["promo_split_ratio"] == 0.7


# ===========================================================================
# Feature 8 (2.1b): Ad events key_color boundaries
# ===========================================================================


def test_t2_2_1b_01_normalize_events_invalid_key_color_falls_back_to_none():
    events = ads.normalize_events([
        {"asset": "a1", "kind": "overlay", "key_color": "magenta"},
        {"asset": "a2", "kind": "overlay", "key_color": None},
        {"asset": "a3", "kind": "overlay", "key_color": 123},
    ])
    assert [e["key_color"] for e in events] == ["none", "none", "none"]


def test_t2_2_1b_02_normalize_events_key_color_case_and_whitespace_insensitive():
    events = ads.normalize_events([
        {"asset": "a1", "kind": "overlay", "key_color": " GREEN "},
        {"asset": "a2", "kind": "overlay", "key_color": "Black"},
    ])
    assert [e["key_color"] for e in events] == ["green", "black"]


def test_t2_2_1b_03_render_clip_ad_event_key_color_none_emits_no_colorkey(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    seen: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        seen.append(list(cmd))
        return FakePopen(cmd)

    ev = {"id": "e1", "asset": "logo", "kind": "overlay", "start": 0.5, "duration": 2.0, "key_color": "none"}
    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(
            tmp_path / "src.mp4", 0.0, 4.0, tmp_path / "out.mp4",
            ad_events=[ev], ad_files={"logo": media_assets["alpha_png"]},
        )

    assert "colorkey=" not in seen[0][seen[0].index("-filter_complex") + 1]


def test_t2_2_1b_04_render_clip_ad_event_missing_key_color_emits_no_colorkey(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    seen: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        seen.append(list(cmd))
        return FakePopen(cmd)

    ev_legacy = {"id": "e1", "asset": "logo", "kind": "overlay", "start": 0.5, "duration": 2.0}
    ev_none = {**ev_legacy, "key_color": "none"}
    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(
            tmp_path / "src.mp4", 0.0, 4.0, tmp_path / "out1.mp4",
            ad_events=[ev_legacy], ad_files={"logo": media_assets["alpha_png"]},
        )
        render.render_clip(
            tmp_path / "src.mp4", 0.0, 4.0, tmp_path / "out2.mp4",
            ad_events=[ev_none], ad_files={"logo": media_assets["alpha_png"]},
        )

    g1 = seen[0][seen[0].index("-filter_complex") + 1]
    g2 = seen[1][seen[1].index("-filter_complex") + 1]
    assert "colorkey=" not in g1
    assert g1 == g2


def test_t2_2_1b_05_ad_event_replace_ignores_or_handles_key_color_cleanly(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "replace_kc.mp4"
    ev = {"id": "r1", "asset": "ad", "kind": "replace", "start": 1.0, "duration": 1.5, "key_color": "green"}
    render.render_clip(
        media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop",
        ad_events=[ev], ad_files={"ad": media_assets["red_mp4"]},
    )
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920 and v["pix_fmt"] == "yuv420p"


# ===========================================================================
# Feature 9 (2.2): GIF support & deterministic random boundaries
# ===========================================================================


def test_t2_2_2_01_add_file_rejects_corrupt_gif_and_api_returns_400(
    client, media_assets: Dict[str, Path]
):
    with pytest.raises(ValueError):
        ads.add_file("bad.gif", media_assets["corrupt_gif"])

    with open(media_assets["corrupt_gif"], "rb") as fh:
        resp = client.post("/api/ads", files={"file": ("bad.gif", fh, "image/gif")})
    assert resp.status_code == 400


def test_t2_2_2_02_add_file_single_frame_static_gif(media_assets: Dict[str, Path]):
    asset = ads.add_file("static.gif", media_assets["static_gif"])
    assert asset["kind"] == "image"
    assert asset["frames"] == 1
    assert asset["animated"] is False


def test_t2_2_2_03_add_file_oversized_gif_over_max_image_bytes_rejected(
    client, media_assets: Dict[str, Path], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(ads, "MAX_IMAGE_BYTES", 100)
    with pytest.raises(ValueError):
        ads.add_file("big.gif", media_assets["anim_gif"])

    with open(media_assets["anim_gif"], "rb") as fh:
        resp = client.post("/api/ads", files={"file": ("big.gif", fh, "image/gif")})
    assert resp.status_code == 400


def test_t2_2_2_04_pick_promo_asset_random_empty_library_or_only_static_returns_none(
    media_assets: Dict[str, Path]
):
    pick_fn = getattr(ads, "pick_promo_asset")
    assert pick_fn("random", "clip_1") is None

    ads.add_file("s.png", media_assets["alpha_png"])
    ads.add_file("sg.gif", media_assets["static_gif"])
    ads.add_text("PROMO")
    assert pick_fn("random", "clip_1") is None


def test_t2_2_2_05_pick_promo_asset_unknown_or_empty_id_returns_none(media_assets: Dict[str, Path]):
    ads.add_file("anim.gif", media_assets["anim_gif"])
    pick_fn = getattr(ads, "pick_promo_asset")
    assert pick_fn("", "clip_1") is None
    assert pick_fn("nonexistent_id_12345", "clip_1") is None


# ===========================================================================
# Feature 10 (2.3): timeline.py promo_windows & map_windows_to_base boundaries
# ===========================================================================


def test_t2_2_3_01_promo_windows_zero_or_negative_duration_returns_empty():
    fn = getattr(timeline, "promo_windows")
    for timing in ("loop", "start", "periodic", "end"):
        assert fn(timing, duration=0.0, start=0.0, length=4.0, period=10.0) == []
        assert fn(timing, duration=-5.0, start=0.0, length=4.0, period=10.0) == []


def test_t2_2_3_02_promo_windows_start_beyond_duration_returns_empty():
    fn = getattr(timeline, "promo_windows")
    assert fn("start", duration=10.0, start=12.0, length=4.0, period=20.0) == []
    assert fn("start", duration=10.0, start=10.0, length=4.0, period=20.0) == []


def test_t2_2_3_03_promo_windows_end_when_length_exceeds_duration():
    fn = getattr(timeline, "promo_windows")
    assert fn("end", duration=3.0, start=0.0, length=10.0, period=20.0) == [(0.0, 3.0)]


def test_t2_2_3_04_promo_windows_periodic_tiny_or_zero_period_safe():
    fn = getattr(timeline, "promo_windows")
    wins = fn("periodic", duration=10.0, start=0.0, length=2.0, period=1.0)
    assert len(wins) >= 1 and len(wins) <= 50
    for a, b in wins:
        assert 0.0 <= a < b <= 10.0
    wins_zero = fn("periodic", duration=10.0, start=0.0, length=2.0, period=0.0)
    assert len(wins_zero) <= 50
    for a, b in wins_zero:
        assert 0.0 <= a < b <= 10.0


def test_t2_2_3_05_map_windows_to_base_empty_inserts_or_window_inside_insert():
    map_fn = getattr(timeline, "map_windows_to_base")
    assert map_fn([(1.0, 4.0), (6.0, 8.0)], []) == [(1.0, 4.0), (6.0, 8.0)]

    inserts = [{"at": 4.0, "final_start": 4.0, "duration": 3.0}]
    inside = map_fn([(4.5, 6.5)], inserts)
    assert inside == []


# ===========================================================================
# Feature 11 (2.4a): render.py promo overlay boundaries
# ===========================================================================


def test_t2_2_4a_01_promo_missing_file_on_disk_gracefully_ignored(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "missing_promo.mp4"
    promo = {
        "path": tmp_path / "ghost_promo.mp4",
        "mode": "overlay",
        "is_image": False,
        "animated": False,
        "has_audio": False,
        "scale": 60,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="blur", promo=promo)
    assert float(ffprobe_json(out)["format"]["duration"]) == pytest.approx(3.0, abs=0.3)


def test_t2_2_4a_02_promo_empty_windows_skips_overlay_cleanly(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "empty_windows.mp4"
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 60,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="blur", promo=promo)
    assert float(ffprobe_json(out)["format"]["duration"]) == pytest.approx(3.0, abs=0.3)


def test_t2_2_4a_03_promo_audio_vol_0_on_video_with_audio_emits_no_amix(
    tmp_path: Path, media_assets: Dict[str, Path]
):
    seen: List[List[str]] = []

    def fake_popen(cmd, **_kw):
        seen.append(list(cmd))
        return FakePopen(cmd)

    promo = {
        "path": media_assets["red_mp4"],
        "mode": "overlay",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    with mock.patch.object(render, "probe", return_value={
        "width": 1280, "height": 720, "duration": 10.0, "fps": 30.0, "has_audio": True,
    }), \
         mock.patch.object(render, "_measure_loudness", return_value=None), \
         mock.patch.object(render, "hw_encoder", return_value=None), \
         mock.patch.object(render, "hw_decode", return_value=None), \
         mock.patch.object(render.subprocess, "Popen", side_effect=fake_popen):
        render.render_clip(tmp_path / "src.mp4", 0.0, 3.0, tmp_path / "out.mp4", promo=promo)

    graph = seen[0][seen[0].index("-filter_complex") + 1]
    assert "amix=" not in graph


def test_t2_2_4a_04_promo_audio_vol_100_on_gif_or_silent_video_no_crash(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "gif_vol100.mp4"
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 50,
        "pos": "center",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 100,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="blur", promo=promo)
    assert ffprobe_json(out)["format"]["duration"]


def test_t2_2_4a_05_promo_overlay_custom_xy_extremes_0_and_1(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    for label, x, y in (("zero", 0.0, 0.0), ("one", 1.0, 1.0)):
        out = tmp_path / f"custom_{label}.mp4"
        promo = {
            "path": media_assets["alpha_png"],
            "mode": "overlay",
            "is_image": True,
            "animated": False,
            "has_audio": False,
            "scale": 40,
            "pos": "custom",
            "x": x,
            "y": y,
            "key_color": "none",
            "windows": [(0.0, 2.5)],
            "audio_vol": 0,
        }
        render.render_clip(media_assets["src_mp4"], 0.0, 2.5, out, aspect="9:16", mode="blur", promo=promo)
        v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
        assert v["width"] == 1080 and v["height"] == 1920


# ===========================================================================
# Feature 12 (2.4b): render.py split_bottom boundaries
# ===========================================================================


def test_t2_2_4b_01_split_bottom_ratio_extremes_0_4_and_0_85(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, extract_frame_rgb
):
    for ratio, top_y, bot_y in ((0.4, 300, 1500), (0.85, 300, 1800)):
        out = tmp_path / f"split_{ratio}.mp4"
        promo = {
            "path": media_assets["red_mp4"],
            "mode": "split_bottom",
            "is_image": False,
            "animated": False,
            "has_audio": True,
            "fill": "cover",
            "split_ratio": ratio,
            "key_color": "none",
            "windows": [(0.0, 3.0)],
            "audio_vol": 0,
        }
        render.render_clip(media_assets["blue_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop", promo=promo)
        v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
        assert v["width"] == 1080 and v["height"] == 1920
        _, _, b_top = extract_frame_rgb(out, 1.0, 540, top_y)
        r_bot, _, _ = extract_frame_rgb(out, 1.0, 540, bot_y)
        assert b_top > 150 and r_bot > 150


def test_t2_2_4b_02_split_bottom_portrait_and_square_main_aspect(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "split_square.mp4"
    promo = {
        "path": media_assets["red_mp4"],
        "mode": "split_bottom",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["square_mp4"], 0.0, 3.0, out, aspect="1:1", mode="crop", promo=promo)
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1080


def test_t2_2_4b_03_split_bottom_with_static_png_promo(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "split_png.mp4"
    promo = {
        "path": media_assets["asym_png"],
        "mode": "split_bottom",
        "is_image": True,
        "animated": False,
        "has_audio": False,
        "fill": "contain",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="blur", promo=promo)
    info = ffprobe_json(out)
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.3)


def test_t2_2_4b_04_split_bottom_on_silent_main_video_with_promo_audio(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "split_silent_main.mp4"
    promo = {
        "path": media_assets["red_mp4"],
        "mode": "split_bottom",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 80,
    }
    render.render_clip(media_assets["blue_silent_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop", promo=promo)
    info = ffprobe_json(out)
    assert any(s["codec_type"] == "video" for s in info["streams"])
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.3)


def test_t2_2_4b_05_split_bottom_with_colorkey_green_still_renders_cleanly(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "split_green_key.mp4"
    promo = {
        "path": media_assets["green_gif"],
        "mode": "split_bottom",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "green",
        "windows": [(0.0, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(media_assets["blue_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop", promo=promo)
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920 and v["pix_fmt"] == "yuv420p"


# ===========================================================================
# Feature 13 (2.5): promo_plan, rerender_clip, /ad-timeline boundaries
# ===========================================================================


def test_t2_2_5_01_promo_plan_empty_or_disabled_or_missing_asset_returns_none(
    media_assets: Dict[str, Path]
):
    asset = ads.add_file("anim.gif", media_assets["anim_gif"])
    plan_fn = getattr(composition, "promo_plan")
    assert plan_fn("c1", {"ads_enabled": True, "promo_footage": ""}, 10.0) is None
    assert plan_fn("c1", {"ads_enabled": False, "promo_footage": asset["id"]}, 10.0) is None
    assert plan_fn("c1", {"ads_enabled": True, "promo_footage": "deleted_id"}, 10.0) is None


def test_t2_2_5_02_ad_timeline_404_on_unknown_clip(client):
    assert client.get("/api/clips/nonexistent_clip/ad-timeline").status_code == 404


def test_t2_2_5_03_rerender_rejects_deleted_clip_404_and_invalid_promo_400(
    client, seed_project_and_clip
):
    assert client.post("/api/clips/nonexistent_clip/rerender", json={}).status_code == 404
    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    bad = client.post(f"/api/clips/{clip['id']}/rerender", json={"promo_mode": "bad"})
    assert bad.status_code == 400


def test_t2_2_5_04_rerender_in_segments_mode_rejected(seed_project_and_clip):
    _proj, clip = seed_project_and_clip(
        source_key="src_mp4", start=0.0, end=4.0, settings={"segments": True}
    )
    with pytest.raises(RuntimeError, match="экономном режиме"):
        pipeline.rerender_clip(clip["id"], {"promo_mode": "overlay"})


def test_t2_2_5_05_promo_plan_with_corrupt_or_zero_duration_returns_none(media_assets: Dict[str, Path]):
    asset = ads.add_file("anim.gif", media_assets["anim_gif"])
    plan_fn = getattr(composition, "promo_plan")
    assert plan_fn("c1", {"ads_enabled": True, "promo_footage": asset["id"]}, 0.0) is None
    assert plan_fn("c1", {"ads_enabled": True, "promo_footage": asset["id"]}, -2.0) is None


# ===========================================================================
# Feature 14 (2.6): Clip Editor UI & Cache-Busting boundaries
# ===========================================================================


def test_t2_2_6_01_promo_mode_custom_coords_visibility_or_disable_logic():
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    editor_block = _extract_js_block(app_js, "function openEditor(", "function closeModal(")
    assert "promo_pos" in editor_block and "custom" in editor_block
    assert "promo_x" in editor_block and "promo_y" in editor_block
    assert "promo_fill" in editor_block and "promo_split_ratio" in editor_block
    assert "split_bottom" in editor_block


def test_t2_2_6_02_ad_input_accepts_gif_and_mkv_m4v():
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    m = re.search(r'id="edAdInput"[^>]*accept="([^"]+)"', app_js)
    assert m is not None, "Missing #edAdInput accept attribute"
    accept = m.group(1).lower()
    assert ".gif" in accept or "image/gif" in accept or "image/*" in accept
    assert "video/" in accept or ".mp4" in accept


def test_t2_2_6_03_all_promo_inputs_have_non_empty_russian_hints(client):
    schema = client.get("/api/composition/schema").json()
    by_key = {s["key"]: s for s in schema["settings"]}
    cyrillic = re.compile(r"[а-яА-ЯёЁ]")
    for key, item in by_key.items():
        if key.startswith("promo_"):
            assert cyrillic.search(item["label"]), f"Missing Russian label for {key}"
            assert cyrillic.search(item["hint"]), f"Missing Russian hint for {key}"


def test_t2_2_6_04_ui_escapes_asset_names_with_html_special_chars():
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    editor_block = _extract_js_block(app_js, "function openEditor(", "function closeModal(")
    assert "esc(" in editor_block
    # Promo asset options must escape asset name/title when constructing HTML
    promo_idx = editor_block.find("Рекламный футаж")
    assert promo_idx != -1
    assert "esc(" in editor_block[promo_idx - 200 : promo_idx + 5000]


def test_t2_2_6_05_static_assets_served_with_no_cache_header(client):
    for path in ("/", "/static/app.js", "/static/styles.css", "/static/styles-light.css"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("cache-control") == "no-cache, must-revalidate"


# ===========================================================================
# Feature 15 (Docs): Project Documentation boundaries
# ===========================================================================


def test_t2_2_7_01_composition_doc_units_table_complete_for_promo():
    text = (REPO_ROOT / "docs" / "COMPOSITION.md").read_text(encoding="utf-8")
    assert "promo_scale" in text and "30" in text and "100" in text
    assert "promo_split_ratio" in text and "0.4" in text and "0.85" in text
    assert "promo_audio_vol" in text


def test_t2_2_7_02_changelog_preserves_historical_versions():
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for marker in ("## Unreleased", "1.4.1", "1.4.0", "1.0.0"):
        assert marker in text, f"Missing historical section {marker} in CHANGELOG.md"


def test_t2_2_7_03_project_context_preserves_architecture_tree():
    text = (REPO_ROOT / "PROJECT_CONTEXT.md").read_text(encoding="utf-8")
    for mod in ("vertcut/", "web/", "tests/", "composition.py", "render.py", "ads.py"):
        assert mod in text, f"Missing module reference {mod} in PROJECT_CONTEXT.md"


def test_t2_2_7_04_no_leftover_conflict_markers_in_docs():
    for rel in ("docs/COMPOSITION.md", "CHANGELOG.md", "PROJECT_CONTEXT.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for marker in ("<<<<<<<", "=======", ">>>>>>>"):
            assert marker not in text, f"Conflict marker {marker} found in {rel}"


def test_t2_2_7_05_docs_mention_clip_editor_only_promo_constraint():
    comp = (REPO_ROOT / "docs" / "COMPOSITION.md").read_text(encoding="utf-8")
    ctx = (REPO_ROOT / "PROJECT_CONTEXT.md").read_text(encoding="utf-8")
    combined = (comp + "\n" + ctx).lower()
    assert "редактор" in combined
    assert "футаж" in combined or "promo" in combined
