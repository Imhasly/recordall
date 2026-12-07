"""The transcript card: one click turns a saved recording into a transcript.

RecordAll opens it when a recording has been saved.  It offers the transcript for
half a minute and then closes by itself.  Run on its own (a shortcut to it works) it offers the
latest recording, if that has no transcript yet, and stays until it is closed.  The work is
done by transcribe.py with VoiceTo's offline engine: nothing leaves the laptop.

Run with VoiceTo's Python:  pythonw transcript_card.py ["<a meeting's folder>"] [--closes]
"""

from __future__ import annotations

import logging
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "Productivity Tools"))  # ui.py, the shared look

import ui

import transcript as tr

log = logging.getLogger("meeting.transcript_card")

W, H = 240, 132
BUTTON = (62, 94, 178, 118)  # left, top, right, bottom
BAR = (18, 104, 222, 107)  # the progress bar, where the button was
OFFER_S = 30  # opened by the recorder, the card closes itself after this long if it is not used
BELOW_RECORDER = 312  # the recorder's card is 300 high: sit under it, so a new recording does not cover this


class Window:
    """`state` is "offer" (the button is showing), "working", "done", "failed" or "none"
    (there is no recording waiting for a transcript)."""

    def __init__(self, folder: Path | None, closes: bool) -> None:
        self.folder = folder
        self.state = "offer" if folder else "none"
        now = time.monotonic()
        self.deadline = now + OFFER_S if folder and closes else None if folder else now + 6
        self.done = self.total = 0  # pieces of speech, set by the transcribing thread
        self.result: Path | None = None
        self.failed = False

        self.card = card = ui.Card(W, H, on_close=self.close, on_top=True, top_right=True)
        x, y = card.position
        card.root.geometry(f"+{x}+{y + round(BELOW_RECORDER * card.k)}")
        k, canvas = card.k, card.canvas
        left, top, right, bottom = BUTTON

        def pill(draw, s):
            draw.rounded_rectangle([left * s, top * s, right * s, bottom * s], radius=12 * s, fill=ui.ACCENT)

        card.header("Transcript")
        name = tr.started(folder.name) if folder else "Nothing waiting"
        card.text(W / 2, 54, "Bahnschrift SemiBold", 15, ui.TEXT, text=name)
        self.status = card.text(W / 2, 76, "Bahnschrift", 10.5, ui.DIM)
        shown = "normal" if folder else "hidden"
        self.button = [
            card.image(ui.paint(k, W, H, pill), crop=True, state=shown),
            card.text(W / 2, (top + bottom) / 2, "Bahnschrift SemiBold", 9, ui.CARD, text=ui.spaced("TRANSCRIBE"),
                      state=shown),
        ]  # fmt: skip
        a, b, c, d = (edge * k for edge in BAR)
        self.bar = [canvas.create_rectangle(a, b, c, d, fill=ui.UNLIT, outline="", state="hidden"),
                    canvas.create_rectangle(a, b, a, d, fill=ui.ACCENT, outline="", state="hidden")]  # fmt: skip
        card.areas["transcribe"] = lambda px, py: self.state == "offer" and left <= px <= right and top <= py <= bottom
        card.clicked = lambda _name: self.start()
        self.tick()

    def tick(self) -> None:
        canvas, root, now = self.card.canvas, self.card.root, time.monotonic()
        if self.state == "working" and self.result:
            self.state, self.deadline = "done", now + 2
            subprocess.Popen(["explorer.exe", f"/select,{self.result}"])
        elif self.state == "working" and self.failed:
            self.state = "failed"
        if self.deadline and now >= self.deadline:
            self.close()
            return
        title = "Meeting Transcript"
        if self.state == "offer":
            text = f"Saved. Closes in {math.ceil(self.deadline - now)} s" if self.deadline else "No transcript yet"
        elif self.state == "working":
            text = f"{self.done} of {self.total}" if self.total else "Finding the speech"
            title = f"Transcribing {text} · {title}" if self.total else f"Transcribing · {title}"
            a, b, c, d = (edge * self.card.k for edge in BAR)
            canvas.coords(self.bar[1], a, b, a + (c - a) * (self.done / self.total if self.total else 0), d)
        elif self.state == "done":
            text = "Done"
        elif self.state == "failed":
            text = "It did not work: see recorder.log"
        else:
            text = "The latest recording has its transcript"
        canvas.itemconfig(self.status, text=text)
        root.title(title)
        root.after(200, self.tick)

    def start(self) -> None:
        self.state, self.deadline = "working", None
        for item in self.button:
            self.card.canvas.itemconfig(item, state="hidden")
        for item in self.bar:
            self.card.canvas.itemconfig(item, state="normal")
        threading.Thread(target=self.work, name="transcribe", daemon=True).start()

    def work(self) -> None:
        try:
            import transcribe  # here, not at the top: it loads the speech engine's libraries

            self.result = transcribe.transcribe_folder(self.folder, self.progress)
        except Exception:
            log.exception("the transcript failed")
            self.failed = True

    def progress(self, done: int, total: int) -> None:
        self.done, self.total = done, total

    def close(self) -> None:
        self.card.root.destroy()


def main() -> None:
    logging.basicConfig(
        filename=HERE / "recorder.log", level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
    )
    ui.sharp()
    given = [argument for argument in sys.argv[1:] if argument != "--closes"]
    folder = Path(given[0]) if given else tr.latest_without_transcript(ui.saved_files("Meetings"))
    try:
        Window(folder, closes="--closes" in sys.argv).card.root.mainloop()
    except Exception:
        log.exception("the transcript card crashed")
        raise


if __name__ == "__main__":
    main()
