"""Write a transcript of a saved meeting recording, on request, with VoiceTo's offline
Parakeet engine.  Nothing leaves the laptop.

Run with VoiceTo's Python:  python transcribe.py "<a meeting's folder>"
It writes the transcript beside the audio, named after it ("Meeting <date time> transcript.md")
and labelled Me (microphone) and Them (laptop sound).
"""

from __future__ import annotations

import dataclasses
import logging
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

import transcript as tr

log = logging.getLogger("meeting.transcribe")

ME, THEM = "Me", "Them"


def load_channels(folder: Path) -> dict[str, np.ndarray]:
    """The two sides as float32 at 16 kHz: from the packed .m4a (left = me, right = them),
    or from the two WAV files when packing did not happen."""
    packed = sorted(folder.glob("*.m4a"))
    if not packed:
        from voiceto.audio import load_wav

        return {ME: load_wav(folder / "me.wav"), THEM: load_wav(folder / "them.wav")}
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg is needed to read the recording but was not found")
    command = [ffmpeg, "-loglevel", "error", "-i", str(packed[0]), "-f", "s16le", "-ac", "2",
               "-ar", str(tr.SAMPLE_RATE), "-"]  # fmt: skip
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    stereo = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
    return {ME: stereo[:, 0], THEM: stereo[:, 1]}


def load_engine():
    """VoiceTo's engine and text rules, with the user's VoiceTo settings (names, replacements)."""
    from voiceto import cli, paths, textproc
    from voiceto.config import load_config

    cfg = load_config(paths.config_path())
    cli.configure_hf_env(cfg)
    engine = cli.make_loader(cfg).get()
    engine.load()
    # dictation commands ("new line", "full stop") must not fire on ordinary conversation
    text_cfg = dataclasses.replace(cfg.text, voice_commands=False, append_space=False)
    return engine, lambda raw: textproc.process(raw, text_cfg)


def transcribe_folder(folder: Path, progress=None) -> Path:
    """Write the transcript in `folder` and return it.  `progress(done, total)` is called before
    each piece of speech; without it the count is printed."""
    channels = load_channels(folder)
    levels = {name: tr.frame_rms(audio) for name, audio in channels.items()}
    masks = {name: tr.speech_mask(audio) for name, audio in channels.items()}
    mine = tr.drop_echo(tr.find_segments(levels[ME], masks[ME], ME), masks[THEM])
    segments = mine + tr.find_segments(levels[THEM], masks[THEM], THEM)

    engine, tidy = load_engine()
    for done, segment in enumerate(segments, start=1):
        if progress:
            progress(done, len(segments))
        else:
            print(f"\r{done} of {len(segments)}", end="", flush=True, file=sys.stderr)
        lo, hi = int(segment.start * tr.SAMPLE_RATE), int(segment.end * tr.SAMPLE_RATE)
        segment.text = tidy(engine.transcribe(channels[segment.speaker][lo:hi]))
    if not progress:
        print(file=sys.stderr)

    try:
        started = datetime.strptime(folder.name, "%Y-%m-%d %H%M")
        title = f"Meeting, {started.day} {started:%B %Y at %H:%M}"
    except ValueError:
        title = f"Meeting, {folder.name}"
    duration_s = max(len(audio) for audio in channels.values()) / tr.SAMPLE_RATE
    out = tr.transcript_file(folder)
    out.write_text(tr.render(tr.to_turns(segments), title=title, duration_s=duration_s), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(transcribe_folder(Path(sys.argv[1])))
