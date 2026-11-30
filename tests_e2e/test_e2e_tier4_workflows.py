"""Tier 4 E2E Tests: Real-World Application Workflows (9 full end-to-end scenarios)."""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from typing import Dict

import pytest

from vertcut import ads, composition, db, render

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_t4_01_e2e_upload_gif_promo_overlay_chromakey_rerender_and_preview(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    isolated_env: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
    extract_frame_rgb,
):
    with open(media_assets["green_gif"], "rb") as fh:
        up = client.post("/api/ads", files={"file": ("green_anim.gif", fh, "image/gif")})
    assert up.status_code == 200
    asset = up.json()["asset"]
    assert asset["animated"] is True
    gif_id = asset["id"]

    file_resp = client.get(f"/api/ads/{gif_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"].startswith("image/gif")

    proj, clip = seed_project_and_clip(source_key="blue_mp4", start=0.0, end=4.0)
    resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={
            "mode": "crop",
            "promo_footage": gif_id,
            "promo_mode": "overlay",
            "promo_key_color": "green",
            "promo_timing": "start",
            "promo_start_sec": 0.5,
            "promo_duration_sec": 3.0,
            "promo_pos": "center",
            "promo_scale": 50,
        },
    )
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    out_path = Path(done["path"])
    info = ffprobe_json(out_path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert v["width"] == 1080 and v["height"] == 1920
    assert v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p"
    assert a["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.35)

    workdir = isolated_env["projects_dir"] / proj["id"]
    prev_path = workdir / "previews" / f"{clip['id']}.mp4"
    thumb_path = workdir / "thumbs" / f"{clip['id']}.jpg"
    assert prev_path.is_file() and thumb_path.is_file()
    vp = next(s for s in ffprobe_json(prev_path)["streams"] if s["codec_type"] == "video")
    assert (vp["width"], vp["height"]) == (540, 960)

    # At t=1.5s: center has red square from green_gif, outer border is keyed to blue background
    r_c, g_c, b_c = extract_frame_rgb(out_path, 1.5, 540, 960)
    assert r_c > 150 and g_c < 100 and b_c < 100, f"Expected red center, got {(r_c, g_c, b_c)}"
    r_b, g_b, b_b = extract_frame_rgb(out_path, 1.5, 340, 760)
    assert b_b > 140 and g_b < 90, f"Expected keyed blue border, got {(r_b, g_b, b_b)}"


def test_t4_02_e2e_upload_video_promo_split_bottom_with_audio_and_style(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    isolated_env: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
    extract_frame_rgb,
):
    with open(media_assets["red_mp4"], "rb") as fh:
        up = client.post("/api/ads", files={"file": ("red_12s.mp4", fh, "video/mp4")})
    assert up.status_code == 200
    vid_id = up.json()["asset"]["id"]

    proj, clip = seed_project_and_clip(source_key="blue_mp4", start=0.0, end=4.0)
    resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={
            "mode": "crop",
            "promo_footage": vid_id,
            "promo_mode": "split_bottom",
            "promo_split_ratio": 0.7,
            "promo_fill": "cover",
            "promo_audio_vol": 50,
            "hflip": True,
            "look": "cinematic",
        },
    )
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    out_path = Path(done["path"])
    info = ffprobe_json(out_path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.35)
    assert any(s["codec_type"] == "audio" for s in info["streams"])

    r_top, _g_top, b_top = extract_frame_rgb(out_path, 1.5, 540, 400)
    r_bot, _g_bot, b_bot = extract_frame_rgb(out_path, 1.5, 540, 1650)
    assert b_top > 130 and r_top < 90
    assert r_bot > 140 and b_bot < 90

    prev_path = isolated_env["projects_dir"] / proj["id"] / "previews" / f"{clip['id']}.mp4"
    assert prev_path.is_file()


def test_t4_03_e2e_split_bottom_over_adhd_layout_with_music(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    isolated_env: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
    frame_mean_luma,
):
    with open(media_assets["anim_gif"], "rb") as fh:
        gif_id = client.post("/api/ads", files={"file": ("ad.gif", fh, "image/gif")}).json()["asset"]["id"]

    proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    workdir = isolated_env["projects_dir"] / proj["id"]
    shutil.copyfile(media_assets["red_mp4"], workdir / "adhd_bottom.mp4")
    shutil.copyfile(media_assets["music_m4a"], workdir / "music.m4a")

    resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={
            "mode": "crop",
            "layout": "adhd",
            "split_ratio": 0.5,
            "adhd_bg": "local:adhd_bottom.mp4",
            "adhd_bottom_volume": 15,
            "music_volume": 10,
            "promo_footage": gif_id,
            "promo_mode": "split_bottom",
            "promo_split_ratio": 0.75,
        },
    )
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    out_path = Path(done["path"])
    info = ffprobe_json(out_path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.35)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert frame_mean_luma(out_path, 1.5) > 10.0


