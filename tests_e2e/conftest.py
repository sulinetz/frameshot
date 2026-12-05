"""Isolated E2E test infrastructure and synthetic media fixtures for FrameShot."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

_SESSION_ROOT: Optional[Path] = None


def _ensure_session_env() -> Path:
    """Point FRAMESHOT_DATA/FRAMESHOT_TEMP to a session temp dir before vertcut import."""
    global _SESSION_ROOT
    if _SESSION_ROOT is None:
        _SESSION_ROOT = Path(tempfile.mkdtemp(prefix="vertcut_e2e_session_"))
        data_dir = _SESSION_ROOT / "data"
        temp_dir = _SESSION_ROOT / "temp"
        data_dir.mkdir(parents=True, exist_ok=True)
        temp_dir.mkdir(parents=True, exist_ok=True)
        os.environ["FRAMESHOT_DATA"] = str(data_dir)
        os.environ["FRAMESHOT_TEMP"] = str(temp_dir)
    return _SESSION_ROOT


_ensure_session_env()

from vertcut import (  # noqa: E402
    ads,
    app_settings,
    composition,
    config,
    custom_fonts,
    db,
    jobs,
    live,
    main,
    pipeline,
    reframe,
    render,
    sysmon,
    timeline,
    updater,
    utils,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def pytest_configure(config: Any) -> None:  # noqa: ARG001
    _ensure_session_env()


def pytest_unconfigure(config: Any) -> None:  # noqa: ARG001
    global _SESSION_ROOT
    if _SESSION_ROOT is not None and _SESSION_ROOT.exists():
        shutil.rmtree(_SESSION_ROOT, ignore_errors=True)
        _SESSION_ROOT = None


def _clear_hw_caches() -> None:
    render._HW_CACHE.clear()
    decode_cache = getattr(render, "_HW_DECODE_CACHE", None)
    if isinstance(decode_cache, dict):
        decode_cache.clear()


def _patch_static_mounts(projects_dir: Path, userfonts_dir: Path) -> List[Tuple[StaticFiles, str, List[str]]]:
    saved: List[Tuple[StaticFiles, str, List[str]]] = []
    targets = {
        "/media": str(projects_dir),
        "/userfonts": str(userfonts_dir),
    }
    for route in main.app.routes:
        path = getattr(route, "path", None)
        app_obj = getattr(route, "app", None)
        if path in targets and isinstance(app_obj, StaticFiles):
            saved.append((app_obj, str(app_obj.directory), list(getattr(app_obj, "all_directories", []))))
            app_obj.directory = targets[path]
            if hasattr(app_obj, "all_directories"):
                app_obj.all_directories = [targets[path]]
    return saved


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Fully isolate all FrameShot paths, DB, caches, and StaticFiles mounts per test."""
    data_dir = tmp_path / "data"
    projects_dir = data_dir / "projects"
    models_dir = data_dir / "models"
    temp_dir = data_dir / "temp"
    ads_dir = data_dir / "ads"
    fonts_dir = data_dir / "fonts"
    runtime_fonts_dir = data_dir / "fonts_runtime"
    db_path = data_dir / "vertcut.db"

    for d in (data_dir, projects_dir, models_dir, temp_dir, ads_dir, fonts_dir, runtime_fonts_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("FRAMESHOT_DATA", str(data_dir))
    monkeypatch.setenv("FRAMESHOT_TEMP", str(temp_dir))
    monkeypatch.setenv("TMP", str(temp_dir))
    monkeypatch.setenv("TEMP", str(temp_dir))
    monkeypatch.setenv("TMPDIR", str(temp_dir))
    prev_tempdir = tempfile.tempdir
    tempfile.tempdir = str(temp_dir)

    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects_dir)
    monkeypatch.setattr(config, "MODELS_DIR", models_dir)
    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(config, "TEMP_DIR", temp_dir)

    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    monkeypatch.setattr(ads, "ADS_DIR", ads_dir)
    monkeypatch.setattr(ads, "INDEX_PATH", ads_dir / "index.json")

    monkeypatch.setattr(pipeline, "PROJECTS_DIR", projects_dir)
    monkeypatch.setattr(live, "PROJECTS_DIR", projects_dir)
    monkeypatch.setattr(main, "DATA_DIR", data_dir)
    monkeypatch.setattr(main, "PROJECTS_DIR", projects_dir)
    monkeypatch.setattr(sysmon, "PROJECTS_DIR", projects_dir)
    monkeypatch.setattr(app_settings, "FILE", data_dir / "app_settings.json")
    monkeypatch.setattr(updater, "STATE_FILE", data_dir / "update.json")

    monkeypatch.setattr(custom_fonts, "CUSTOM_DIR", fonts_dir)
    monkeypatch.setattr(custom_fonts, "RUNTIME_DIR", runtime_fonts_dir)
    monkeypatch.setattr(custom_fonts, "META_PATH", fonts_dir / "fonts.json")
    monkeypatch.setattr(custom_fonts, "_SYNCED", False)

    saved_mounts = _patch_static_mounts(projects_dir, fonts_dir)
    _clear_hw_caches()
    pipeline.CANCELLED.clear()

    try:
        yield {
            "data_dir": data_dir,
            "projects_dir": projects_dir,
            "temp_dir": temp_dir,
            "ads_dir": ads_dir,
            "db_path": db_path,
        }
    finally:
        pipeline.CANCELLED.clear()
        _clear_hw_caches()
        for app_obj, orig_dir, orig_all in saved_mounts:
            app_obj.directory = orig_dir
            if hasattr(app_obj, "all_directories"):
                app_obj.all_directories = orig_all
        tempfile.tempdir = prev_tempdir


