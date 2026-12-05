"""Тесты устойчивости highlight-пайплайна к None и пустым полям."""
from __future__ import annotations

from pathlib import Path

from vertcut import analyze, db, pipeline, semantic


def test_find_highlight_scenes_handles_none_duration_and_segments(tmp_path: Path, monkeypatch):
    media = tmp_path / "dummy.mp4"
    media.write_bytes(b"")
    assert semantic.find_highlight_scenes([], media, None, opts={"picker": "local"}) == []
    assert semantic.find_highlight_scenes(None, media, 0.0, opts={"picker": "local"}) == []

    # duration > 0 и segments=None (без реального аудио — проверяем, что нет TypeError)
    monkeypatch.setattr(analyze, "energy_curve", lambda *a, **kw: ([], -40.0))
    monkeypatch.setattr(analyze, "find_action_segments", lambda *a, **kw: [])
    res = semantic.find_highlight_scenes(None, media, 30.0, opts=None)
    assert res == []


def test_highlight_chapters_and_edl_handle_none_clip_fields(monkeypatch):
    monkeypatch.setattr(
        db,
        "get_project",
        lambda pid: {"id": pid, "title": None, "source": None, "options": None},
    )
    monkeypatch.setattr(
        db,
        "list_clips",
        lambda pid: [{"id": "c1", "start": None, "end": None, "title": None, "settings": None}],
    )
    res = pipeline.highlight_chapters("p1")
    assert len(res["chapters"]) == 1
    edl = pipeline.highlight_edl("p1")
    assert "001" in edl


def test_make_highlight_subs_fn_handles_none_info_and_scene_bounds(tmp_path: Path):
    fn = pipeline._make_highlight_subs_fn({"subtitles": True}, None)
    assert fn is not None
    out = fn(
        {
            "start": None,
            "end": None,
            "words": [{"word": "hi", "start": 0.0, "end": 0.4}],
        },
        tmp_path / "s.ass",
    )
    assert out is not None and out.exists()
