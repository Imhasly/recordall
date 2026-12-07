"""RecordAll: start it and it records the microphone ("me") and whatever the laptop
plays ("them": WhatsApp, Google Meet, Teams, anything).  Start it again, or press Stop, and it
saves the recording as one small audio file, in Productivity Tools\\Meetings in Documents.
Nothing leaves the laptop, and nothing is
transcribed unless asked: once it has saved, it opens the transcript card (transcript_card.py),
which offers a transcript at one click.

Started from the Productivity tools launcher, or with VoiceTo's pythonw (no console).
The window's look comes from ui.py in the Productivity Tools folder.
"""

from __future__ import annotations

import ctypes
import logging
import math
import shutil
import subprocess
import sys
import threading
import time
import warnings
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))  # soundcard lives here so VoiceTo's own packages stay untouched
sys.path.insert(0, str(HERE.parent / "Productivity Tools"))  # ui.py, the shared look

import ui

from transcript import SAMPLE_RATE, clock

log = logging.getLogger("meeting.recorder")

BLOCK = SAMPLE_RATE // 10  # read the devices 0.1 s at a time
DEVICE_CHECK_S = 2.0  # how often to look for a changed default device (headphones plugged in)
STOP_EVENT_NAME = "MeetingRecorderStop"  # a second start signals this instead of recording twice

# The window, at 100% size: a ring around the time, its left half a level meter for "me" and
# its right half one for "them", each filling from the bottom up.
W, H = 240, 300
DIAL_X, DIAL_Y, RING_R, RING_W, DISC_R = 120, 128, 88, 9, 74
SEGMENTS, SEGMENT_DEG = 10, 15.6  # per side
STOP_BUTTON = (120, 256, 23)  # x, y, radius
SIDES = {"me": ui.ACCENT, "them": ui.BLUE}

# Above each side's name: five dots that grow into moving lines with that side's loudness.  A
# side that is not being heard stays a still row of dots, so a dead microphone shows at once.
BARS, BAR_W, BAR_GAP, BAR_MAX, BAR_STEPS = 5, 3.5, 4.5, 22.0, 8  # count; width, gap, tallest; levels
BAR_SHAPES = ((0.55, 0.85, 1.0, 0.7, 0.45), (0.45, 1.0, 0.7, 0.9, 0.6), (0.6, 0.7, 0.9, 1.0, 0.5))  # three frames
BARS_AT = {"me": (50, 222), "them": (190, 222)}  # the middle of each side's bars


