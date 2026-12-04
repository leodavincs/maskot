# Notes for coding agents

## Staging a mascot (writing plan.json)

Read [`skills/maskot/SKILL.md`](skills/maskot/SKILL.md): staging rules, the layout table, the plan schema and a
full example. In short: change pose at phrase starts, hold shots 0.6 to 2 s, mascot big on one side with
content on the other, corner when the content is full screen, close-up about 2 s for emphasis, multiples rare
and arriving 0.2 to 0.5 s apart, upside-down only as spice, mascot off screen about a third of the time.

## Working on maskot itself

- Python 3.10+, dependencies numpy and Pillow only; ffmpeg on PATH for audio and video.
- Run `python -m pytest`. Tests that need ffmpeg skip without it. Commands are tested through
  `python -m maskot ...`; the mark page is tested with `--no-open` and never opens a browser.
- Layout of the package:
  - `lipsync.py` shapes, letter schedule, loudness envelope, smoothed mouth state; `rules/` language rules
  - `mascot.py` mascot.json; `mouth.py` drawn and image mouths; `detect.py` head and mouth detection
  - `stage.py` layouts and placement; `plan.py` plan.json; `render.py` frame loop; `media.py` ffmpeg
  - `mark.py` + `web/mark.html` the marking page; `check.py` contact sheet; `words.py` word timings; `cli.py`
- The default numbers are pinned by the original prototype (see `docs/SPEC.md`); change them only on purpose
  and update the tests that pin them.
- Rendering must stay deterministic (no unseeded randomness) and must pipe raw RGBA frames to ffmpeg
  (no per-frame files). No network calls; `maskot words` relies on an optional whisper package.
- Use pathlib and subprocess argument lists (no `shell=True`) so it keeps working on macOS, Linux and Windows.
- Keep code, comments, CLI text and docs in English; `README.tr.md` is the Turkish readme.
- The example mascot is drawn by `examples/make_blob.py`; regenerate it instead of editing its files by hand.