@pytest.fixture()
def client(isolated_env) -> TestClient:  # noqa: ARG001
    with TestClient(main.app) as c:
        yield c


def _wait_clip_ready_impl(cid: str, timeout: float = 60.0) -> Dict[str, Any]:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        clip = db.get_clip(cid)
        last = clip
        if clip and clip.get("status") != "rendering":
            return clip
        time.sleep(0.1)
    raise TimeoutError(f"Clip {cid} did not finish within {timeout}s (last={last})")


def _wait_project_done_impl(pid: str, timeout: float = 60.0) -> Dict[str, Any]:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        proj = db.get_project(pid)
        last = proj
        if proj and proj.get("status") in ("done", "error", "cancelled"):
            return proj
        time.sleep(0.1)
    raise TimeoutError(f"Project {pid} did not finish within {timeout}s (last={last})")


@pytest.fixture()
def wait_clip_ready() -> Callable[[str, float], Dict[str, Any]]:
    return _wait_clip_ready_impl


@pytest.fixture()
def wait_project_done() -> Callable[[str, float], Dict[str, Any]]:
    return _wait_project_done_impl


def _resolve_ffprobe() -> str:
    found = shutil.which("ffprobe")
    if found:
        return found
    candidate = Path(config.ffmpeg()).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError("ffprobe executable not found on PATH")


