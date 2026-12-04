# Leo (example mascot)

Leo is the mascot of the leodavincs channel. This folder shows `maskot` on an illustrated character with a real voice:

- `poses/` 16 pose drawings (the ones ending in `-sol` face left)
- `audio.m4a` a 28-second voice clip in Turkish, `words.json` its word timings
- `mascot.json` head and mouth marks, produced by `maskot mark --auto`
- `plan.json` the staging: big on the left, close-ups, a tilted corner, a trio

```sh
maskot render examples/leo/plan.json -o leo.mp4
maskot check examples/leo            # contact sheet of the marks
```

## Licence of this folder

The code of this repository is MIT. **The drawings in `poses/`, the voice in `audio.m4a` and the image
`docs/leo.gif` are not.** They are (c) leodavincs, all rights reserved, and are included only so you can run
the example. Do not use Leo or the voice as your own mascot, in your own videos or products, or to train a
model. Bring your own character: that is what the tool is for.
