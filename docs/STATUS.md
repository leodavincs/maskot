# Status (v0.1.0)

All ten plan tasks are done, each in its own commit. `python -m pytest`: 116 passed, 0 skipped, about 10 s
(macOS, Python 3.13, ffmpeg 8.1). `python -m compileall` is clean.

## What works (each of these was run)

- `maskot render`: plan to mp4 (H.264 over a colour or image), mov (ProRes 4444, `yuva444p12le`, alpha) and webm
  (VP9 with alpha). Options: `--from`/`--to`, `--no-audio`, `--background` (overrides the plan), `--quiet`. Raw
  RGBA frames go straight into ffmpeg, with no per-frame files. The example (6 s, 1920x1080, 30 fps) renders in
  about 4 s on the dev machine.
- Lip sync with the pinned numbers: Turkish letter rules, vowel weights, consonants borrow the neighbour vowel,
  0.62 height, loudness gate 0.10, 0.03 s lead, 0.34 smoothing, head bob. Without rules or word timings the
  mouth follows loudness only.
- Drawn mouth (cover with sampled skin colour, 3x supersampled, closed line or open shape with tongue and
  teeth, never outside the pose alpha) and the image-mouth mode.
- Layouts (13 pinned, scaled to any output size), explicit `[x, y, scale, tilt]`, delay, mute, empty shots,
  several mascots in one plan.
- `maskot mark`: local page on 127.0.0.1, random port, `--no-open`, `--auto` detection, JSON API, saves on
  every change, rejects pose names that are not in the folder and pose files outside it, checks the Host header.
- `maskot check` (contact sheet), `maskot say`, `maskot layouts`, `maskot doctor`, and `maskot words` when no
  whisper package is installed (exit code 2 and the pip line).
- The example mascot `examples/blob/` is drawn by `examples/make_blob.py`. The output is the same on every
  run, and a test checks that.
- Verified by eye: a 12-frame contact sheet of the example render (`docs/example-sheet.png`) shows the mascot
  changing pose and place and the mouth changing between frames. The transparent mov has alpha 0 in the corner.

## Not done or not verified

- **The mark page UI was not used in a browser.** The rules said no windows or browsers during this work. The
  page's HTML and the whole JSON API are tested; the canvas interaction (drag, clicks, keys) is untested.
- **`maskot words` with a real whisper model was not run.** It would download a model over the network. Only
  the "no backend" path is tested. The faster-whisper and mlx-whisper calls are written against their public
  APIs but have not been run.
- No blinking or eye movement (the single-pose prototype had a blink; the spec and plan do not ask for one).
- No independent code review has been run on this code yet.

## Changes from the plan or the prototype (smallest sensible call each)

- The detection test on the bundled example poses lives in task 9 (`tests/test_example.py`), because the
  example does not exist until then. Task 7 tests detection on synthetic faces.
- Detection uses a small numpy connected-components routine, because the plan allows only numpy and Pillow as
  dependencies (the prototype used OpenCV). The eyes are now the pair of blobs most alike in height and size,
  not the two largest. The prototype rule took a big open mouth as an eye. An open mouth is now recognised by
  its filled shape, since an outlined open mouth has only a thin dark ring.
- The mouth patch is shrunk from 3x with a box filter, not LANCZOS. LANCZOS left a faint light ring around the
  skin-coloured cover; a test pins this.
- The loudness envelope uses exact frame boundaries; the prototype drifted by about 0.4 s over 10 minutes.
  The 95th-percentile reference has a floor of 1e-3, so digital silence stays silent; the prototype turned it
  into full loudness.
- Smoothing rates are defined at 30 fps and converted for other frame rates, so the motion looks the same at
  any fps.
- Layout scale is normalised by each pose's head width (scale 1 = head 383 px in the 1920x1080 reference), as
  the spec asks; the prototype applied the scale to the raw image. Explicit `[x, y, scale, tilt]` values are in
  the same reference frame and scale with the output. For outputs that are not 16:9, scale uses the smaller of
  the two axis factors.
- Before the first shot the frame is empty (the prototype showed the first shot). Muted copies do not bob with
  the voice (the prototype bobbed every copy).
- Odd output sizes are rounded down to even for every format, with a message.
- `render` got a `--background` override. Without it, a plan with a background colour gives an opaque mov,
  which made "mov for your editor" misleading.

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
