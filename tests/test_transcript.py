import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import transcript as tr

RATE = tr.SAMPLE_RATE


def channel(total_s: float, speech: list[tuple[float, float]], *, noise: float = 0.0) -> np.ndarray:
    """A fake channel: background noise, with a loud tone wherever someone 'speaks'."""
    rng = np.random.default_rng(0)
    audio = rng.normal(0.0, noise, int(total_s * RATE)).astype(np.float32)
    for start, end in speech:
        audio[int(start * RATE) : int(end * RATE)] += 0.2
    return audio


def segments_of(audio: np.ndarray, speaker: str = "Me") -> list[tr.Segment]:
    return tr.find_segments(tr.frame_rms(audio), tr.speech_mask(audio), speaker)


def test_silent_channel_has_no_segments():
    assert segments_of(channel(5, [])) == []


def test_background_noise_alone_is_not_speech():
    assert segments_of(channel(5, [], noise=0.01)) == []


def test_speech_is_found_with_padding():
    (segment,) = segments_of(channel(10, [(2.0, 4.0)], noise=0.001))
    assert abs(segment.start - (2.0 - tr.PAD_S)) < 0.1
    assert abs(segment.end - (4.0 + tr.PAD_S)) < 0.1


def test_short_gap_joins_and_long_gap_splits():
    assert len(segments_of(channel(10, [(1.0, 2.0), (2.5, 3.5)]))) == 1
    assert len(segments_of(channel(10, [(1.0, 2.0), (4.0, 5.0)]))) == 2


def test_short_burst_is_ignored():
    assert segments_of(channel(5, [(2.0, 2.1)])) == []


def test_long_speech_is_cut_at_the_quiet_point():
    audio = channel(70, [(1.0, 24.0), (24.3, 60.0)])  # one short pause, inside the allowed range
    segments = segments_of(audio)
    assert all(s.end - s.start <= tr.MAX_SEGMENT_S + 0.01 for s in segments)
    assert any(abs(s.end - 24.15) < 0.2 for s in segments)  # a cut landed in the pause
    assert abs(segments[0].start - 0.8) < 0.1 and abs(segments[-1].end - 60.2) < 0.1


def test_echo_of_the_other_side_is_dropped_but_own_speech_is_kept():
    them = channel(20, [(2.0, 6.0)])
    me = channel(20, [(2.1, 6.1), (10.0, 12.0)], noise=0.001)  # their echo, then my own speech
    kept = tr.drop_echo(segments_of(me), tr.speech_mask(them))
    assert len(kept) == 1 and abs(kept[0].start - 9.8) < 0.1


def test_turns_join_one_speaker_and_skip_empty_text():
    turns = tr.to_turns([
        tr.Segment("Them", 5.0, 6.0, "fine thanks"),
        tr.Segment("Me", 0.0, 1.0, "Hello."),
        tr.Segment("Me", 1.5, 2.0, "How are you?"),
        tr.Segment("Me", 3.0, 3.5, "  "),
    ])
    assert [(t.speaker, t.text) for t in turns] == [("Me", "Hello. How are you?"), ("Them", "fine thanks")]
    assert turns[0].end == 2.0


def test_the_latest_recording_is_offered_only_while_it_has_no_transcript(tmp_path):
    assert tr.latest_without_transcript(tmp_path) is None  # no recordings at all
    old, new = tmp_path / "2026-01-02 0930", tmp_path / "2026-01-05 1430"
    for folder in (old, new):
        folder.mkdir()
        (folder / f"Meeting {folder.name}.m4a").write_bytes(b"audio")
    (tmp_path / "2026-01-06 0900").mkdir()  # a folder with no audio in it is not a recording
    assert tr.latest_without_transcript(tmp_path) == new
    assert tr.transcript_file(new) == new / "Meeting 2026-01-05 1430 transcript.md"  # named after the meeting
    tr.transcript_file(new).write_text("done")
    assert tr.latest_without_transcript(tmp_path) is None  # the older one is not offered in its place
    assert tr.latest_without_transcript(tmp_path / "missing") is None


def test_a_transcript_under_its_old_plain_name_still_counts(tmp_path):
    folder = tmp_path / "2026-01-02 0930"
    folder.mkdir()
    (folder / "Meeting 2026-01-02 0930.m4a").write_bytes(b"audio")
    (folder / "transcript.md").write_text("done")
    assert tr.latest_without_transcript(tmp_path) is None


def test_wav_files_count_as_a_recording(tmp_path):  # they are kept when ffmpeg could not pack them
    folder = tmp_path / "2026-01-05 1430"
    folder.mkdir()
    (folder / "me.wav").write_bytes(b"audio")
    assert tr.latest_without_transcript(tmp_path) == folder


def test_a_recording_is_named_by_when_it_started():
    assert tr.started("2026-01-05 1430") == "5 January, 14:30"
    assert tr.started("Team call") == "Team call"


def test_clock_and_render():
    assert tr.clock(75) == "01:15" and tr.clock(3723) == "1:02:03"
    text = tr.render([tr.Segment("Me", 75, 80, "Hello.")], title="Meeting", duration_s=120)
    assert "**[01:15] Me:** Hello." in text and "Length: 02:00" in text
    assert "No speech" in tr.render([], title="Meeting", duration_s=5)
