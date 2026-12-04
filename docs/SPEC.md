# maskot: spec (working name)

Make a flat 2D mascot talk and move around the frame from ordinary PNG poses. No rigging, no AI generation, no new drawings.
Built from a working prototype (see "Prototype" below); this spec generalises it from one character to any mascot.

## Why
Explainer channels use a mascot that changes pose at each phrase and moves its mouth. Doing it by hand is slow. A coding agent
can write the staging plan from the script; this tool turns pose PNGs + audio + plan into video in seconds.

## Goals
- Any mascot: the person drops pose PNGs (transparent background) into a folder and marks the mouth once per pose.
- Two mouth modes: (a) drawn by code (colour, line width, size configurable; skin colour sampled from the image),
  (b) the person's own mouth images (a small set, named by shape), placed at the marked spot.
- Lip sync from word timings. Turkish letter rules built in; any other language falls back to loudness only. Language rules are pluggable.
- Staging by plan: hard cuts only. Each shot lists one or more mascots (pose, layout or explicit x/y/scale/tilt, optional delay).
- Output: video with alpha (for any editor) or over a flat colour / image background, with or without the audio.
- An agent guide (AGENTS.md + a skill file) with the staging rules so a coding agent can write the plan from a script.

## Non-goals
Pose generation, 3D, bone rigs, tweened motion, a timeline UI, text or content rendering, accounts, any network call.

## Anti-goals
- Mouth flapping on every letter. Default motion is gentle: syllable to syllable, small opening, full closure only on b/p/m.
- Needing a model download to get a first result. Word timings are optional; without them the mouth follows loudness.
- Any personal data, absolute home paths or private names in the repo.

## Behaviour pinned by the prototype (keep these numbers as defaults)
- Shapes (width, height, roundness, teeth): A (1.00, .95, 0, .5) for a e; I (1.12, .40, 0, 1) for ı i; O (.60, .88, 1, 0) for o ö;
  U (.40, .46, 1, 0) for u ü; M (.85, 0, 0, 0) for b p m; rest (1, 0, 0, 0).
- A word's time is split over its letters, vowels weigh 1.6, consonants 1.0.
- Consonants do not have their own shape: f v s z d t n l r ş ç c j take the neighbouring vowel's shape at 0.5 height;
  k g h y at 0.75; ğ holds the previous vowel at 1.0. Next vowel preferred, else previous.
- Height multiplier: 0.62 overall; on vowels additionally (0.6 + 0.55 * loudness). Loudness = per-frame RMS / 95th percentile, clipped to 1.2.
  Below 0.10 loudness the mouth rests. Mouth leads audio by 0.03 s. Smoothing: current += (target - current) * 0.34 per frame at 30 fps.
- At rest the pose's own drawn mouth is shown untouched (unless the pose is flagged `always_draw`, for poses drawn with an open mouth).
- Head bob: bob += (loudness - bob) * 0.25; scale * (1 + 0.010 * bob), y - 6 * bob * scale.
- Poses are aligned by the head: every pose stores head centre and head width; layouts place the head centre, scale is relative to head width.
- Named layouts for 1920x1080 (head centre x, y, scale, tilt°): left (430,330,1.0,0), center (960,330,1.0,0), right (1490,330,1.0,0),
  close-left (600,470,1.6,0), close-center (960,470,1.6,0), close-right (1320,470,1.6,0), corner-right (1650,700,.62,14),
  corner-left (240,830,.46,0), hang-right (1560,250,.6,180), hang-left (380,230,.5,168), trio-1 (400,520,.6,-7), trio-2 (960,400,.85,0),
  trio-3 (1520,520,.6,7). Layouts scale with the output size.

## Files a person has
```
my-mascot/
  poses/*.png            transparent PNGs
  mouths/*.png           optional: rest.png a.png i.png o.png u.png m.png (mouth mode "images")
  mascot.json            written by `maskot mark`: per pose head box, mouth point, mouth width, skin colour, always_draw; plus style
plan.json                audio, words (optional), fps, size, background, shots[]
```

## Commands
- `maskot mark <mascot-dir>`: local page (stdlib http.server, 127.0.0.1 only). Shows each pose; person drags a box around the head
  and clicks the two mouth corners. Saves mascot.json. Skin colour is sampled around the mouth automatically. Keyboard: next/prev pose.
  `--auto` tries detection first (largest skin-like blob = head; dark horizontal blob under the eyes = mouth) and the page only asks to confirm.
- `maskot check <mascot-dir>`: writes a contact sheet PNG with head box and mouth marked on every pose, plus the 6 mouth shapes on one pose.
- `maskot say <mascot-dir> <audio> [--pose NAME] [--words words.json] [-o out.mp4]`: one pose talking. The 10-second first result.
- `maskot words <audio> -o words.json`: word timings with faster-whisper or mlx-whisper if installed; clear message with the pip line if not.
- `maskot render <plan.json> -o out.(mp4|mov|webm)`: mov = ProRes 4444 with alpha, webm = VP9 with alpha, mp4 = flat background.
- `maskot layouts`: prints the named layouts; `maskot doctor`: ffmpeg present, version, optional extras.

## Approaches considered
1. Rhubarb-style phoneme recognition for every language: accurate, but a heavy dependency and no Turkish model. Rejected for v0.1.
2. Loudness only: works everywhere, looks like a puppet. Kept as the fallback.
3. Letter rules per language on top of word timings (chosen): tiny, good for phonetic languages; English can be added later with a
   pronunciation dictionary behind the same interface.