def _ffprobe_json_impl(path: Path) -> Dict[str, Any]:
    proc = subprocess.run(
        [
            _resolve_ffprobe(),
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr}")
    return json.loads(proc.stdout or "{}")


@pytest.fixture(scope="session")
def ffprobe_json() -> Callable[[Path], Dict[str, Any]]:
    return _ffprobe_json_impl


def _extract_frame_image(video_path: Path, at_sec: float, tmp_dir: Path) -> Image.Image:
    out_png = tmp_dir / f"frame_{int(round(at_sec * 1000))}_{time.monotonic_ns()}.png"
    proc = subprocess.run(
        [
            config.ffmpeg(),
            "-y",
            "-hide_banner",
            "-v",
            "error",
            "-ss",
            f"{max(0.0, float(at_sec)):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(out_png),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"Failed to extract frame from {video_path} at {at_sec}s: {proc.stderr}")
    with Image.open(out_png) as im:
        return im.convert("RGB")


@pytest.fixture()
def extract_frame_rgb(tmp_path: Path) -> Callable[[Path, float, int, int], Tuple[int, int, int]]:
    def _extract(video_path: Path, at_sec: float, x: int, y: int) -> Tuple[int, int, int]:
        img = _extract_frame_image(video_path, at_sec, tmp_path)
        cx = max(0, min(img.width - 1, int(x)))
        cy = max(0, min(img.height - 1, int(y)))
        r, g, b = img.getpixel((cx, cy))
        return int(r), int(g), int(b)

    return _extract


@pytest.fixture()
def frame_mean_luma(tmp_path: Path) -> Callable[[Path, float], float]:
    def _luma(video_path: Path, at_sec: float) -> float:
        img = _extract_frame_image(video_path, at_sec, tmp_path).convert("L")
        raw = img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()
        pixels = list(raw)
        return sum(pixels) / max(1, len(pixels))

    return _luma


def _run_ffmpeg_build(args: List[str], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [config.ffmpeg(), "-y", "-hide_banner", "-v", "error", *args, str(out_path)],
        capture_output=True,
        text=True,
        timeout=45,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"ffmpeg synthetic build failed for {out_path}: {proc.stderr}")
    return out_path


@pytest.fixture(scope="session")
def media_assets(tmp_path_factory: pytest.TempPathFactory) -> Dict[str, Path]:
    """Generate shared immutable synthetic video, GIF, PNG, and audio fixtures."""
    root = tmp_path_factory.mktemp("e2e_media")
    assets: Dict[str, Path] = {}

    # 1. Textured 4.0s H.264 yuv420p + 440Hz AAC MP4 (>100 KB)
    assets["src_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=4.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest",
        ],
        root / "src_4s.mp4",
    )

    # 2. 6.0s textured MP4 for subslice / speed / pipeline start tests
    assets["long_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=6.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest",
        ],
        root / "src_6s.mp4",
    )

    # 3. Silent MP4 (-an)
    assets["silent_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=3.5",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
        ],
        root / "silent.mp4",
    )

    # 4. Digital silence MP4 (has audio stream, all zero samples -> input_i=-inf)
    assets["digital_silence_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=3.0",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=3.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "digital_silence.mp4",
    )

    # 5. Multi-audio-track MP4 (stream 0: 440Hz, stream 1: 880Hz)
    assets["multi_audio_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=3.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.5",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=3.5",
            "-map", "0:v", "-map", "1:a", "-map", "2:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "multi_audio.mp4",
    )

    # 6. Portrait 360x640 MP4 & Square 400x400 MP4
    assets["portrait_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=15:duration=3.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.5",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "portrait.mp4",
    )
    assets["square_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=400x400:rate=15:duration=3.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.5",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "square.mp4",
    )

    # 7. Predominantly blue & red MP4s (subtle temporal noise guarantees > 10 KB rendered output)
    assets["blue_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "color=c=0x0022EE:s=640x360:r=15:d=4.0,noise=alls=4:allf=t",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
        ],
        root / "blue_4s.mp4",
    )
    assets["blue_silent_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "color=c=0x0022EE:s=640x360:r=15:d=4.0,noise=alls=4:allf=t",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
        ],
        root / "blue_silent_4s.mp4",
    )
    assets["red_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "color=c=0xEE1111:s=320x240:r=15:d=12.0,noise=alls=4:allf=t",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=12.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
        ],
        root / "red_12s.mp4",
    )
    assets["wide_red_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "color=c=0xEE1111:s=640x180:r=15:d=4.0,noise=alls=4:allf=t",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=4.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "wide_red_4s.mp4",
    )

    # 8. Asymmetric promo MP4: left half white (#FFFFFF), right half red (#FF0000)
    asym_png = root / "asym.png"
    im_asym = Image.new("RGB", (320, 240), (255, 255, 255))
    draw_asym = ImageDraw.Draw(im_asym)
    draw_asym.rectangle([160, 0, 319, 239], fill=(255, 0, 0))
    im_asym.save(asym_png, "PNG")
    assets["asym_png"] = asym_png
    assets["asym_promo_mp4"] = _run_ffmpeg_build(
        [
            "-loop", "1", "-framerate", "15", "-t", "4.0", "-i", str(asym_png),
            "-vf", "noise=alls=2:allf=t,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
        ],
        root / "asym_promo.mp4",
    )

    # 9. 1080x1920 source for make_preview tests
    assets["preview_src_mp4"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=15:duration=2.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.5",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest",
        ],
        root / "preview_src.mp4",
    )

    # 10. Animated Pillow GIFs (6-frame regular, 5-frame alt, 6-frame green-screen, 1-frame static)
    anim_frames = []
    for i in range(6):
        fr = Image.new("RGBA", (120, 120), (20, 40 + i * 30, 220, 255))
        d = ImageDraw.Draw(fr)
        d.rectangle([20 + i * 5, 30, 60 + i * 5, 90], fill=(255, 220, 0, 255))
        anim_frames.append(fr)
    anim_gif = root / "anim.gif"
    anim_frames[0].save(anim_gif, save_all=True, append_images=anim_frames[1:], duration=100, loop=0)
    assets["anim_gif"] = anim_gif

    alt_frames = []
    for i in range(5):
        fr = Image.new("RGBA", (96, 96), (220, 60 + i * 25, 20, 255))
        alt_frames.append(fr)
    anim_gif_alt = root / "anim_alt.gif"
    alt_frames[0].save(anim_gif_alt, save_all=True, append_images=alt_frames[1:], duration=100, loop=0)
    assets["anim_gif_alt"] = anim_gif_alt

    green_frames = []
    for i in range(6):
        fr = Image.new("RGB", (120, 120), (0, 255, 0))
        d = ImageDraw.Draw(fr)
        d.rectangle([30, 30, 90, 90], fill=(255, i * 10, 0))
        green_frames.append(fr)
    green_gif = root / "green_anim.gif"
    green_frames[0].save(green_gif, save_all=True, append_images=green_frames[1:], duration=100, loop=0)
    assets["green_gif"] = green_gif

    static_gif = root / "static.gif"
    Image.new("RGB", (80, 80), (100, 180, 240)).save(static_gif, "GIF")
    assets["static_gif"] = static_gif

    # 11. PNG assets (alpha, green-key with white center box, black-key with red center box)
    alpha_png = root / "alpha.png"
    Image.new("RGBA", (120, 120), (255, 0, 0, 140)).save(alpha_png, "PNG")
    assets["alpha_png"] = alpha_png

    green_png = root / "green_box.png"
    im_g = Image.new("RGB", (120, 120), (0, 255, 0))
    ImageDraw.Draw(im_g).rectangle([36, 36, 84, 84], fill=(255, 255, 255))
    im_g.save(green_png, "PNG")
    assets["green_png"] = green_png

    black_png = root / "black_box.png"
    im_b = Image.new("RGB", (120, 120), (0, 0, 0))
    ImageDraw.Draw(im_b).rectangle([36, 36, 84, 84], fill=(255, 0, 0))
    im_b.save(black_png, "PNG")
    assets["black_png"] = black_png

    # 12. Audio-only files (WAV & long M4A)
    assets["music_wav"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=3.0",
            "-c:a", "pcm_s16le",
        ],
        root / "music.wav",
    )
    assets["music_m4a"] = _run_ffmpeg_build(
        [
            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=10.0",
            "-c:a", "aac", "-b:a", "128k",
        ],
        root / "music.m4a",
    )

    # 13. Corrupt files for negative / fallback tests
    corrupt_mp4 = root / "corrupt.mp4"
    corrupt_mp4.write_bytes(b"not-a-mp4!")
    assets["corrupt_mp4"] = corrupt_mp4

    corrupt_gif = root / "bad.gif"
    corrupt_gif.write_bytes(b"GIF89a-corrupt-garbage")
    assets["corrupt_gif"] = corrupt_gif

    return assets


