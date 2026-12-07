"""Прямой эфир: разбор HLS, окна, локальный плейлист и запись без сети."""
from __future__ import annotations

import functools
import http.server
import json
import threading
import time
from pathlib import Path

import pytest

from vertcut import live


class FakeDb:
    """Минимальная замена db: тесты не должны трогать настоящую SQLite."""

    def __init__(self, project=None):
        self.project = {"id": "p1", "meta": {}} if project is None else dict(project)
        self.meta = dict(self.project.get("meta") or {})
        self.stages: list[str] = []

    def get_project(self, pid):
        if self.project is None:
            return None
        return {**self.project, "meta": dict(self.meta)}

    def merge_meta(self, pid, updates, drop=()):
        self.meta.update(updates)
        for key in drop:
            self.meta.pop(key, None)

    def update_project(self, pid, **fields):
        if "meta" in fields:
            self.meta = dict(fields.pop("meta") or {})
        self.project.update(fields)

    def set_recording_stage(self, pid, stage):
        self.stages.append(stage)
        self.project["stage"] = stage


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "PROJECTS_DIR", tmp_path / "projects")
    path = live._workdir("p1")
    (path / "segments").mkdir(exist_ok=True)
    return path


def write_times(workdir: Path, entries) -> None:
    path = workdir / "segments" / "times.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")