def test_t4_04_e2e_periodic_promo_with_speed_jump_cuts_and_replace_insert(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    isolated_env: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
):
    with open(media_assets["red_mp4"], "rb") as fh:
        r_ad = client.post("/api/ads", files={"file": ("ins.mp4", fh, "video/mp4")}).json()["asset"]["id"]
    with open(media_assets["anim_gif"], "rb") as fh:
        p_gif = client.post("/api/ads", files={"file": ("p.gif", fh, "image/gif")}).json()["asset"]["id"]

    words = [
        {"word": "first", "start": 0.2, "end": 0.9},
        {"word": "second", "start": 1.0, "end": 1.6},
        {"word": "third", "start": 3.6, "end": 4.5},
        {"word": "fourth", "start": 4.6, "end": 5.4},
    ]
    proj, clip = seed_project_and_clip(
        source_key="long_mp4",
        start=0.0,
        end=6.0,
        words=words,
        project_options={"mode": "blur", "subtitles": True, "export_subs": True},
    )

    payload = {
        "subtitles": True,
        "export_subs": True,
        "jump_cuts": True,
        "speed": 1.08,
        "ad_events": [{"id": "ins1", "asset": r_ad, "kind": "replace", "start": 1.2, "duration": 2.0}],
        "promo_footage": p_gif,
        "promo_mode": "overlay",
        "promo_timing": "periodic",
        "promo_start_sec": 0.5,
        "promo_duration_sec": 1.0,
        "promo_period_sec": 2.5,
    }
    resp = client.post(f"/api/clips/{clip['id']}/rerender", json=payload)
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    tl_resp = client.get(f"/api/clips/{clip['id']}/ad-timeline")
    assert tl_resp.status_code == 200
    tl_data = tl_resp.json()
    assert len(tl_data["events"]) == 1
    assert len(tl_data["promo_windows"]) >= 1

    out_path = Path(done["path"])
    info = ffprobe_json(out_path)
    assert any(s["codec_type"] == "video" for s in info["streams"])
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert float(info["format"]["duration"]) == pytest.approx(float(tl_data["duration"]), abs=0.4)

    ass_file = isolated_env["projects_dir"] / proj["id"] / "ass" / f"{clip['id']}.ass"
    assert ass_file.is_file()


def test_t4_05_e2e_legacy_ad_event_plus_new_key_color_event_and_promo(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
    frame_mean_luma,
):
    with open(media_assets["alpha_png"], "rb") as fh:
        logo_id = client.post("/api/ads", files={"file": ("logo.png", fh, "image/png")}).json()["asset"]["id"]
    with open(media_assets["black_png"], "rb") as fh:
        badge_id = client.post("/api/ads", files={"file": ("badge.png", fh, "image/png")}).json()["asset"]["id"]
    with open(media_assets["wide_red_mp4"], "rb") as fh:
        promo_vid = client.post("/api/ads", files={"file": ("promo.mp4", fh, "video/mp4")}).json()["asset"]["id"]

    _proj, clip = seed_project_and_clip(source_key="blue_mp4", start=0.0, end=4.0)
    legacy_ev = {"id": "leg1", "asset": logo_id, "kind": "overlay", "start": 0.2, "duration": 1.2}
    black_ev = {"id": "blk1", "asset": badge_id, "kind": "overlay", "start": 1.2, "duration": 1.5, "key_color": "black"}

    resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={
            "ad_events": [legacy_ev, black_ev],
            "promo_footage": promo_vid,
            "promo_mode": "overlay",
            "promo_timing": "end",
            "promo_duration_sec": 1.5,
        },
    )
    assert resp.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    comp = client.get(f"/api/clips/{clip['id']}/composition").json()
    ads_layer = next(l for l in comp["layers"] if l["name"] == "ads")
    assert ads_layer["active"] is True

    out_path = Path(done["path"])
    info = ffprobe_json(out_path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v["width"] == 1080 and v["height"] == 1920
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.35)
    assert frame_mean_luma(out_path, 0.5) > 10.0
    assert frame_mean_luma(out_path, 3.2) > 10.0