@pytest.fixture()
def seed_project_and_clip(isolated_env: Dict[str, Path], media_assets: Dict[str, Path]):
    """Seed an isolated project + source.mp4 + clip in SQLite for rerender/API tests."""
    def _seed(
        *,
        source_key: str = "src_mp4",
        start: float = 0.0,
        end: float = 4.0,
        words: Optional[List[Dict[str, Any]]] = None,
        settings: Optional[Dict[str, Any]] = None,
        clip_status: str = "ready",
        project_options: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        opts = pipeline.normalize_options(project_options or {"mode": "blur", "subtitles": False})
        project = db.create_project("local:source", opts, title="E2E Project")
        pid = project["id"]
        workdir = isolated_env["projects_dir"] / pid
        workdir.mkdir(parents=True, exist_ok=True)
        src_dest = workdir / "source.mp4"
        shutil.copyfile(media_assets[source_key], src_dest)
        probed = utils.probe(src_dest)
        dur = float(probed.get("duration") or end)
        db.update_project(pid, source=str(src_dest), duration=round(dur, 2), status="done", progress=100)

        clip_settings = pipeline._clip_settings(opts)
        if settings:
            clip_settings.update(settings)
        clip_words = words if words is not None else [
            {"word": "hello", "start": round(start + 0.3, 2), "end": round(start + 0.8, 2)},
            {"word": "world", "start": round(start + 0.9, 2), "end": round(start + 1.5, 2)},
        ]
        clip = db.add_clip(
            pid, 0, float(start), float(end), 0.9, "E2E Clip", "HOOK", "caption",
            clip_words, clip_settings, status=clip_status,
        )
        return db.get_project(pid), clip

    return _seed
