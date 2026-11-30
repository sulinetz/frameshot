"""Tier 3 E2E Tests: Cross-Feature Pairwise Combinations (16 tests)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

import pytest

from vertcut import ads, composition, pipeline, reframe, render, subtitles, timeline, utils

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_t3_01_pair_split_bottom_with_layout_adhd(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "pair_adhd_split.mp4"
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
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert v["width"] == 1080 and v["height"] == 1920
    assert a["codec_name"] == "aac"


def test_t3_02_pair_promo_overlay_with_ad_events_and_key_color(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "pair_dual_colorkey.mp4"
    ev = {
        "id": "e1",
        "asset": "g_png",
        "kind": "overlay",
        "start": 0.2,
        "duration": 2.5,
        "x": 0.05,
        "y": 0.05,
        "w": 0.3,
        "h": 0.2,
        "opacity": 1.0,
        "anim_in": "none",
        "anim_out": "none",
        "anim_dur": 0.0,
        "z": 0,
        "key_color": "green",
    }
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "black",
        "windows": [(0.5, 3.0)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["blue_mp4"], 0.0, 3.5, out, aspect="9:16", mode="crop",
            ad_events=[ev], ad_files={"g_png": media_assets["green_png"]}, promo=promo,
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "colorkey=0x00FF00" in graph
    assert "colorkey=0x000000" in graph
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t3_03_pair_speed_replace_inserts_and_promo_periodic(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    speed = 1.1
    base_dur = 4.0 / speed
    insert_dur = 2.0
    total_dur = base_dur + insert_dur
    windows = getattr(timeline, "promo_windows")(
        "periodic", duration=total_dur, start=0.3, length=1.0, period=2.5
    )
    assert all(0.0 <= a < b <= total_dur for a, b in windows)

    out = tmp_path / "pair_speed_replace_periodic.mp4"
    ev = {"id": "r1", "asset": "ad_vid", "kind": "replace", "start": 2.0, "duration": insert_dur}
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": windows,
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["src_mp4"], 0.0, 4.0, out, aspect="9:16", mode="crop",
            speed=speed, ad_events=[ev], ad_files={"ad_vid": media_assets["red_mp4"]}, promo=promo,
        )

    actual_dur = float(ffprobe_json(out)["format"]["duration"])
    assert actual_dur == pytest.approx(total_dur, abs=0.35)
    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "between(t," in graph


def test_t3_04_pair_promo_audio_with_music_and_adhd_bottom_volume(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "pair_multi_audio.mp4"
    promo = {
        "path": media_assets["red_mp4"],  # 12s promo
        "mode": "overlay",
        "is_image": False,
        "animated": False,
        "has_audio": True,
        "scale": 40,
        "pos": "top",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.0, 3.0)],
        "audio_vol": 60,
    }
    render.render_clip(
        media_assets["src_mp4"], 0.0, 3.0, out,
        aspect="9:16", mode="crop", layout="adhd", split_ratio=0.5,
        bg_path=media_assets["red_mp4"], adhd_bottom_volume=0.2,
        music_path=media_assets["music_m4a"], music_volume=0.1,
        promo=promo,
    )
    info = ffprobe_json(out)
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert a["codec_name"] == "aac"
    assert int(a["channels"]) == 2
    assert int(a["sample_rate"]) == 48000
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.3)


def test_t3_05_pair_hw_decode_with_promo_gif_and_video(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    getattr(render, "_HW_DECODE_CACHE").clear()

    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "pair_hwdec_promo.mp4"
    ev = {"id": "e1", "asset": "ad_v", "kind": "overlay", "start": 0.2, "duration": 1.5}
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(1.0, 3.0)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        res = render.render_clip(
            media_assets["src_mp4"], 0.0, 3.5, out, aspect="9:16", mode="blur",
            ad_events=[ev], ad_files={"ad_v": media_assets["wide_red_mp4"]}, promo=promo,
        )

    assert res["path"] == out and out.is_file()
    if getattr(render, "hw_decode")() == "cuda":
        cmd = seen_cmds[0]
        assert cmd.count("-hwaccel") == 1
        assert cmd.index("-hwaccel") < cmd.index("-i")
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t3_06_pair_split_bottom_with_jump_cuts_and_cut_zoom(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "pair_split_jump_cuts.mp4"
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
        media_assets["src_mp4"], 0.0, 4.0, out, aspect="9:16", mode="crop",
        segments=[(0.0, 1.5), (2.5, 4.0)], cut_zoom=True, promo=promo,
    )
    info = ffprobe_json(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.35)


def test_t3_07_pair_split_bottom_with_replace_ad_insert(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    out = tmp_path / "pair_split_replace.mp4"
    ev = {"id": "r1", "asset": "ad_vid", "kind": "replace", "start": 1.5, "duration": 2.0}
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "split_bottom",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "fill": "cover",
        "split_ratio": 0.7,
        "key_color": "none",
        "windows": [(0.0, 1.5), (1.5, 3.0)],
        "audio_vol": 0,
    }
    render.render_clip(
        media_assets["src_mp4"], 0.0, 3.0, out, aspect="9:16", mode="crop",
        ad_events=[ev], ad_files={"ad_vid": media_assets["red_mp4"]}, promo=promo,
    )
    info = ffprobe_json(out)
    assert float(info["format"]["duration"]) == pytest.approx(5.0, abs=0.35)


def test_t3_08_pair_split_bottom_with_ass_subtitles_and_hook(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    ass_text = subtitles.build_ass(
        [{"word": "HELLO", "start": 0.2, "end": 1.2}, {"word": "WORLD", "start": 1.3, "end": 2.5}],
        0.0, 3.0, hook="TEST HOOK",
    )
    ass_path = tmp_path / "clip.ass"
    ass_path.write_text(ass_text, encoding="utf-8")

    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "pair_split_ass.mp4"
    promo = {
        "path": media_assets["red_mp4"],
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
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["src_mp4"], 0.0, 3.0, out, ass_path=ass_path,
            aspect="9:16", mode="crop", promo=promo,
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert graph.index("vstack=inputs=2") < graph.index("ass=filename=")
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t3_09_pair_random_gif_promo_via_composition_and_rerender(
    seed_project_and_clip, media_assets: Dict[str, Path], ffprobe_json
):
    ads.add_file("s.png", media_assets["alpha_png"])
    gif = ads.add_file("g1.gif", media_assets["anim_gif"])
    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=3.5)

    plan_fn = getattr(composition, "promo_plan")
    p1 = plan_fn(clip["id"], {"ads_enabled": True, "promo_footage": "random"}, 3.5)
    p2 = plan_fn(clip["id"], {"ads_enabled": True, "promo_footage": "random"}, 3.5)
    assert p1 is not None and p2 is not None
    assert p1["asset"]["id"] == p2["asset"]["id"] == gif["id"]

    updated = pipeline.rerender_clip(clip["id"], {"promo_footage": "random", "promo_mode": "overlay"})
    assert updated["status"] == "ready"
    v = next(s for s in ffprobe_json(Path(updated["path"]))["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t3_10_pair_bg_chain_blur_with_promo_overlay_and_subtitles(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json
):
    ass_text = subtitles.build_ass([{"word": "BLUR", "start": 0.2, "end": 2.0}], 0.0, 3.0, hook="TOP")
    ass_path = tmp_path / "blur.ass"
    ass_path.write_text(ass_text, encoding="utf-8")

    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    out = tmp_path / "pair_blur_ov_ass.mp4"
    promo = {
        "path": media_assets["anim_gif"],
        "mode": "overlay",
        "is_image": True,
        "animated": True,
        "has_audio": False,
        "scale": 50,
        "pos": "bottom",
        "x": 0.5,
        "y": 0.5,
        "key_color": "none",
        "windows": [(0.2, 2.5)],
        "audio_vol": 0,
    }
    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        render.render_clip(
            media_assets["src_mp4"], 0.0, 3.0, out, ass_path=ass_path,
            aspect="9:16", mode="blur", promo=promo,
        )

    graph = seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "gblur=sigma=8.5" in graph
    assert graph.index("gblur=sigma=8.5") < graph.index("between(t,") < graph.index("ass=filename=")
    v = next(s for s in ffprobe_json(out)["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920


def test_t3_11_pair_make_preview_after_split_bottom_render(
    seed_project_and_clip, isolated_env: Dict[str, Path], media_assets: Dict[str, Path], ffprobe_json
):
    gif = ads.add_file("p.gif", media_assets["anim_gif"])
    proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=3.5)
    updated = pipeline.rerender_clip(
        clip["id"],
        {"promo_footage": gif["id"], "promo_mode": "split_bottom", "promo_split_ratio": 0.7},
    )
    assert updated["status"] == "ready"
    clip_path = Path(updated["path"])
    prev_path = isolated_env["projects_dir"] / proj["id"] / "previews" / f"{clip['id']}.mp4"
    assert clip_path.is_file() and prev_path.is_file()

    vc = next(s for s in ffprobe_json(clip_path)["streams"] if s["codec_type"] == "video")
    vp = next(s for s in ffprobe_json(prev_path)["streams"] if s["codec_type"] == "video")
    assert (vc["width"], vc["height"]) == (1080, 1920)
    assert (vp["width"], vp["height"]) == (540, 960)


def test_t3_12_pair_reframe_single_probe_with_adhd_and_promo(
    seed_project_and_clip, isolated_env: Dict[str, Path], media_assets: Dict[str, Path]
):
    gif = ads.add_file("p.gif", media_assets["anim_gif"])
    proj, clip = seed_project_and_clip(
        source_key="src_mp4", start=0.0, end=3.5,
        project_options={"mode": "auto", "layout": "adhd", "subtitles": False},
    )
    workdir = isolated_env["projects_dir"] / proj["id"]
    source = Path(proj["source"])

    probe_calls: List[Path] = []
    real_probe = utils.probe

    def spy_probe(p):
        probe_calls.append(Path(p))
        return real_probe(p)

    crop_infos: List[Any] = []
    real_crop = reframe.build_crop_path

    def spy_crop(*args, **kwargs):
        crop_infos.append(kwargs.get("info"))
        return real_crop(*args, **kwargs)

    settings = {**clip["settings"], "promo_footage": gif["id"], "promo_mode": "split_bottom"}
    with mock.patch.object(pipeline.utils, "probe", side_effect=spy_probe), \
         mock.patch.object(reframe, "build_crop_path", side_effect=spy_crop):
        pipeline._render_one(source, workdir, clip, settings)

    src_probes = [p for p in probe_calls if p.resolve() == source.resolve()]
    assert len(src_probes) <= 1
    assert len(crop_infos) == 1 and isinstance(crop_infos[0], dict)
    assert (workdir / "clips" / "clip_01.mp4").is_file()


def test_t3_13_pair_schema_ui_and_clip_edit_validation_parity(
    client, seed_project_and_clip, wait_clip_ready
):
    schema = client.get("/api/composition/schema").json()
    by_key = {s["key"]: s for s in schema["settings"]}
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    ui_promo_keys = set(re.findall(r'data-schema=["\'](promo_[a-z0-9_]+)["\']', app_js))
    assert ui_promo_keys, "Expected data-schema promo_* bindings in web/app.js"
    for k in ui_promo_keys:
        assert k in by_key, f"UI data-schema={k} missing in /api/composition/schema"

    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    scale_spec = by_key["promo_scale"]
    ok = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={"promo_scale": int(scale_spec["max"]) + 50},
    )
    assert ok.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["settings"]["promo_scale"] == int(scale_spec["max"])

    bad = client.post(f"/api/clips/{clip['id']}/rerender", json={"promo_mode": "invalid_choice"})
    assert bad.status_code == 400


def test_t3_14_pair_ad_timeline_api_with_speed_cuts_replace_and_promo(
    client, seed_project_and_clip, media_assets: Dict[str, Path]
):
    with open(media_assets["red_mp4"], "rb") as fh:
        vid_id = client.post("/api/ads", files={"file": ("ad.mp4", fh, "video/mp4")}).json()["asset"]["id"]
    with open(media_assets["green_png"], "rb") as fh:
        png_id = client.post("/api/ads", files={"file": ("g.png", fh, "image/png")}).json()["asset"]["id"]

    words = [
        {"word": "one", "start": 0.2, "end": 0.7},
        {"word": "two", "start": 3.2, "end": 3.8},
    ]
    _proj, clip = seed_project_and_clip(
        source_key="long_mp4", start=0.0, end=5.0, words=words,
        settings={
            "jump_cuts": True,
            "speed": 1.05,
            "ads_enabled": True,
            "ad_events": [
                {"id": "ins1", "asset": vid_id, "kind": "replace", "start": 1.0, "duration": 1.5},
                {"id": "ov1", "asset": png_id, "kind": "overlay", "start": 0.3, "duration": 1.0, "key_color": "green"},
            ],
            "promo_footage": vid_id,
            "promo_mode": "overlay",
            "promo_timing": "end",
            "promo_duration_sec": 1.5,
        },
    )
    resp = client.get(f"/api/clips/{clip['id']}/ad-timeline")
    assert resp.status_code == 200
    data = resp.json()
    dur = float(data["duration"])
    assert len(data["promo_windows"]) == 1
    ws, we = data["promo_windows"][0]
    assert 0.0 <= ws < we <= dur + 1e-6


def test_t3_15_pair_render_workers_and_hw_decode_with_loudness(
    tmp_path: Path, media_assets: Dict[str, Path], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("VERTCUT_RENDER_WORKERS", raising=False)
    monkeypatch.setenv("VERTCUT_HW_DECODE", "auto")
    getattr(render, "_HW_DECODE_CACHE").clear()

    workers = pipeline._render_workers()
    if render.hw_encoder():
        assert 1 <= workers <= 2
    else:
        assert 1 <= workers <= 3

    seen_loud: List[List[str]] = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        if any("loudnorm" in str(x) for x in cmd):
            seen_loud.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    out = tmp_path / "pair_workers_hw.mp4"
    with mock.patch.object(render.subprocess, "run", side_effect=spy_run):
        res = render.render_clip(media_assets["src_mp4"], 0.0, 2.5, out, aspect="9:16", mode="blur")

    assert seen_loud and "-vn" in seen_loud[0] and "-sn" in seen_loud[0] and "-dn" in seen_loud[0]
    assert "hw_decode" in res and res["encoder"] in ("h264_nvenc", "h264_qsv", "h264_videotoolbox", "libx264")


def test_t3_16_pair_ads_enabled_false_disables_both_ad_events_and_promo(
    seed_project_and_clip, media_assets: Dict[str, Path]
):
    gif = ads.add_file("g.gif", media_assets["anim_gif"])
    png = ads.add_file("p.png", media_assets["alpha_png"])
    settings = {
        "ads_enabled": False,
        "ad_events": [{"id": "e1", "asset": png["id"], "kind": "overlay", "start": 0.5, "duration": 2.0}],
        "promo_footage": gif["id"],
        "promo_mode": "overlay",
    }
    layers = {l["name"]: l for l in composition.layers(settings)}
    assert layers["ads"]["active"] is False
    assert getattr(composition, "promo_plan")("c1", settings, 4.0) is None

    _proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=3.5, settings=settings)
    seen_cmds: List[List[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    with mock.patch.object(render.subprocess, "Popen", side_effect=spy_popen):
        updated = pipeline.rerender_clip(clip["id"], settings)
    assert updated["status"] == "ready"
    assert seen_cmds[0].count("-i") == 1
