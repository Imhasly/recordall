"""Pure logic for turning two recorded channels (me = microphone, them = the laptop's sound)
into a labelled transcript: find the stretches of speech, drop the microphone's echo of the
other side, and lay the transcribed pieces out as turns.  No audio devices, no model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
FRAME_S = 0.03  # level is measured in frames this long
MIN_RMS = 0.004  # quieter than this is never speech (a digital-silent channel is exactly 0)
NOISE_FACTOR = 3.0  # speech must also be this many times louder than the channel's background
MAX_GAP_S = 0.8  # speech frames closer than this belong to one segment
PAD_S = 0.2  # kept either side of a segment so word edges are not clipped
MIN_SEGMENT_S = 0.4  # shorter bursts (a click, a cough) are not transcribed
MAX_SEGMENT_S = 30.0  # longer speech is cut so the transcript keeps regular time stamps
ECHO_OVERLAP = 0.6  # a microphone segment this much covered by the other side is its echo


@dataclass
class Segment:
    speaker: str
    start: float  # seconds from the start of the recording
    end: float
    text: str = ""


def frame_rms(audio: np.ndarray, rate: int = SAMPLE_RATE) -> np.ndarray:
    size = max(1, int(rate * FRAME_S))
    count = len(audio) // size
    if count == 0:
        return np.zeros(0, dtype=np.float64)
    frames = np.asarray(audio[: count * size], dtype=np.float64).reshape(count, size)
    return np.sqrt(np.mean(np.square(frames), axis=1))


def speech_mask(audio: np.ndarray, rate: int = SAMPLE_RATE) -> np.ndarray:
    """One boolean per frame: is this frame speech (louder than the channel's background)?"""
    level = frame_rms(audio, rate)
    if len(level) == 0:
        return np.zeros(0, dtype=bool)
    background = float(np.percentile(level, 10))
    return level > max(MIN_RMS, background * NOISE_FACTOR)


def cut_points(level: np.ndarray, lo: int, hi: int) -> list[int]:
    """Frame indexes that cut frames lo..hi into pieces of at most MAX_SEGMENT_S, each cut at
    the quietest frame in the second half of its piece (a pause, not the middle of a word)."""
    limit = int(MAX_SEGMENT_S / FRAME_S)
    cuts = []
    while hi - lo > limit:
        window = level[lo + limit // 2 : lo + limit]
        lo = lo + limit // 2 + int(np.argmin(window))
        cuts.append(lo)
    return cuts


def find_segments(level: np.ndarray, mask: np.ndarray, speaker: str) -> list[Segment]:
    """Group speech frames into segments: join frames separated by short gaps, pad the
    edges, drop very short bursts and cut long speech into pieces of at most MAX_SEGMENT_S."""
    segments: list[Segment] = []
    max_gap = round(MAX_GAP_S / FRAME_S)
    pad = round(PAD_S / FRAME_S)
    start = last = None
    for i in [*np.flatnonzero(mask), None]:
        if start is not None and (i is None or i - last > max_gap):
            if (last + 1 - start) * FRAME_S >= MIN_SEGMENT_S:
                lo, hi = max(0, start - pad), min(len(mask), last + 1 + pad)
                edges = [lo, *cut_points(level, lo, hi), hi]
                segments += [Segment(speaker, a * FRAME_S, b * FRAME_S) for a, b in pairwise(edges)]
            start = None
        if i is not None:
            start = i if start is None else start
            last = i
    return segments


def drop_echo(mine: list[Segment], their_mask: np.ndarray) -> list[Segment]:
    """Without headphones the microphone also hears the other side.  A microphone segment
    that is mostly covered by the other side's speech is that echo, so it is left out."""
    kept = []
    for segment in mine:
        lo, hi = int(segment.start / FRAME_S), int(np.ceil(segment.end / FRAME_S))
        covered = their_mask[lo:hi]
        if len(covered) == 0 or float(np.mean(covered)) < ECHO_OVERLAP:
            kept.append(segment)
    return kept


def to_turns(segments: list[Segment]) -> list[Segment]:
    """Order the transcribed segments by time and join consecutive ones from one speaker."""
    turns: list[Segment] = []
    for segment in sorted((s for s in segments if s.text.strip()), key=lambda s: s.start):
        if turns and turns[-1].speaker == segment.speaker:
            turns[-1].end = segment.end
            turns[-1].text += " " + segment.text.strip()
        else:
            turns.append(Segment(segment.speaker, segment.start, segment.end, segment.text.strip()))
    return turns


def transcript_file(folder: Path) -> Path:
    """Where a meeting's transcript is written: beside the audio and named after it
    ("Meeting 2026-01-05 1430 transcript.md"), so that it can be found by its date."""
    return folder / f"Meeting {folder.name} transcript.md"


def latest_without_transcript(meetings: Path) -> Path | None:
    """The newest meeting's folder, if it has no transcript yet; otherwise None.  A folder is
    a meeting when it holds the packed audio, or the WAV files kept when packing failed."""
    if not meetings.is_dir():
        return None
    for folder in sorted((f for f in meetings.iterdir() if f.is_dir()), reverse=True):
        if any(folder.glob("*.m4a")) or (folder / "me.wav").exists():
            return None if any(folder.glob("*transcript.md")) else folder  # also the plain name of older ones
    return None


def started(folder_name: str) -> str:
    """A recording's folder name ("2026-01-05 1430") as "5 January, 14:30"."""
    try:
        when = datetime.strptime(folder_name, "%Y-%m-%d %H%M")
    except ValueError:
        return folder_name
    return f"{when.day} {when:%B, %H:%M}"


def clock(seconds: float) -> str:
    whole = int(seconds)
    hours, minutes, secs = whole // 3600, whole % 3600 // 60, whole % 60
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def render(turns: list[Segment], *, title: str, duration_s: float) -> str:
    lines = [f"# {title}", "", f"Length: {clock(duration_s)}", ""]
    if not turns:
        lines += ["No speech was found in this recording.", ""]
    for turn in turns:
        lines += [f"**[{clock(turn.start)}] {turn.speaker}:** {turn.text}", ""]
    return "\n".join(lines)
