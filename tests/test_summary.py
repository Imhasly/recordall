import sys
from pathlib import Path

import pytest

pytest.importorskip("reportlab")  # in the installed Python, not in VoiceTo's environment
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import summary

CONTENT = {
    "title": "Bracket: meeting summary",
    "meta": "5 January 2026, 14:30 · 45 minutes · Alex and Sam",
    "footer": "Bracket · meeting 5 January 2026 · summary from the recording",
    "sections": [
        {"heading": "Actions", "actions": [{"who": "Alex", "actions": ["Send the drawing.", "Book the test."]},
                                           {"who": "Sam", "actions": ["Order **two** samples & a spare."]}]},
        {"heading": "Decided", "bullets": ["**Material:** aluminium, not steel."]},
        {"heading": "Open questions", "paragraphs": ["Is 3 < 5 mm enough?"], "bullets": ["Which finish?"]},
    ],
    "note": "Made from the meeting recording and its transcript.",
}  # fmt: skip


def test_bold_runs_and_awkward_characters():
    assert summary.rich("**Who:** Alex & Sam, 3 < 5") == "<b>Who:</b> Alex &amp; Sam, 3 &lt; 5"
    assert summary.rich("plain") == "plain"


def test_a_summary_is_written_as_a_one_page_pdf(tmp_path):
    out = tmp_path / "Bracket - Meeting Summary 5 Jan 2026.pdf"
    assert summary.build(CONTENT, str(out)) == 1
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 5000


def test_a_long_summary_runs_onto_more_pages(tmp_path):
    bullets = [f"Point {number}: " + "words " * 40 for number in range(40)]
    long = dict(CONTENT, sections=[{"heading": "Decided", "bullets": bullets}])
    assert summary.build(long, str(tmp_path / "long.pdf")) >= 2


def test_only_the_title_and_sections_are_needed(tmp_path):
    assert summary.build({"title": "Notes", "sections": []}, str(tmp_path / "bare.pdf")) == 1
