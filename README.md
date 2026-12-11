# RecordAll

Records a call on this laptop, whatever app it is in (WhatsApp, Google Meet, Teams): the
microphone and the laptop's own sound, saved as one small audio file. Built 12 November 2026.
Nothing leaves the laptop and nothing is transcribed automatically.

![Recording, with the microphone being heard](preview.png) ![The transcript card](preview-transcript.png)

## Install
RecordAll is installed with the Productivity Tools suite. It does not run on its own: it uses
two of the suite's other tools (see "How it works").

**The quick way.** Paste this one line into PowerShell. It installs the whole suite:

    irm https://raw.githubusercontent.com/Imhasly/productivity-tools/main/install.ps1 | iex

It installs Git and Python 3.12 if they are missing, puts the suite in `Productivity Tools
Suite` in your user folder, fetches the five tools, installs what they need and puts a
**Productivity tools** icon on the desktop. RecordAll is one of the rows in the window that
icon opens. Nearly all of the download is VoiceTo's two AI models, about 4.3 GB together,
which make RecordAll's transcripts too. https://github.com/Imhasly/productivity-tools says
more about them.

**With an AI agent** (Claude Code or similar). Point it at
https://github.com/Imhasly/productivity-tools and ask it to set the suite up. That
repository's `AGENTS.md` gives it the steps, the checks and what to ask you first; the
[`AGENTS.md`](AGENTS.md) here sends an agent there. It needs to be an agent that can run
commands on your PC; a chat window alone cannot install anything.

## Use
- **Tell the people on the call that you are recording.** The law on recording calls differs
  from country to country, and it is yours to follow.
- **Start:** click its row in **Productivity tools**, or run `recorder.py` (a desktop
  shortcut to it can carry a hotkey such as **Ctrl+Alt+M**). A dark card opens at the top
  right showing the time and a ring: the left half (amber) is the level of "Me", the
  microphone; the right half (blue) is "Them", the laptop's sound. Each fills from the bottom
  as that side gets louder. Above each name, five dots grow into moving lines while that
  side is heard. A side that stays a row of grey dots is not being recorded: check the
  microphone, or which speaker the call is playing through.
- **Stop:** the same again (the Productivity tools row, or the shortcut or its hotkey), or
  the red button. "Close window" on its taskbar button also stops and saves.
- **Out of the way:** the – at the top right minimises it; it keeps recording. Drag the card
  to move it. It stays on top of other windows until minimised.
- **Result:** each meeting gets a folder named for its date and time in
  `Documents\Productivity Tools\Meetings`, holding `Meeting <date time>.m4a` (left channel =
  me, right = them, about 29 MB an hour; this needs ffmpeg, see "How it works"). Explorer
  opens with the file selected. The transcript and any summary go in the same folder, so
  everything about one meeting is together.

## Transcript on request
- **One click:** when a recording has been saved, a small **Transcript** card opens below
  where the recorder was. Click **TRANSCRIBE**. It counts through the pieces of speech (a few
  minutes for an hour-long call), then shows the transcript in Explorer and closes. Left
  alone, the card closes itself after half a minute and nothing is transcribed.
- **Later:** run `transcript_card.py` with VoiceTo's `pythonw` (a shortcut to it works). It
  offers the latest recording if that has no transcript yet, and stays until you close it.
- **By command**, for any meeting's folder:

      "..\VoiceTo\.venv\Scripts\python.exe" transcribe.py "%USERPROFILE%\Documents\Productivity Tools\Meetings\<date time>"

The transcript is made with VoiceTo's offline Parakeet engine and VoiceTo's name
replacements. It is written beside the audio as `Meeting <date time> transcript.md`,
labelled Me and Them, so a search of Documents for a date or for "transcript" finds it.

## Summary as a PDF
`summary.py` lays a meeting summary out as a PDF: a title, one line about the meeting, an
actions table (who, action), sections of bullets and a closing note. It does the layout only.
The words come from a JSON file, written by you or by an assistant that has read the
transcript; the top of `summary.py` shows the form. It needs ReportLab, so it runs on the
installed Python, not VoiceTo's:

    py -3.12 summary.py content.json "<the meeting's folder>\<Project> - Meeting Summary <date>.pdf"

## How it works
- `recorder.py`: the window and the two recording threads. The window's look (dark frameless
  card, smooth shapes) comes from `..\Productivity Tools\ui.py`. It runs on VoiceTo's Python
  (`..\VoiceTo\.venv`); the one extra library, `soundcard` (captures what the speakers play),
  is in `lib\` so VoiceTo's own environment is untouched. A second start signals the running
  one to stop (a named Windows event), which is what makes the icon and hotkey a toggle.
- It records the Windows **default** microphone and **default** speaker, and follows them if
  they change mid-call (headphones plugged in). A call app set to a different device is not
  captured on that side: that half of the ring stays dark.
- `transcript.py`: pure logic (find speech, drop the microphone's echo of the other side,
  lay out turns). `transcribe.py`: reads the audio and runs the engine.
- `transcript_card.py`: the Transcript card. The recorder starts it as a program of its own
  when a recording is saved, so another recording can begin while a transcript is being made.
- Tests: `"..\VoiceTo\.venv\Scripts\python.exe" -m pytest tests`. The tests of `summary.py`
  are skipped there, because VoiceTo's environment has no ReportLab.
- A desktop shortcut can carry a hotkey (shortcut Properties, "Shortcut key").
- It needs two folders beside its own, under exactly these names: `VoiceTo` (it runs on
  VoiceTo's Python environment and uses its speech engine for transcripts) and
  `Productivity Tools`, the launcher's folder, because `recorder.py` and `transcript_card.py`
  take the shared look (`ui.py`) from there. The suite's installer arranges this: it puts the
  launcher in `Productivity Tools` and fetches RecordAll beside it. A plain `git clone` of
  productivity-tools gives a folder named `productivity-tools` instead, which RecordAll does
  not find: give the clone the name `Productivity Tools`, or rename the folder. Run this in
  the folder that holds the `RecordAll` folder:

      git clone https://github.com/Imhasly/productivity-tools "Productivity Tools"

  Without that folder RecordAll does not start, and started from its row or a shortcut (with
  `pythonw`) it shows no message.
- ffmpeg on the PATH is needed to save a recording as one `.m4a`. Without it the two WAV
  files, `me.wav` and `them.wav`, are kept in the meeting's folder instead. A transcript
  can be made from those WAV files without ffmpeg, but reading an `.m4a` for a transcript
  needs it.
- `lib\` holds the `soundcard` library, which has its own licence there (BSD 3-Clause).
  Everything else is under the MIT licence: see `LICENSE`.
- Your meetings are in Documents, not in this folder, so they are never part of the
  repository; `recorder.log` here is ignored by git. On a PC where Documents is backed up to
  OneDrive, the recordings are backed up with it.

## Not done
- No trigger from VoiceTo's Caps Lock key (for example Shift+Caps Lock); that would be a
  change inside VoiceTo.
- Everyone on the far end is one channel ("Them"), and people sharing your microphone are
  one channel ("Me"): the transcript does not tell them apart.
- Without headphones the microphone also hears the far end. Most of that echo is dropped
  from the transcript, but some lines can still appear twice.
- Used on real calls, with laptop speakers and with Bluetooth headphones.