class Channel(threading.Thread):
    """Records one side to a mono WAV file.  `kind` is "me" (the default microphone) or
    "them" (the sound of the default speaker).  It follows the Windows default device when
    that changes, and fills any gap with silence so both files stay in step with the clock."""

    def __init__(self, kind: str, path: Path, started: float, stop: threading.Event) -> None:
        super().__init__(name=f"record-{kind}", daemon=True)
        self.kind, self.path, self.started, self.stop_event = kind, path, started, stop
        self.level = 0.0  # loudness of the latest block, for the meter
        self.written = 0

    def _device(self):
        import soundcard as sc

        if self.kind == "me":
            return sc.default_microphone()
        return sc.get_microphone(sc.default_speaker().id, include_loopback=True)

    def _write(self, wav: wave.Wave_write, block: np.ndarray) -> None:
        wav.writeframes((np.clip(block, -1.0, 1.0) * 32767).astype(np.int16).tobytes())
        self.written += len(block)

    def _catch_up(self, wav: wave.Wave_write) -> None:
        behind = int((time.monotonic() - self.started) * SAMPLE_RATE) - self.written
        if behind > BLOCK * 2:
            self._write(wav, np.zeros(behind, dtype=np.float32))

    def run(self) -> None:
        with wave.open(str(self.path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            while not self.stop_event.is_set():
                try:
                    device = self._device()
                    log.info("%s: recording from %s", self.kind, device.name)
                    self._catch_up(wav)
                    with device.recorder(samplerate=SAMPLE_RATE, channels=1) as recorder:
                        checked = time.monotonic()
                        while not self.stop_event.is_set():
                            block = recorder.record(numframes=BLOCK)[:, 0]
                            self._write(wav, block)
                            self.level = float(np.sqrt(np.mean(np.square(block))))
                            if time.monotonic() - checked > DEVICE_CHECK_S:
                                checked = time.monotonic()
                                if self._device().id != device.id:
                                    break  # the default device changed: reopen on the new one
                except Exception:  # a device that vanished must not end the recording
                    log.exception("%s: device problem, retrying", self.kind)
                    self.level = 0.0
                    self.stop_event.wait(1.0)
            self._catch_up(wav)


def pack_audio(folder: Path) -> Path:
    """Replace the two WAV files with one small stereo file (left = me, right = them) and
    return it.  The WAV files are kept, and the folder returned, when ffmpeg is missing or fails."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        log.warning("ffmpeg not found; keeping the WAV files")
        return folder
    out = folder / f"Meeting {folder.name}.m4a"
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-i", str(folder / "me.wav"), "-i", str(folder / "them.wav"),
        "-filter_complex", "[0:a][1:a]join=inputs=2:channel_layout=stereo[a]", "-map", "[a]",
        "-c:a", "aac", "-b:a", "64k", str(out),
    ]  # fmt: skip
    result = subprocess.run(
        command, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW, check=False
    )
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        log.warning("ffmpeg failed (%s); keeping the WAV files", result.stderr.strip())
        return folder
    (folder / "me.wav").unlink()
    (folder / "them.wav").unlink()
    return out


def segment_angles(side: str, index: int) -> tuple[float, float]:
    """Where meter segment `index` (0 = lowest) sits on the ring, in degrees (0 = three
    o'clock, clockwise): "me" climbs the left side, "them" the right."""
    start = 102 + index * SEGMENT_DEG if side == "me" else 78 - (index + 1) * SEGMENT_DEG
    return start, start + SEGMENT_DEG


def meter(level: float) -> int:
    """How many segments a loudness lights.  Square root: quiet speech still shows."""
    return min(SEGMENTS, round(level**0.5 * 2 * SEGMENTS))


def bar_level(level: float) -> int:
    """How far the bars grow for a loudness: 0 (dots) to BAR_STEPS.  Square root, as for the
    ring, so that room noise on a live microphone already moves them a little."""
    return min(BAR_STEPS, round(level**0.5 * 2.5 * BAR_STEPS))


def bar_heights(level: int, shape: tuple) -> list[float]:
    """Each bar's height at a level: BAR_W at 0 (as tall as it is wide: a dot), and at the top
    level the tallest bar of the shape reaches BAR_MAX."""
    return [BAR_W + (BAR_MAX - BAR_W) * level / BAR_STEPS * part for part in shape]


def bars_picture(k: float, colour: str, level: int, shape: tuple) -> Image.Image:
    """One frame of a side's bars: grey dots at level 0, lines in the side's colour above it."""

    def painter(draw, s):
        for index, height in enumerate(bar_heights(level, shape)):
            x, top = index * (BAR_W + BAR_GAP), (BAR_MAX - height) / 2
            draw.rounded_rectangle([x * s, top * s, (x + BAR_W) * s, (top + height) * s], radius=BAR_W / 2 * s,
                                   fill=colour if level else ui.EDGE)  # fmt: skip

    return ui.paint(k, BARS * BAR_W + (BARS - 1) * BAR_GAP, BAR_MAX, painter)


def ring(draw, s: float, side: str, colour: str) -> None:
    for index in range(SEGMENTS):
        ui.arc_segment(draw, DIAL_X * s, DIAL_Y * s, RING_R * s, RING_W * s, *segment_angles(side, index), colour)


def lit_segment(side: str, index: int, colour: str, k: float) -> tuple[Image.Image, tuple[float, float]]:
    """One meter segment lit up, with its glow, as a small picture and where it goes on the card."""
    start, end = segment_angles(side, index)
    middle, half = math.radians((start + end) / 2), 36  # the picture is the segment plus room for the glow
    left = round((DIAL_X + RING_R * math.cos(middle) - half) * k) / k  # on a whole pixel, to sit exactly
    top = round((DIAL_Y + RING_R * math.sin(middle) - half) * k) / k  # over the unlit segment beneath

    def painter(draw, s):
        ui.arc_segment(draw, (DIAL_X - left) * s, (DIAL_Y - top) * s, RING_R * s, RING_W * s, start, end, colour)

    return ui.with_glow(ui.paint(k, 2 * half, 2 * half, painter), colour, 7 * k), (left, top)


def icon(px: int = 256) -> Image.Image:
    """A red dot inside the two meters, for the taskbar and the desktop shortcut."""

    def painter(draw, s):
        mid = px * s / 2
        ui.circle(draw, mid, mid, mid, fill=ui.CARD)
        ui.arc_segment(draw, mid, mid, mid * 0.68, mid * 0.17, 110, 250, ui.ACCENT)
        ui.arc_segment(draw, mid, mid, mid * 0.68, mid * 0.17, -70, 70, ui.BLUE)
        ui.circle(draw, mid, mid, mid * 0.27, fill=ui.RED)

    return ui.paint(1, px, px, painter)


class Window:
    def __init__(self, stop_requested) -> None:
        self.stop_requested = stop_requested  # () -> bool: has a second start asked us to stop?
        self.folder = ui.saved_files("Meetings") / datetime.now().strftime("%Y-%m-%d %H%M")
        self.folder.mkdir(parents=True, exist_ok=True)
        self.stop_event = threading.Event()
        self.started = time.monotonic()
        self.channels = [Channel(kind, self.folder / f"{kind}.wav", self.started, self.stop_event)
                         for kind in SIDES]  # fmt: skip
        self.saved: Path | None = None
        self.shown = dict.fromkeys(SIDES, 0)  # segments lit on each meter
        self.bar_shown = dict.fromkeys(SIDES, 0)  # how far each side's bars have grown
        self.bar_item = dict.fromkeys(SIDES)  # the frame of bars on show for each side
        self.frame = 0

        # closing from the taskbar stops and keeps the recording, so there is no separate close button
        self.card = card = ui.Card(W, H, on_close=self.stop, close_button=False, on_top=True, top_right=True)
        card.icon(icon(64))
        k = card.k
        x, y, r = STOP_BUTTON

        def base(draw, s):
            ui.circle(draw, DIAL_X * s, DIAL_Y * s, DISC_R * s, fill=ui.DISC)
            for side in SIDES:
                ring(draw, s, side, ui.UNLIT)
            ui.circle(draw, x * s, y * s, r * s, fill=ui.RED)
            draw.rounded_rectangle([(x - 7.5) * s, (y - 7.5) * s, (x + 7.5) * s, (y + 7.5) * s], radius=2.5 * s,
                                   fill=ui.TEXT)  # fmt: skip

        card.image(ui.paint(k, W, H, base, ui.CARD))
        card.header("RecordAll")
        self.lights = {}
        for side, colour in SIDES.items():
            self.lights[side] = []
            for index in range(SEGMENTS):
                picture, at = lit_segment(side, index, colour, k)
                self.lights[side].append(card.image(picture, at=at, state="hidden"))
        self.dot = card.image(
            ui.paint(k, W, H, lambda draw, s: ui.circle(draw, DIAL_X * s, (DIAL_Y - 37) * s, 3.5 * s, fill=ui.RED)),
            crop=True,
        )
        self.time = card.text(DIAL_X, DIAL_Y - 1, "Bahnschrift SemiBold", 40, ui.TEXT)
        self.status = card.text(DIAL_X, DIAL_Y + 36, "Bahnschrift", 9, ui.RED, text=ui.spaced("RECORDING"))
        for side, label_x, name, what in (("me", 50, "ME", "microphone"), ("them", 190, "THEM", "laptop sound")):
            card.text(label_x, 249, "Bahnschrift SemiBold", 11, SIDES[side], text=ui.spaced(name))
            card.text(label_x, 265, "Bahnschrift Light", 9.5, ui.DIM, text=what)
        self.bars = {}  # side -> level -> frame -> a picture on the card, drawn once and shown in turn
        for side, colour in SIDES.items():
            bx, by = BARS_AT[side]
            at = (bx - (BARS * BAR_W + (BARS - 1) * BAR_GAP) / 2, by - BAR_MAX / 2)
            self.bars[side] = [[card.image(bars_picture(k, colour, level, shape), at=at, state="hidden")
                                for shape in BAR_SHAPES] for level in range(BAR_STEPS + 1)]  # fmt: skip
            self.show_bars(side, 0)
        card.areas["stop"] = lambda px, py: (px - x) ** 2 + (py - y) ** 2 <= (r + 4) ** 2
        card.clicked = lambda _name: self.stop()

        for channel in self.channels:
            channel.start()
        self.tick()

    def tick(self) -> None:
        if self.stop_event.is_set():
            return
        if self.stop_requested():
            self.stop()
            return
        canvas, elapsed = self.card.canvas, time.monotonic() - self.started
        text = clock(elapsed)
        size = 40 if len(text) <= 5 else 31  # an hour or more needs narrower figures
        canvas.itemconfig(self.time, text=text, font=("Bahnschrift SemiBold", -round(size * self.card.k)))
        canvas.itemconfig(self.dot, state="normal" if elapsed % 1.2 < 0.7 else "hidden")  # the red dot blinks
        self.card.root.title(f"Recording {text} · RecordAll")
        self.frame += 1
        for channel in self.channels:  # a meter jumps up at once and falls back a segment at a time
            self.shown[channel.kind] = max(meter(channel.level), self.shown[channel.kind] - 1)
            self.light(channel.kind, self.shown[channel.kind])
            self.bar_shown[channel.kind] = max(bar_level(channel.level), self.bar_shown[channel.kind] - 1)
            self.show_bars(channel.kind, self.bar_shown[channel.kind])
        self.card.root.after(100, self.tick)

    def light(self, side: str, count: int) -> None:
        for index, item in enumerate(self.lights[side]):
            self.card.canvas.itemconfig(item, state="normal" if index < count else "hidden")

    def show_bars(self, side: str, level: int) -> None:
        """Show that side's bars at a level; the frame changes five times a second, so they move."""
        item = self.bars[side][level][self.frame // 2 % len(BAR_SHAPES)]
        if item != self.bar_item[side]:
            if self.bar_item[side] is not None:
                self.card.canvas.itemconfig(self.bar_item[side], state="hidden")
            self.card.canvas.itemconfig(item, state="normal")
            self.bar_item[side] = item

    def stop(self) -> None:
        if self.stop_event.is_set():
            return
        self.stop_event.set()
        canvas = self.card.canvas
        canvas.itemconfig(self.status, text=ui.spaced("SAVING"), fill=ui.DIM)
        canvas.itemconfig(self.dot, state="hidden")
        for side in SIDES:
            self.light(side, 0)
            self.show_bars(side, 0)
        self.card.root.title("Saving · RecordAll")
        threading.Thread(target=self.save, name="save", daemon=True).start()
        self.wait()

    def save(self) -> None:
        try:
            for channel in self.channels:
                channel.join()
            self.saved = pack_audio(self.folder)
        except Exception:  # the WAV files are already on disk
            log.exception("saving failed")
            self.saved = self.folder

    def wait(self) -> None:
        if self.saved is None:
            self.card.root.after(200, self.wait)
            return
        target = self.saved
        subprocess.Popen(["explorer.exe", f"/select,{target}" if target.is_file() else str(target)])
        # offer the transcript, in a card of its own so that another recording can start meanwhile
        subprocess.Popen([sys.executable, str(HERE / "transcript_card.py"), str(self.folder), "--closes"])
        self.card.root.destroy()


def main() -> None:
    logging.basicConfig(
        filename=HERE / "recorder.log", level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
    )
    warnings.filterwarnings("ignore", message="data discontinuity")
    ui.sharp()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateEventW.restype = ctypes.c_void_p
    kernel32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.SetEvent.argtypes = [ctypes.c_void_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    event = kernel32.CreateEventW(None, True, False, STOP_EVENT_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: a recording is running, so this start means stop
        kernel32.SetEvent(event)
        return
    try:
        Window(lambda: kernel32.WaitForSingleObject(event, 0) == 0).card.root.mainloop()
    except Exception:
        log.exception("recorder crashed")
        raise


if __name__ == "__main__":
    main()
