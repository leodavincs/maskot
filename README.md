<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/maskot-lockup-dark.svg">
    <img src="docs/assets/maskot-lockup-light.svg" alt="maskot" width="300">
  </picture>
</p>

# maskot

**English** | [Türkçe](README.tr.md)

Make a flat 2D mascot talk and move around the frame from ordinary pose PNGs.
No rigging, no AI generation at render time, no new drawings: you bring a few poses of your character,
mark the head and mouth once, write (or let a coding agent write) a small plan file, and get a video in seconds.

- **Poses, not puppets.** Each shot shows one or more poses at a named place on screen. Cuts are hard, like an
  explainer video: the mascot pops to the left while you show content on the right, jumps to a close-up for
  emphasis, hides in a corner when the content needs the whole screen.
- **Lip sync from word timings.** Turkish letter rules are built in (syllable to syllable, small openings, lips
  closed on b/p/m). Any other language falls back to loudness only, which needs no model at all.
- **Two mouth modes.** A mouth drawn by code (colours, line width and size are yours) or your own mouth images.
- **Output for any editor.** `.mov` (ProRes 4444) and `.webm` (VP9) keep transparency; `.mp4` goes over a colour
  or an image background. Audio in or out.

![Leo, the example mascot, talking and changing pose](docs/leo.gif)

![example](docs/example-sheet.png)

## 60-second start

You need Python 3.10+ and [ffmpeg](https://ffmpeg.org/) on your PATH.

```sh
pip install .
maskot doctor                                    # checks ffmpeg and the encoders
maskot render examples/blob/plan.json -o blob.mp4
```

Then try the real one, an illustrated character with a real voice (28 seconds, Turkish):

```sh
maskot render examples/leo/plan.json -o leo.mp4
```

`examples/leo/` is Leo, the mascot of the author's channel: 16 poses, a voice clip, its word timings and a
plan. Its marks in `mascot.json` came from `maskot mark --auto` with no hand correction. Leo's drawings and
the voice clip are **not** under the MIT licence: they are here so you can see the tool work, not to reuse
(see `examples/leo/README.md`).

`examples/blob/` is a tiny mascot drawn entirely by code (`examples/make_blob.py`), with 6 seconds of
synthetic "speech" and a plan that uses the left, close-up, corner and trio layouts.

## Your own mascot in three steps

```
my-mascot/
  poses/*.png        transparent PNGs, one per pose (neutral.png, point.png, think.png ...)
  mouths/*.png       optional: rest a i o u m, for mouth mode "images"
  mascot.json        written by `maskot mark`
```

**1. Mark.** `maskot mark my-mascot` opens a local page (127.0.0.1 only). For every pose, drag a box around the
head and click the two mouth corners. Every change is saved. Tick "always draw" for poses drawn with an open
mouth. Use `--auto` to let it detect head and mouth first so you only confirm, and `--no-open` to just print
the address. Then `maskot check my-mascot` writes `check.png`: the marks on every pose plus the six mouth
shapes, so you can see that the mouth sits right.

**2. First result.** `maskot say my-mascot voice.wav` makes one pose talk over your audio.
For better lip sync add word timings: `maskot words voice.wav -o words.json` (needs `pip install faster-whisper`,
or `mlx-whisper` on Apple Silicon), then `maskot say my-mascot voice.wav --words words.json`.

**3. Plan and render.** Write `plan.json` (below), or hand your script to a coding agent together with
[`skills/maskot/SKILL.md`](skills/maskot/SKILL.md): it holds the staging rules. Then:

```sh
maskot render plan.json -o out.mov --background transparent   # alpha, for your editor
maskot render plan.json -o out.mp4       # over the plan's background
maskot render plan.json -o part.mp4 --from 12 --to 20 --no-audio
```

## plan.json

```json
{
  "audio": "voice.wav",
  "words": "words.json",
  "lang": "tr",
  "fps": 30,
  "size": [1920, 1080],
  "background": "#f3ead8",
  "mascot": "my-mascot",
  "shots": [
    {"t": 0.0, "mascots": [{"pose": "neutral", "layout": "left"}]},
    {"t": 2.4, "mascots": [{"pose": "point", "layout": "close-right"}]},
    {"t": 4.1, "mascots": [{"pose": "think", "layout": [1500, 600, 0.7, -8]}]},
    {"t": 6.0, "mascots": []},
    {"t": 8.2, "mascots": [
      {"pose": "cheer", "layout": "trio-2"},
      {"pose": "neutral", "layout": "trio-1", "delay": 0.3, "mute": true}
    ]}
  ]
}
```

- Paths are relative to the plan file. `words` and `background` are optional; without `audio`, set `duration`.
- A shot lasts until the next one. Before the first shot, and in a shot with no mascots, the frame is empty.
- `layout` is a name (`maskot layouts` lists them) or `[x, y, scale, tilt]` for the head centre in a
  1920x1080 frame. Positions follow the output's width and height, but the mascot's size scales by the
  smaller of the two factors, so in vertical sizes (1080x1920) it comes out smaller; to size it there, use
  explicit `[x, y, scale, tilt]` layouts. Scale 1 draws the head 383 px wide at 1920x1080; tilt is in
  degrees, counter-clockwise.
- `delay` makes a copy appear later than the cut, `mute` keeps a copy's mouth still, `mascot` on an entry
  puts a second character in the same plan.
- `background`: `"#rrggbb"`, `[r, g, b]`, an image path, or `"transparent"` (mov/webm). Without it, mov and
  webm are transparent and mp4 uses a warm paper colour. `--background` on the command line overrides it.

## Mouth look

`mascot.json` has a `style` block for the drawn mouth: `line_color`, `line_width` (a fraction of the mouth
half-width), `inside_color`, `tongue_color`, `teeth_color`, `size`. Before drawing, the pose's own mouth is
covered with the skin colour sampled around it. Set `"mouth_mode": "images"` to use `mouths/rest.png`, `a.png`,
`i.png`, `o.png`, `u.png`, `m.png` instead: draw them on one canvas size, mouth centred; the canvas width is
scaled to the marked mouth width.

## Making poses from one image

1. Start from one clean front view of your character: flat colours, a clear outline, mouth closed.
2. Ask an image model for the same character in another pose ("same character, same flat style, same colours
   and line weight, plain background, pointing to the right"). Make 5 to 10 poses: neutral, point, think,
   shrug, cheer, and a few that fit your topic.
3. Remove the background, save each as a transparent PNG named after the pose.
4. Keep the face simple and front-facing. A closed, simple mouth is easiest to replace; a pose drawn with an
   open mouth works too if you tick "always draw".

## Languages

Lip sync rules live in `maskot/rules/`. A language module needs one function, `word_shapes(word)`, returning
`(weight, shape, height)` per sounded letter; register it with `maskot.rules.register("xx", module)`. Turkish
is built in. Without rules for the plan's `lang`, the mouth follows loudness only.

## Limits

- Flat, simple faces work best. The old mouth is hidden with a skin-coloured patch, so gradients or texture
  around the mouth will show it.
- The mouth is drawn level; tilted mouth corners are not followed. A pose turned to profile looks odd.
- No tweening, no blinking, no body motion inside a shot except a small head bob with the voice.
- One voice per plan: every unmuted copy speaks the same audio.

## Development

```sh
python -m pytest            # tests that need ffmpeg are skipped without it
python examples/make_blob.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

The code is under the MIT licence. The Leo drawings and voice clip in `examples/leo/` and `docs/leo.gif` are
not: see [NOTICE](NOTICE).