def test_t4_06_e2e_random_deterministic_promo_across_two_clips(
    client,
    isolated_env: Dict[str, Path],
    media_assets: Dict[str, Path],
    wait_clip_ready,
    ffprobe_json,
):
    with open(media_assets["anim_gif"], "rb") as fh:
        g1 = client.post("/api/ads", files={"file": ("g1.gif", fh, "image/gif")}).json()["asset"]["id"]
    with open(media_assets["anim_gif_alt"], "rb") as fh:
        g2 = client.post("/api/ads", files={"file": ("g2.gif", fh, "image/gif")}).json()["asset"]["id"]
    with open(media_assets["red_mp4"], "rb") as fh:
        v1 = client.post("/api/ads", files={"file": ("v1.mp4", fh, "video/mp4")}).json()["asset"]["id"]
    with open(media_assets["alpha_png"], "rb") as fh:
        png_id = client.post("/api/ads", files={"file": ("s.png", fh, "image/png")}).json()["asset"]["id"]

    from vertcut import pipeline

    opts = pipeline.normalize_options({"mode": "blur", "subtitles": False})
    proj = db.create_project("local:source", opts, title="Random Promo Project")
    pid = proj["id"]
    workdir = isolated_env["projects_dir"] / pid
    workdir.mkdir(parents=True, exist_ok=True)
    src = workdir / "source.mp4"
    shutil.copyfile(media_assets["long_mp4"], src)
    db.update_project(pid, source=str(src), duration=6.0, status="done", progress=100)

    c1 = db.add_clip(pid, 0, 0.0, 4.0, 0.9, "C1", "", "", [], {**pipeline._clip_settings(opts), "promo_footage": "random"})
    c2 = db.add_clip(pid, 1, 1.0, 5.0, 0.8, "C2", "", "", [], {**pipeline._clip_settings(opts), "promo_footage": "random"})

    plan_fn = getattr(composition, "promo_plan")
    p1a = plan_fn(c1["id"], c1["settings"], 4.0)
    p1b = plan_fn(c1["id"], c1["settings"], 4.0)
    assert p1a is not None and p1b is not None
    assert p1a["asset"]["id"] == p1b["asset"]["id"]
    assert p1a["asset"]["id"] in {g1, g2, v1}
    assert p1a["asset"]["id"] != png_id

    for cid in (c1["id"], c2["id"]):
        r = client.post(f"/api/clips/{cid}/rerender", json={"promo_footage": "random", "promo_mode": "overlay"})
        assert r.status_code == 200
        done = wait_clip_ready(cid, timeout=60.0)
        assert done["status"] == "ready"
        v = next(s for s in ffprobe_json(Path(done["path"]))["streams"] if s["codec_type"] == "video")
        assert (v["width"], v["height"]) == (1080, 1920)


def test_t4_07_e2e_gpu_render_and_cpu_fallback_parity(
    tmp_path: Path, media_assets: Dict[str, Path], ffprobe_json, frame_mean_luma, monkeypatch: pytest.MonkeyPatch
):
    results = {}
    for label, hw_dec, hw_enc in (("auto", "auto", "auto"), ("cpu", "0", "0")):
        monkeypatch.setenv("VERTCUT_HW_DECODE", hw_dec)
        monkeypatch.setenv("VERTCUT_HW_ENCODE", hw_enc)
        render._HW_CACHE.clear()
        getattr(render, "_HW_DECODE_CACHE").clear()

        out_clip = tmp_path / f"clip_{label}.mp4"
        out_prev = tmp_path / f"prev_{label}.mp4"
        res = render.render_clip(media_assets["src_mp4"], 0.0, 4.0, out_clip, aspect="9:16", mode="blur")
        prev = render.make_preview(out_clip, out_prev, width=540)
        assert prev == out_prev and out_prev.is_file()

        info = ffprobe_json(out_clip)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        assert (v["width"], v["height"]) == (1080, 1920)
        assert v["pix_fmt"] == "yuv420p"
        assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.35)
        assert any(s["codec_type"] == "audio" for s in info["streams"])
        assert frame_mean_luma(out_clip, 1.5) > 10.0

        vp = next(s for s in ffprobe_json(out_prev)["streams"] if s["codec_type"] == "video")
        assert (vp["width"], vp["height"]) == (540, 960)
        results[label] = res

    assert results["cpu"]["encoder"] == "libx264"
    assert results["cpu"]["hw_decode"] is None


