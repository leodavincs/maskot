# Status (v0.1.0)

All ten plan tasks are done, plus the fixes from an independent review (below). `python -m pytest`:
139 passed, 0 skipped, about 14 s (macOS, Python 3.13, ffmpeg 8.1). `python -m compileall` is clean.

## What works (each of these was run)

- `maskot render`: plan to mp4 (H.264 over a colour or image), mov (ProRes 4444, `yuva444p12le`, alpha) and webm
  (VP9 with alpha). Options: `--from`/`--to`, `--no-audio`, `--background` (overrides the plan), `--quiet`. Raw
  RGBA frames go straight into ffmpeg, with no per-frame files. If ffmpeg dies mid-render (a broken pipe on
  POSIX, `OSError(EINVAL)` on Windows), its error output is shown and the command exits with code 2. The
  example (6 s, 1920x1080, 30 fps) renders in about 4 s.
- Lip sync with the pinned numbers: Turkish letter rules (circumflex vowels included), vowel weights,
  consonants borrow the neighbour vowel, 0.62 height, loudness gate 0.10, 0.03 s lead, 0.34 smoothing, head
  bob. Without rules, without word timings, or when a words file holds no usable words, the mouth follows
  loudness only; in the last case one warning names the file.
- Drawn mouth (cover with sampled skin colour, 3x supersampled, closed line or open shape with tongue and
  teeth, never outside the pose alpha) and the image-mouth mode.
- Layouts (13 pinned), explicit `[x, y, scale, tilt]`, delay, mute, empty shots, several mascots in one plan.
  Plan numbers must be finite: NaN and Infinity are rejected with the field named.
- `maskot mark`: local page on 127.0.0.1, random port, `--no-open`, `--auto` detection, JSON API, saves on
  every change. Tested protections:
  - pose names that are not in the folder, and pose files outside it, are rejected;
  - requests whose Host is not 127.0.0.1 or localhost get 400;
  - a POST with an Origin other than this server's own address gets 403;
  - a POST whose Content-Type is not application/json gets 415;
  - oversized, overflowing or deeply nested bodies get 400.
- `maskot check` (contact sheet), `maskot say`, `maskot layouts`, `maskot doctor`, and `maskot words` when no
  whisper package is installed (exit code 2 and the pip line).
- The example mascot `examples/blob/` is drawn by `examples/make_blob.py`. The output is the same on every
  run, and a test checks that.
- A 12-frame contact sheet of the example render (`docs/example-sheet.png`) shows the mascot changing pose and
  place and the mouth changing between frames. The transparent mov has alpha 0 in the corner.

## Not verified

- The mark page's canvas interaction (drag, clicks, keys) has not been tried in a browser; its HTML and the
  whole JSON API are tested.
- `maskot words` with a real whisper model has not been run (it downloads a model). Only the "no backend"
  path is tested. The faster-whisper and mlx-whisper calls are written against their public APIs.
- No blinking or eye movement (the single-pose prototype had a blink; the spec does not ask for one).

## Changes from the plan or the prototype

- Detection uses a small numpy connected-components routine, because the only allowed dependencies are numpy
  and Pillow (the prototype used OpenCV). The eyes are the pair of blobs most alike in height and size, not
  the two largest; the prototype rule took a big open mouth for an eye. An open mouth is recognised by its
  filled shape, since an outlined open mouth has only a thin dark ring.
- The mouth patch is shrunk from 3x with a box filter, not LANCZOS. LANCZOS left a faint light ring around the
  skin-coloured cover; a test pins this.
- The loudness envelope uses exact frame boundaries; the prototype drifted by about 0.4 s over 10 minutes.
  The 95th-percentile reference has a floor of 1e-3, so digital silence stays silent.
- Smoothing rates are defined at 30 fps and converted for other frame rates.
- Layout scale is normalised by each pose's head width (scale 1 = head 383 px in the 1920x1080 reference), as
  the spec asks; the prototype applied the scale to the raw image. Explicit `[x, y, scale, tilt]` values are in
  the same reference frame. Positions follow the output's width and height; the size follows the smaller of
  the two factors, so vertical outputs show a smaller mascot unless the plan uses explicit layouts.
- Before the first shot the frame is empty (the prototype showed the first shot). Muted copies do not bob with
  the voice (the prototype bobbed every copy).
- Odd output sizes are rounded down to even for every format, with a message.
- `render` has a `--background` override, so a plan with a background colour can still give a transparent mov.

## Known limits (accepted)

- The mouth is drawn level; tilted mouth corners are not followed. The cover patch is a rounded rectangle in
  one skin colour, so gradients or texture around the mouth show it. A large cover box can hide a nearby line
  (for example a chin line).
- The mark page cannot edit the mouth cover box by hand. It comes from detection (`--auto`) or from the two
  corners (plus and minus 0.35 of the half-width vertically); you can edit it in mascot.json.
- Every frame resizes the full pose image with LANCZOS. Very large pose PNGs (3000 px and up) will render
  slowly; this was not measured.
- Detection is tuned for flat art with dark line work and was tried only on the example and synthetic faces.
- Loudness-only mode always opens towards the A shape.
- Image-mouth mode scales each mouth image by its own width, so all mouth images should share one canvas size.