def segment(uri="seg.ts", duration=4.0, duration_set=4.0):
    return {"uri": uri, "duration": duration, "duration_set": duration_set}


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def hls_server(tmp_path):
    root = tmp_path / "hls"
    root.mkdir()
    handler = functools.partial(_QuietHandler, directory=str(root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield root, f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# --- master-плейлист -------------------------------------------------------

def test_master_variant_picks_highest_quality():
    text = (
        "#EXTM3U\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\n"
        "low/index.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\n"
        "high/index.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080\n"
        "full/index.m3u8\n"
    )
    variant = live._master_variant(text, "https://cdn.example/live/master.m3u8")
    assert variant == {
        "height": 1080,
        "bandwidth": 6000000,
        "url": "https://cdn.example/live/full/index.m3u8",
    }


def test_master_variant_resolves_absolute_and_relative_urls():
    text = (
        "#EXTM3U\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=1000\n"
        "https://other.example/a.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=2000\n"
        "sub/b.m3u8\n"
    )
    variant = live._master_variant(text, "https://cdn.example/live/master.m3u8")
    assert variant["height"] == 0
    assert variant["url"] == "https://cdn.example/live/sub/b.m3u8"


def test_master_variant_returns_none_without_streams():
    assert live._master_variant("#EXTM3U\n#EXT-X-VERSION:3\n", "https://x/y.m3u8") is None


# --- media-плейлист --------------------------------------------------------

def test_parse_playlist_reads_durations_and_urls():
    text = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:3\n"
        "#EXT-X-TARGETDURATION:6\n"
        "#EXT-X-MEDIA-SEQUENCE:42\n"
        "#EXTINF:6.006,\n"
        "seg42.ts\n"
        "#EXTINF:5.5,\n"
        "https://cdn.example/seg43.ts\n"
        "#EXT-X-DISCONTINUITY\n"
        "#EXTINF:6.0,\n"
        "seg44.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    segments = live._parse_playlist(text, "https://cdn.example/live/index.m3u8")
    assert [s["uri"] for s in segments] == [
        "https://cdn.example/live/seg42.ts",
        "https://cdn.example/seg43.ts",
        "https://cdn.example/live/seg44.ts",
    ]
    assert [s["duration"] for s in segments] == [6.006, 5.5, 6.0]
    assert all(s["duration_set"] is not None for s in segments)


def test_parse_playlist_defaults_missing_extinf():
    segments = live._parse_playlist("#EXTM3U\nseg.ts\n", "https://cdn.example/i.m3u8")
    assert segments == [{
        "uri": "https://cdn.example/seg.ts",
        "duration": 4.0,
        "duration_set": None,
    }]


def test_media_sequence():
    assert live._media_sequence("#EXT-X-MEDIA-SEQUENCE:17\n") == 17
    assert live._media_sequence("#EXTM3U\n") is None


# --- состояние записи ------------------------------------------------------

def test_pending_segments_skips_recorded_and_old(workdir):
    (workdir / "segments" / "00000002.ts").write_bytes(b"old")
    segments = [segment(f"s{i}.ts") for i in range(5)]
    pending, sequence = live._pending_segments(
        segments, base=0, sequence=2, segments_dir=workdir / "segments")
    assert [seq for seq, _ in pending] == [3, 4]
    assert sequence == 3


def test_pending_segments_ignores_unknown_duration(workdir):
    segments = [
        segment("a.ts"),
        segment("b.ts", duration=4.0, duration_set=None),
        segment("c.ts"),
    ]
    pending, sequence = live._pending_segments(
        segments, base=5, sequence=5, segments_dir=workdir / "segments")
    assert [(seq, seg["uri"]) for seq, seg in pending] == [(5, "a.ts"), (7, "c.ts")]
    assert sequence == 5


def test_next_window_first_then_regular():
    assert live._next_window(1000.0, 0.0, False) == (0.0, 120.0, False)
    assert live._next_window(1000.0, 120.0, False) == (120.0, 420.0, False)


def test_next_window_custom_minutes_clamped():
    assert live._next_window(1000.0, 0.0, False, live_window_min=1) == (0.0, 120.0, False)
    assert live._next_window(4000.0, 0.0, False, live_window_min=60) == (0.0, 1800.0, False)


def test_next_window_waits_for_enough_data():
    start, end, finished = live._next_window(60.0, 0.0, False)
    assert (start, end, finished) == (None, None, False)


def test_next_window_flushes_tail_on_stop():
    assert live._next_window(100.0, 0.0, True) == (0.0, 100.0, False)
    assert live._next_window(330.0, 0.0, True) == (0.0, 120.0, False)


def test_next_window_finishes_when_tail_too_short():
    assert live._next_window(125.0, 120.0, True) == (None, None, True)


# --- сегменты и таймлайн ---------------------------------------------------

def test_seg_spans_picks_overlapping_and_offset(workdir):
    write_times(workdir, [
        {"seq": 0, "start": 0.0, "dur": 10.0},
        {"seq": 1, "start": 10.0, "dur": 10.0},
        {"seq": 2, "start": 20.0, "dur": 10.0},
    ])
    for seq in range(3):
        (workdir / "segments" / f"{seq:08d}.ts").write_bytes(b"x")
    paths, offset = live._seg_spans(workdir, 12.0, 22.0)
    assert [p.name for p in paths] == ["00000001.ts", "00000002.ts"]
    assert offset == 10.0


def test_seg_spans_excludes_missing_files_but_keeps_offset(workdir):
    write_times(workdir, [
        {"seq": 0, "start": 0.0, "dur": 10.0},
        {"seq": 1, "start": 10.0, "dur": 10.0},
    ])
    (workdir / "segments" / "00000001.ts").write_bytes(b"x")
    paths, offset = live._seg_spans(workdir, 0.0, 20.0)
    assert [p.name for p in paths] == ["00000001.ts"]
    assert offset == 0.0


def test_seg_spans_empty_without_overlap(workdir):
    write_times(workdir, [{"seq": 0, "start": 0.0, "dur": 10.0}])
    assert live._seg_spans(workdir, 20.0, 30.0) == ([], 0.0)


def test_times_map_skips_broken_lines(workdir):
    path = workdir / "segments" / "times.jsonl"
    path.write_text(
        '{"seq": 1, "start": 0, "dur": 4.5}\n'
        "not json\n"
        '{"seq": 2, "start": 4.5, "dur": 3}\n'
        '{"seq": "bad", "dur": 1}\n',
        encoding="utf-8",
    )
    assert live._times_map(workdir) == {1: 4.5, 2: 3.0}


def test_duration_from_times_uses_max_end(workdir):
    write_times(workdir, [
        {"seq": 0, "start": 0.0, "dur": 4.0},
        {"seq": 1, "start": 4.0, "dur": 3.5},
    ])
    assert live._duration_from_times(workdir / "segments" / "times.jsonl") == 7.5


def test_duration_from_times_missing_file(workdir):
    assert live._duration_from_times(workdir / "segments" / "nope.jsonl") == 0.0


# --- локальный плейлист ----------------------------------------------------

def test_local_playlist_writes_map_and_extinf(workdir):
    write_times(workdir, [
        {"seq": 3, "start": 0.0, "dur": 10.0},
        {"seq": 4, "start": 10.0, "dur": 5.0},
    ])
    (workdir / "segments" / "init.mp4").write_bytes(b"INIT")
    paths = [workdir / "segments" / "00000003.ts", workdir / "segments" / "00000004.ts"]
    playlist = live._local_playlist(workdir, paths, "win_0")
    lines = playlist.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#EXTM3U"
    assert "#EXT-X-TARGETDURATION:11" in lines
    assert '#EXT-X-MAP:URI="init.mp4"' in lines
    assert "#EXTINF:10.000," in lines
    assert "#EXTINF:5.000," in lines
    assert lines[-1] == "#EXT-X-ENDLIST"


def test_local_playlist_without_init(workdir):
    write_times(workdir, [{"seq": 0, "start": 0.0, "dur": 4.0}])
    playlist = live._local_playlist(
        workdir, [workdir / "segments" / "00000000.ts"], "win_0")
    assert '#EXT-X-MAP:URI="init.mp4"' not in playlist.read_text(encoding="utf-8")


# --- реклама ---------------------------------------------------------------

def test_ad_overlap_merges_adjacent_intervals():
    ads = [{"start": 10, "end": 20}, {"start": 15, "end": 25}, {"start": 25.4, "end": 30}]
    assert live._ad_overlap(0.0, 100.0, ads) == 20.0


def test_ad_overlap_clips_to_window():
    ads = [{"start": 10, "end": 20}]
    assert live._ad_overlap(18.0, 22.0, ads) == 2.0
    assert live._ad_overlap(0.0, 5.0, ads) == 0.0


def test_ad_overlap_ignores_unfinished_and_empty():
    ads = [{"start": 10}, {"start": 5, "end": 5}, {"time": 3}]
    assert live._ad_overlap(0.0, 100.0, ads) == 0.0


def test_log_ad_markers_dedupes(workdir, monkeypatch):
    fake = FakeDb()
    monkeypatch.setattr(live, "db", fake)
    recorder = live.Recorder("p1", "https://example.test/live", threading.Event())
    text = '#EXT-X-CUE-OUT:ID="ad-1",DURATION=30\n#EXTINF:4,\nseg.ts\n'
    recorder._log_ad_markers(text, 0)
    recorder._log_ad_markers(text, 0)
    assert len(recorder.ad_intervals) == 1
    assert recorder.ad_intervals[0]["end"] == 30.0
    assert fake.meta["ad_intervals"][0]["key"] == "ad-1"


# --- мелочи ----------------------------------------------------------------

def test_window_label():
    assert live._window_label(0, 125) == "0:00–2:05"
    assert live._window_label(3599, 3660) == "59:59–61:00"


def test_absolute_words_shifts_legacy_only():
    legacy = [{"start": 1.0, "end": 2.0, "text": "a"}]
    shifted = live._absolute_words(legacy, 100.0)
    assert shifted[0]["start"] == 100.0
    assert shifted[0]["end"] == 101.0

    absolute = [{"start": 100.5, "end": 101.5, "text": "b"}]
    assert live._absolute_words(absolute, 100.0) is absolute


def test_settings_fps_and_focus():
    assert live._settings({"keep_fps": False})["fps"] == 30.0
    assert live._settings({"keep_fps": True})["fps"] is None
    assert live._settings({})["focus_x"] == 0.5


def test_offline_reason():
    assert "не в эфире" in live._offline_reason("This channel is offline")
    assert "не найден" in live._offline_reason("HTTP 404 m3u8")
    assert live._offline_reason("timeout") == "эфир недоступен"


def test_live_duration_prefers_meta(workdir, monkeypatch):
    monkeypatch.setattr(live, "db", FakeDb({"id": "p1", "meta": {"live_duration": 42.5}}))
    assert live._live_duration("p1") == 42.5


def test_live_duration_falls_back_to_times(workdir, monkeypatch):
    write_times(workdir, [{"seq": 0, "start": 0.0, "dur": 7.0}])
    monkeypatch.setattr(live, "db", FakeDb())
    assert live._live_duration("p1") == 7.0


# --- Recorder --------------------------------------------------------------

def test_ensure_init_downloads_map_once(workdir, monkeypatch):
    calls = []

    def fake_get(url, timeout=25):
        calls.append(url)
        return b"INIT"

    monkeypatch.setattr(live, "_http_get", fake_get)
    recorder = live.Recorder("p1", "https://example.test/live", threading.Event())
    text = '#EXT-X-MAP:URI="init.mp4"\n'
    recorder._ensure_init(text, "https://cdn.example/x/index.m3u8")
    recorder._ensure_init(text, "https://cdn.example/x/index.m3u8")
    assert (workdir / "segments" / "init.mp4").read_bytes() == b"INIT"
    assert calls == ["https://cdn.example/x/init.mp4"]


def _serve_hls(root: Path, base: str) -> str:
    """Кладёт master/high-плейлист и три сегмента, возвращает URL master."""
    high = root / "high"
    high.mkdir()
    (high / "init.mp4").write_bytes(b"INIT")
    (high / "seg0.ts").write_bytes(b"SEG-0")
    (high / "seg1.ts").write_bytes(b"SEG-1")
    (high / "seg2.ts").write_bytes(b"SEG-2")
    (root / "master.m3u8").write_text(
        "#EXTM3U\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\n"
        "low/index.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\n"
        "high/index.m3u8\n",
        encoding="utf-8",
    )
    (high / "index.m3u8").write_text(
        "#EXTM3U\n"
        "#EXT-X-VERSION:7\n"
        "#EXT-X-TARGETDURATION:5\n"
        "#EXT-X-MEDIA-SEQUENCE:0\n"
        '#EXT-X-MAP:URI="init.mp4"\n'
        "#EXTINF:4.0,\n"
        "seg0.ts\n"
        "#EXTINF:3.5,\n"
        "seg1.ts\n"
        "#EXTINF:4.5,\n"
        "seg2.ts\n"
        "#EXT-X-ENDLIST\n",
        encoding="utf-8",
    )
    return f"{base}/master.m3u8"


def test_recorder_downloads_hls_and_stops_on_endlist(workdir, monkeypatch, hls_server):
    root, base = hls_server
    master = _serve_hls(root, base)
    monkeypatch.setattr(live, "_hls_url", lambda url, browser=None: master)
    monkeypatch.setattr(live, "POLL_SECONDS", 0.05)
    fake = FakeDb()
    monkeypatch.setattr(live, "db", fake)

    recorder = live.Recorder("p1", "https://example.test/live", threading.Event())
    thread = threading.Thread(target=recorder.run, daemon=True)
    thread.start()
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert recorder.stop.is_set()
    assert recorder.status == "live"
    assert recorder.sequence == 3
    assert recorder.duration == 12.0
    assert recorder.bytes == 15
    assert (workdir / "segments" / "00000000.ts").read_bytes() == b"SEG-0"
    assert (workdir / "segments" / "00000002.ts").read_bytes() == b"SEG-2"
    assert (workdir / "segments" / "init.mp4").read_bytes() == b"INIT"

    times = [json.loads(line) for line in
             (workdir / "segments" / "times.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [item["start"] for item in times] == [0.0, 4.0, 7.5]
    assert [item["dur"] for item in times] == [4.0, 3.5, 4.5]
    assert fake.meta["live_duration"] == 12.0
    assert fake.meta["live_segments"] == 3


def test_recorder_resumes_timeline_after_restart(workdir, monkeypatch, hls_server):
    root, base = hls_server
    master = _serve_hls(root, base)
    (workdir / "segments" / "00000000.ts").write_bytes(b"OLD-0")
    write_times(workdir, [{"seq": 0, "start": 0.0, "dur": 4.0}])
    monkeypatch.setattr(live, "_hls_url", lambda url, browser=None: master)
    monkeypatch.setattr(live, "POLL_SECONDS", 0.05)
    monkeypatch.setattr(live, "db", FakeDb())

    recorder = live.Recorder("p1", "https://example.test/live", threading.Event())
    assert recorder.duration == 4.0
    assert recorder.sequence == 1
    thread = threading.Thread(target=recorder.run, daemon=True)
    thread.start()
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert (workdir / "segments" / "00000000.ts").read_bytes() == b"OLD-0"
    times = [json.loads(line) for line in
             (workdir / "segments" / "times.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [item["start"] for item in times] == [0.0, 4.0, 7.5]
    assert recorder.duration == 12.0


def test_recorder_reports_offline_on_404(workdir, monkeypatch, hls_server):
    _root, base = hls_server
    monkeypatch.setattr(live, "_hls_url", lambda url, browser=None: f"{base}/missing.m3u8")
    monkeypatch.setattr(live, "POLL_SECONDS", 0.05)
    monkeypatch.setattr(live, "OFFLINE_RETRY_SECONDS", 0.05)
    fake = FakeDb()
    monkeypatch.setattr(live, "db", fake)

    recorder = live.Recorder("p1", "https://example.test/live", threading.Event())
    thread = threading.Thread(target=recorder.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while recorder.status != "offline" and time.time() < deadline:
        time.sleep(0.02)
    recorder.stop.set()
    thread.join(timeout=5)

    assert not thread.is_alive()
    assert recorder.status == "offline"
    assert "404" in (recorder.live_error or "")
    assert fake.meta["live_status"] == "offline"
    assert recorder.attempts >= 1