def test_t4_08_e2e_deleted_promo_asset_graceful_rerender_and_zip_export(
    client,
    seed_project_and_clip,
    media_assets: Dict[str, Path],
    tmp_path: Path,
    wait_clip_ready,
    ffprobe_json,
):
    with open(media_assets["anim_gif"], "rb") as fh:
        gif_id = client.post("/api/ads", files={"file": ("temp.gif", fh, "image/gif")}).json()["asset"]["id"]

    proj, clip = seed_project_and_clip(source_key="src_mp4", start=0.0, end=4.0)
    r1 = client.post(f"/api/clips/{clip['id']}/rerender", json={"promo_footage": gif_id})
    assert r1.status_code == 200
    assert wait_clip_ready(clip["id"], timeout=60.0)["status"] == "ready"

    assert client.delete(f"/api/ads/{gif_id}").status_code == 200

    # Dangling promo_footage ID must still rerender cleanly without failing
    r2 = client.post(f"/api/clips/{clip['id']}/rerender", json={"promo_footage": gif_id})
    assert r2.status_code == 200
    done = wait_clip_ready(clip["id"], timeout=60.0)
    assert done["status"] == "ready"

    dl = client.get(f"/api/clips/{clip['id']}/download")
    assert dl.status_code == 200 and len(dl.content) > 10000
    dl_mp4 = tmp_path / "downloaded.mp4"
    dl_mp4.write_bytes(dl.content)
    assert next(s for s in ffprobe_json(dl_mp4)["streams"] if s["codec_type"] == "video")["width"] == 1080

    zip_resp = client.get(f"/api/projects/{proj['id']}/zip")
    assert zip_resp.status_code == 200
    zip_file = tmp_path / "export.zip"
    zip_file.write_bytes(zip_resp.content)
    with zipfile.ZipFile(zip_file) as zf:
        mp4_names = [n for n in zf.namelist() if n.endswith(".mp4")]
        assert len(mp4_names) == 1


def test_t4_09_e2e_full_project_upload_prepare_start_with_blur_and_promo_rerender(
    client,
    media_assets: Dict[str, Path],
    wait_project_done,
    wait_clip_ready,
    ffprobe_json,
):
    draft = client.post("/api/projects/draft", json={"title": "Full E2E Workflow", "options": {}})
    assert draft.status_code == 200
    pid = draft.json()["id"]

    with open(media_assets["long_mp4"], "rb") as fh:
        up = client.post(f"/api/projects/{pid}/upload", files={"file": ("source_6s.mp4", fh, "video/mp4")})
    assert up.status_code == 200
    assert up.json()["status"] == "review"

    start_resp = client.post(
        f"/api/projects/{pid}/start",
        json={
            "options": {
                "subtitles": False,
                "jump_cuts": False,
                "highlight_keywords": False,
                "select": "even",
                "mode": "blur",
                "count": 1,
            }
        },
    )
    assert start_resp.status_code == 200
    proj_done = wait_project_done(pid, timeout=60.0)
    assert proj_done["status"] == "done", f"Project failed: {proj_done}"
    assert proj_done["options"]["promo_footage"] == ""

    detail = client.get(f"/api/projects/{pid}").json()
    clips = detail["clips"]
    assert len(clips) == 1
    clip = clips[0]
    assert clip["status"] == "ready"
    v_init = next(s for s in ffprobe_json(Path(clip["path"]))["streams"] if s["codec_type"] == "video")
    assert (v_init["width"], v_init["height"]) == (1080, 1920)

    with open(media_assets["anim_gif"], "rb") as fh:
        gif_id = client.post("/api/ads", files={"file": ("promo.gif", fh, "image/gif")}).json()["asset"]["id"]

    rerender_resp = client.post(
        f"/api/clips/{clip['id']}/rerender",
        json={"promo_footage": gif_id, "promo_mode": "overlay", "promo_timing": "loop"},
    )
    assert rerender_resp.status_code == 200
    clip_done = wait_clip_ready(clip["id"], timeout=60.0)
    assert clip_done["status"] == "ready"
    v_final = next(s for s in ffprobe_json(Path(clip_done["path"]))["streams"] if s["codec_type"] == "video")
    assert (v_final["width"], v_final["height"]) == (1080, 1920)

    dl = client.get(f"/api/clips/{clip['id']}/download")
    assert dl.status_code == 200 and len(dl.content) > 10000
