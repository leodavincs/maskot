"""Render a plan to frames and pipe them to ffmpeg as raw RGBA (no per-frame files)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

from . import media, stage
from .lipsync import MouthState, envelope, letter_schedule
from .mascot import MascotError
from .mouth import draw_mouth
from .plan import Plan, PlanError
from .words import WordsError, load_words

AUDIO_SR = 16000
DEFAULT_BACKGROUND = (232, 217, 184)   # warm paper, used for mp4 when the plan sets no background
BOB_SCALE = 0.010
BOB_LIFT = 6.0


class RenderError(RuntimeError):
    pass


def _cover(img: Image.Image, size) -> Image.Image:
    """Resize and centre-crop an image to fill ``size``."""
    w, h = size
    k = max(w / img.width, h / img.height)
    r = img.resize((max(w, round(img.width * k)), max(h, round(img.height * k))), Image.LANCZOS)
    x, y = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((x, y, x + w, y + h))


class Renderer:
    """Holds everything a render needs; ``frames()`` yields RGBA frames in order."""

    def __init__(self, plan: Plan, background=None, even: bool = False):
        self.plan = plan
        self.warnings: list[str] = []
        w, h = plan.size
        self.size = (w - w % 2, h - h % 2) if even else (w, h)
        self.rounded = self.size != tuple(plan.size)
        try:
            self.mascots = plan.check()
        except PlanError as e:
            raise RenderError(str(e)) from None

        self.loudness = None
        audio_duration = None
        if plan.audio is not None:
            try:
                samples = media.read_audio(plan.audio, AUDIO_SR)
            except media.MediaError as e:
                raise RenderError(str(e)) from None
            audio_duration = len(samples) / AUDIO_SR
            self.loudness = envelope(samples, AUDIO_SR, plan.fps)
        self.duration = plan.duration if plan.duration is not None else audio_duration
        if not self.duration or self.duration <= 0:
            raise RenderError("nothing to render: the audio is empty and the plan sets no duration")

        self.schedule = None
        if plan.words is not None:
            try:
                words = load_words(plan.words)
            except WordsError as e:
                raise RenderError(str(e)) from None
            self.schedule = letter_schedule(words, plan.lang)
            if self.schedule is None:
                self.warnings.append(f"no letter rules for language {plan.lang!r}: the mouth follows loudness only")
            elif not self.schedule:
                # an empty schedule would keep the mouth shut for the whole video
                self.schedule = None
                self.warnings.append(f"no usable word timings in {plan.words.name}: the mouth follows loudness only")

        if not plan.shots:
            self.warnings.append("the plan has no shots: only the background is rendered")
        for s in plan.shots:
            if s.t >= self.duration:
                self.warnings.append(f"shot at t={s.t:g} starts after the end ({self.duration:.2f} s) and is never shown")
        self.background = self._background(plan.background if background is None else background)

    def _background(self, bg) -> Image.Image:
        if bg is None:
            bg = DEFAULT_BACKGROUND
        if bg == "transparent":
            return Image.new("RGBA", self.size, (0, 0, 0, 0))
        if isinstance(bg, Path):
            if not bg.is_file():
                raise RenderError(f"background image not found: {bg}")
            with Image.open(bg) as im:
                return _cover(im.convert("RGBA"), self.size)
        return Image.new("RGBA", self.size, tuple(bg) + (255,))

    def frame_range(self, start: float | None, end: float | None) -> tuple[int, int]:
        fps = self.plan.fps
        a = 0.0 if start is None else max(0.0, float(start))
        b = self.duration if end is None else min(self.duration, float(end))
        f0, f1 = round(a * fps), round(b * fps)
        if f1 <= f0:
            raise RenderError(f"empty range: from {a:g} s to {b:g} s")
        return f0, f1

    def frames(self, start: float | None = None, end: float | None = None):
        plan, size = self.plan, self.size
        fps = plan.fps
        f0, f1 = self.frame_range(start, end)
        state = MouthState(self.schedule, fps=fps)
        ff = stage.frame_factor(size)[2]
        env = self.loudness
        for f in range(f0, f1):
            t = (f + 0.5) / fps
            loud = float(env[f]) if env is not None and f < len(env) else 0.0
            state.step(t, loud)
            frame = self.background.copy()
            for e in plan.visible(t):
                m = self.mascots[e.mascot]
                pose = m.pose(e.pose)
                x, y, s, tilt = stage.resolve(e.position, size)
                talking = not e.mute and (state.is_open or pose.always_draw)
                if talking:
                    imgs = m.mouth_images() if m.mouth_mode == "images" else None
                    img = draw_mouth(pose, state.current, m.style, m.mouth_mode, imgs)
                else:
                    img = pose.image
                bob = 0.0 if e.mute else state.bob
                k = s * (1 + BOB_SCALE * bob)
                y -= BOB_LIFT * bob * s * ff
                scale = stage.pixel_scale(k, pose.head_width, size, plan.head_width)
                stage.place(frame, img, pose.head_center, x, y, scale, tilt)
            yield frame


def output_background(plan: Plan, out: Path):
    """The background for a given output file: transparent by default for mov/webm, paper colour for mp4."""
    suffix = out.suffix.lower()
    if suffix not in media.FORMATS:
        raise RenderError(f"unsupported output {out.name}: use .mp4, .mov or .webm")
    alpha = media.FORMATS[suffix][3]
    bg = plan.background
    if bg is None:
        return "transparent" if alpha else DEFAULT_BACKGROUND
    if bg == "transparent" and not alpha:
        raise RenderError("mp4 cannot hold transparency: render to .mov or .webm, or set a background colour")
    return bg


def render(plan: Plan, out, start: float | None = None, end: float | None = None, audio: bool = True,
           progress: bool = True, log=None) -> Path:
    out = Path(out)
    log = log or sys.stderr
    bg = output_background(plan, out)
    try:
        media.need_ffmpeg()
    except media.MediaError as e:
        raise RenderError(str(e)) from None
    r = Renderer(plan, background=bg, even=True)
    if r.rounded:
        print(f"maskot: size {plan.size[0]}x{plan.size[1]} rounded down to {r.size[0]}x{r.size[1]} "
              f"(video codecs need even sizes)", file=log)
    for w in r.warnings:
        print(f"maskot: warning: {w}", file=log)
    f0, f1 = r.frame_range(start, end)
    t0, dur = f0 / plan.fps, (f1 - f0) / plan.fps
    use_audio = plan.audio if (audio and plan.audio is not None) else None
    cmd = media.writer_command(out, r.size, plan.fps, use_audio, t0, dur)
    out.parent.mkdir(parents=True, exist_ok=True)
    total, began = f1 - f0, time.monotonic()
    with tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)
        write_failed = False
        try:
            for i, frame in enumerate(r.frames(start, end), 1):
                data = frame.tobytes()           # building a frame may fail on its own (unreadable pose): not an ffmpeg error
                try:
                    proc.stdin.write(data)
                except OSError:
                    # ffmpeg died: BrokenPipeError on POSIX, OSError(EINVAL) on Windows; its stderr says why
                    write_failed = True
                    break
                if progress and (i % 15 == 0 or i == total):
                    print(f"\rmaskot: frame {i}/{total}", end="", file=log, flush=True)
            try:
                proc.stdin.close()
            except OSError:
                write_failed = True
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        code = proc.wait()
        if progress:
            print(f"\rmaskot: {total} frames in {time.monotonic() - began:.1f} s -> {out.name}", file=log)
        if code != 0 or write_failed:
            errf.seek(0)
            tail = errf.read().decode(errors="replace").strip()[-800:] or "no error output"
            raise RenderError(f"ffmpeg failed (exit {code}): {tail}")
    return out


__all__ = ["Renderer", "RenderError", "render", "output_background", "MascotError"]
