# Setting up RecordAll: instructions for an AI agent

RecordAll records a call on a Windows 11 PC, whatever app the call is in, and makes a
transcript of it on request. It does not run on its own. It runs on VoiceTo's Python
environment, uses VoiceTo's speech recognition for transcripts and takes its look from the
launcher's folder, so it needs the folders `VoiceTo` and `Productivity Tools` beside its own,
and ffmpeg.

So RecordAll is installed with the Productivity Tools suite, as one of five folders side by
side. Do not install it from this repository alone. Go by the suite's instructions:

- https://github.com/Imhasly/productivity-tools (its `AGENTS.md`), which you can read at
  `https://raw.githubusercontent.com/Imhasly/productivity-tools/main/AGENTS.md`

They say what to ask the person first, how to install, how to check that it worked and what
to do if something is still to do. Before you start, tell the person what the suite's install
brings with it: all five tools, and a download of about 4.3 GB, nearly all of it VoiceTo's
two AI models. RecordAll's transcripts are made with one of them. Beside that download, the
two tools RecordAll does not use, MarkIt and ProjectTrack, add under 2 MB.

Once the suite is installed, tell the person these things about RecordAll:

- **Tell the people on a call that it is being recorded.** The law on recording calls differs
  from country to country, and it is theirs to follow.
- **Start and stop:** click the RecordAll row in **Productivity tools**. The same click stops
  and saves.
- **Where their meetings go:** `Documents\Productivity Tools\Meetings`, one folder for each
  call, named for its date and time, holding the recording and, if they ask for one, the
  transcript.
- **ffmpeg, if this install added it:** ask them to sign out of Windows and in again once
  before they record a call. RecordAll, started from the desktop, may not find ffmpeg until
  then.
- **Microphone:** Windows must allow desktop apps to use the microphone (Settings, Privacy &
  security, Microphone).
- **That data is theirs and stays on the PC.** Never commit, upload or paste it anywhere.

RecordAll's `README.md` says how to use it and how it works.
