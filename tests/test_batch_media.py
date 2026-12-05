"""Тесты пакетного подбора озвучки (.mka), автопоиска спутников, local-frame и Polza 1017."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vertcut import app_settings, main, utils


def test_polza_default_model_is_1017():
    assert app_settings.DEFAULT_MODELS["polza"] == "deepseek/deepseek-v4.1-flash-1017"


def test_match_batch_media_audio_and_endpoint():
    videos = [
        "[Kawaiika-Raws] KonoSuba S02E01 [BDRip 1080p HEVC].mkv",
        "[Kawaiika-Raws] KonoSuba S02E02 [BDRip 1080p HEVC].mkv",
    ]
    audio = [
        "KonoSuba_S2E01.rus.ac3.mka",
        "KonoSuba_02_dub.ac3",
        "ignored.txt",
    ]
    res = utils.match_batch_media(videos, audio, utils.AUDIO_SUFFIXES)
    assert res[videos[0]] == "KonoSuba_S2E01.rus.ac3.mka"
    assert res[videos[1]] == "KonoSuba_02_dub.ac3"

    client = TestClient(main.app)
    resp = client.post(
        "/api/batch/match-media",
        json={"videos": videos, "subtitles": ["01.ass"], "audio": audio},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["subtitles"][videos[0]] == "01.ass"
    assert data["audio"][videos[0]] == "KonoSuba_S2E01.rus.ac3.mka"
    assert data["audio"][videos[1]] == "KonoSuba_02_dub.ac3"


def test_discover_batch_sidecars_scans_parent_and_one_level_subfolders(tmp_path: Path):
    v1 = tmp_path / "Show S01E01 1080p.mkv"
    v2 = tmp_path / "Show S01E02 1080p.mkv"
    v1.write_bytes(b"v1")
    v2.write_bytes(b"v2")

    subs_dir = tmp_path / "Subs"
    sound_dir = tmp_path / "Sound"
    subs_dir.mkdir()
    sound_dir.mkdir()

    s1 = subs_dir / "Show_01.ass"
    s2 = tmp_path / "Show S01E02 1080p.srt"
    a1 = sound_dir / "dub_e01.mka"
    a2 = sound_dir / "dub_e02.ac3"
    for p in (s1, s2, a1, a2):
        p.write_bytes(b"data")

    client = TestClient(main.app)
    resp = client.post("/api/batch/discover-sidecars", json={"videos": [str(v1), str(v2)]})
    assert resp.status_code == 200
    items = {row["video"]: row for row in resp.json()["items"]}
    assert items[str(v1)]["subtitle"] == str(s1)
    assert items[str(v1)]["audio"] == str(a1)
    assert items[str(v2)]["subtitle"] == str(s2)
    assert items[str(v2)]["audio"] == str(a2)


def test_attach_local_source_attaches_video_subs_and_dub(tmp_path: Path):
    v = tmp_path / "ep01.mkv"
    s = tmp_path / "ep01.srt"
    a = tmp_path / "ep01.mka"
    v.write_bytes(b"video-bytes")
    s.write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    a.write_bytes(b"audio-bytes")

    client = TestClient(main.app)
    draft = client.post("/api/projects/draft", json={"title": "ep01.mkv", "options": {}}).json()
    pid = draft["id"]
    resp = client.post(
        f"/api/projects/{pid}/attach-local",
        json={"video_path": str(v), "subs_path": str(s), "dub_path": str(a)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["subtitles"] is True
    assert data["dub"] is True


def test_preview_local_frame_validation_and_extract(tmp_path: Path):
    client = TestClient(main.app)
    missing = client.post("/api/preview/local-frame", json={"path": str(tmp_path / "nope.mp4")})
    assert missing.status_code == 404

    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a real video")
    invalid = client.post("/api/preview/local-frame", json={"path": str(bad)})
    assert invalid.status_code == 400

    ffmpeg_bin = utils.ffmpeg()
    if not Path(ffmpeg_bin).exists() and not shutil.which(ffmpeg_bin):
        pytest.skip("ffmpeg not found")

    good = tmp_path / "good.mp4"
    proc = subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(good),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not good.exists():
        pytest.skip("ffmpeg synthetic video failed")

    ok = client.post("/api/preview/local-frame", json={"path": str(good), "t": 0.4, "aspect": "9:16"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["ok"] is True
    assert body["image"].startswith("data:image/jpeg;base64,")
