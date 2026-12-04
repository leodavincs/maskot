---
name: maskot
description: Write a maskot plan.json that stages a talking 2D mascot over a voice-over (which pose, where on screen, when). Use when someone gives a script or voice-over plus a maskot mascot folder and wants the mascot staged, or asks to edit an existing plan.json.
---

# Staging a mascot with maskot

You turn a script (and, when available, word timings) into `plan.json`. maskot renders it; you only decide
**which pose, where, when**. Cuts are hard: every shot replaces the previous one instantly.

## Before you write

1. Read the mascot's `mascot.json`: the pose names are the keys of `poses`. Use only those names.
2. Read the word timings if there are any (`words.json`, whisper format). Put shot times on word starts.
   Without timings, estimate from the script (about 2.5 words per second) and say the times are estimates.
3. Know where the content goes. If the video shows slides or footage, the mascot must not cover them.

## Staging rules

- **Change pose at phrase starts, not on every word.** A new shot when a new thought begins.
- **Hold each shot about 0.6 to 2 s; aim for a median near 1.2 s.** Under 0.5 s feels like a glitch,
  over 3 s feels frozen.
- **Big on one side, content on the other.** Default: mascot `left` (or `right`) at full size while the
  content sits on the opposite half.
- **Corner when the content is full screen.** Use `corner-right` / `corner-left`: small, tilted, out of the way.
- **Close-up for emphasis, about 2 s, then back.** `close-left` / `close-center` / `close-right` on the key
  word of a punchline or a warning, then return to the side layout.
- **Multiples are rare.** At most one trio moment per minute: `trio-1`, `trio-2`, `trio-3` arriving 0.2 to
  0.5 s apart (`delay`), only one copy unmuted (the others `"mute": true`).
- **Upside-down is optional spice.** `hang-right` / `hang-left` at most once in a video, for a surprise or a joke.
- **Keep the mascot off screen about a third of the time.** A shot with `"mascots": []` lets the content
  breathe. Do not leave the mascot on screen for the whole video.
- **Match pose to meaning.** point when introducing something on the other side, think for a question,
  shrug for "it depends" or a doubt, cheer for a result; neutral in between. Do not repeat the same pose in
  two consecutive shots unless the layout changes.
- **Poses drawn with an open mouth** (`always_draw: true`) suit loud moments; avoid them in quiet stretches.

## Layouts (1920x1080 reference)

Positions follow the output size; the mascot's size scales by the smaller of the width and height
factors, so for vertical video (1080x1920) use explicit `[x, y, scale, tilt]` layouts with a larger scale.

| name | head centre x, y | scale | tilt | use |
| --- | --- | --- | --- | --- |
| left / center / right | 430 / 960 / 1490, 330 | 1.0 | 0 | default talking positions |
| close-left / close-center / close-right | 600 / 960 / 1320, 470 | 1.6 | 0 | emphasis |
| corner-right | 1650, 700 | 0.62 | 14 | full-screen content |
| corner-left | 240, 830 | 0.46 | 0 | full-screen content |
| hang-right / hang-left | 1560, 250 / 380, 230 | 0.6 / 0.5 | 180 / 168 | upside-down spice |
| trio-1 / trio-2 / trio-3 | 400, 520 / 960, 400 / 1520, 520 | 0.6 / 0.85 / 0.6 | -7 / 0 / 7 | multiples |

`maskot layouts` prints this table. For a custom spot use `"layout": [x, y, scale, tilt]` in the same
1920x1080 coordinates (head centre; scale 1 = head 383 px wide; tilt in degrees, counter-clockwise).

## plan.json schema

| key | type | default | meaning |
| --- | --- | --- | --- |
| `audio` | path | none | voice-over; relative to the plan file |
| `words` | path | none | word timings (whisper JSON, `{"words": [...]}` or a list of `{word, start, end}`) |
| `lang` | string | `"tr"` | letter rules; a language without rules follows loudness only |
| `fps` | number | 30 | |
| `size` | [w, h] | [1920, 1080] | odd sizes are rounded down to even |
| `background` | colour / path / `"transparent"` | mp4: paper colour, mov/webm: transparent | |
| `duration` | seconds | audio length | required without `audio` |
| `mascot` | path | none | default mascot folder |
| `head_width` | px | 383 | head width at scale 1 in the reference frame |
| `shots` | list | [] | sorted by `t` when loaded |

Shot: `{"t": seconds, "mascots": [entry, ...]}`; an empty list means nobody on screen.
Entry: `pose` (required), `layout` (name or `[x, y, scale, tilt]`, default `center`), `delay` (seconds after
the cut, default 0), `mute` (default false), `mascot` (another mascot folder, default the plan's).

## Full example

```json
{
  "audio": "voice.wav",
  "words": "words.json",
  "lang": "tr",
  "fps": 30,
  "size": [1920, 1080],
  "background": "#f3ead8",
  "mascot": "blob",
  "shots": [
    {"t": 0.00, "mascots": [{"pose": "neutral", "layout": "left"}]},
    {"t": 1.10, "mascots": [{"pose": "point", "layout": "left"}]},
    {"t": 2.45, "mascots": [{"pose": "cheer", "layout": "close-center"}]},
    {"t": 4.40, "mascots": [{"pose": "think", "layout": "left"}]},
    {"t": 5.30, "mascots": []},
    {"t": 7.90, "mascots": [{"pose": "neutral", "layout": "corner-right"}]},
    {"t": 9.60, "mascots": [
      {"pose": "shrug", "layout": "trio-2"},
      {"pose": "neutral", "layout": "trio-1", "delay": 0.25, "mute": true},
      {"pose": "point", "layout": "trio-3", "delay": 0.5, "mute": true}
    ]},
    {"t": 11.20, "mascots": [{"pose": "neutral", "layout": "right"}]},
    {"t": 12.70, "mascots": []}
  ]
}
```

## Check your plan

```sh
maskot render plan.json -o preview.mp4 --to 15     # a quick look at the start
maskot render plan.json -o final.mov --background transparent   # alpha, for the editor
```

The render stops with a clear message for an unknown pose or layout (it names the shot, e.g.
`shots[3].mascots[0]`). Count your shots: hold times, close-up lengths and off-screen share should match the
rules above before you hand the plan over.
