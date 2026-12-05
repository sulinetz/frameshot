"""Тесты очистки и парсинга аниме ASS-субтитров (векторная графика, дубли, Comment)."""
from __future__ import annotations

from pathlib import Path

from vertcut import subtitles, utils


def test_clean_ass_text_strips_vector_drawings_and_tags():
    assert subtitles.clean_ass_text(r"{\p1}m 0 0 l 100 100") == ""
    assert subtitles.clean_ass_text(r"{\an7\p1}m 0 0 l 100 100 200 200") == ""
    assert subtitles.clean_ass_text(r"{\pos(10,20)\p2}m 0 0 l 50 50{\p0}текст") == "текст"
    assert subtitles.clean_ass_text(r"{\pos(10,20)}обычный\Nтекст\nи\hпробел") == "обычный текст и пробел"
    assert subtitles.clean_ass_text(r"{\i1}\N  \h  {\i0}") == ""


def test_parse_ass_ignores_comments_and_preserves_commas(tmp_path: Path):
    ass = tmp_path / "test.ass"
    ass.write_text(
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Comment: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Это комментарий, его не должно быть\n"
        "Dialogue: 0,0:00:01.00,0:00:03.00,Sign,,0,0,0,,{\\an7\\p1}m 0 0 l 100 100 100 0\n"
        "Dialogue: 0,0:00:04.00,0:00:06.50,Default,,0,0,0,,Привет, мир, как дела?\n"
        "Dialogue: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,,{\\b1}\\N\\h{\\b0}\n",
        encoding="utf-8",
    )
    segs = utils.parse_ass(ass)
    assert len(segs) == 1
    assert segs[0]["text"] == "Привет, мир, как дела?"
    assert segs[0]["start"] == 4.0
    assert segs[0]["end"] == 6.5


def test_parse_ass_collapses_frame_by_frame_duplicates(tmp_path: Path):
    lines = [
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # 50 кадров подряд с одинаковым текстом (+ чередующийся слой тени)
    for i in range(50):
        t0 = i * 0.04
        t1 = (i + 1) * 0.04
        s0 = f"0:00:{t0:05.2f}"
        s1 = f"0:00:{t1:05.2f}"
        lines.append(f"Dialogue: 0,{s0},{s1},Sign,,0,0,0,,{{\\pos({100 + i},200)}}Глава 1")
        lines.append(f"Dialogue: 1,{s0},{s1},Sign,,0,0,0,,{{\\bord2}}Глава 1")

    ass = tmp_path / "frames.ass"
    ass.write_text("\n".join(lines), encoding="utf-8")
    segs = utils.parse_ass(ass)
    assert len(segs) == 1
    assert segs[0]["text"] == "Глава 1"
    assert segs[0]["start"] == 0.0
    assert segs[0]["end"] == 2.0
