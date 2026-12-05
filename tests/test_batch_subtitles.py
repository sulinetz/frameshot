"""Тесты пакетного сопоставления субтитров и режима subtitle_source='embedded'."""
from __future__ import annotations

from fastapi.testclient import TestClient

from vertcut import main, pipeline, utils


def test_match_batch_subtitles_by_stem_and_episode_ignores_tech_tokens():
    videos = [
        "[Kawaiika-Raws] KonoSuba Season 2 S02E01 [BDRip 1920x1080 HEVC 10bit 5.1].mkv",
        "Anime.Show.E02.1080p.x265.2.0.mkv",
        "MyMovie - 03 [720p x264].mp4",
        "ExactMatchClip.mp4",
    ]
    subs = [
        "ExactMatchClip.srt",
        "konosuba_s2e1_rus.ass",
        "show_02.vtt",
        "03.ass",
        "readme.txt",
    ]
    m = utils.match_batch_subtitles(videos, subs)
    assert m[videos[0]] == "konosuba_s2e1_rus.ass"
    assert m[videos[1]] == "show_02.vtt"
    assert m[videos[2]] == "03.ass"
    assert m[videos[3]] == "ExactMatchClip.srt"


def test_match_batch_subtitles_is_strictly_one_to_one():
    videos = ["Show S01E01.mkv", "Show E01 alt.mkv"]
    subs = ["Show 01.ass"]
    m = utils.match_batch_subtitles(videos, subs)
    assigned = [v for v in m.values() if v is not None]
    assert assigned == ["Show 01.ass"]


def test_batch_match_subtitles_endpoint_and_embedded_normalize():
    assert pipeline.normalize_options({"subtitle_source": "embedded"})["subtitle_source"] == "embedded"
    assert pipeline.normalize_options({"subtitle_source": "whisper"})["subtitle_source"] == "whisper"
    assert pipeline.normalize_options({"subtitle_source": "bad_val"})["subtitle_source"] == "auto"

    client = TestClient(main.app)
    resp = client.post(
        "/api/batch/match-subtitles",
        json={
            "videos": ["Show.S02E01.1080p.x265.mkv", "Show.S02E02.1080p.x265.mkv"],
            "subtitles": ["S2E1.ass", "S2E2.srt"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["matches"]["Show.S02E01.1080p.x265.mkv"] == "S2E1.ass"
    assert data["matches"]["Show.S02E02.1080p.x265.mkv"] == "S2E2.srt"


def test_batch_project_creation_with_subtitles_and_subtitle_source(tmp_path):
    client = TestClient(main.app)
    d = client.post(
        "/api/projects/draft",
        json={"title": "Ep01.mkv", "options": {"subtitle_source": "embedded", "subtitles": True}},
    )
    assert d.status_code == 200
    pid = d.json()["id"]
    assert d.json()["options"]["subtitle_source"] == "embedded"

    sub_bytes = (
        b"1\n00:00:01,000 --> 00:00:02,500\nHello batch\n"
    )
    up = client.post(
        f"/api/projects/{pid}/subtitles",
        files={"file": ("Ep01.srt", sub_bytes, "text/plain")},
    )
    assert up.status_code == 200
    assert up.json()["segments"] == 1
