"""ffmpeg helpers: find it, read audio, probe and read back videos, encoder settings per format."""

from __future__ import annotations

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

FORMATS = {
    # suffix: (video args, pix_fmt, audio args, supports alpha)
    ".mp4": (["-c:v", "libx264", "-crf", "18", "-preset", "medium"], "yuv420p", ["-c:a", "aac", "-b:a", "160k"], False),
    ".mov": (["-c:v", "prores_ks", "-profile:v", "4444", "-vendor", "apl0"], "yuva444p10le", ["-c:a", "pcm_s16le"], True),
    ".webm": (["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "30", "-row-mt", "1"], "yuva420p", ["-c:a", "libopus", "-b:a", "128k"], True),
}
INSTALL_HINT = ("ffmpeg was not found on PATH. Install it: macOS `brew install ffmpeg`, "
                "Debian/Ubuntu `sudo apt install ffmpeg`, Windows `winget install ffmpeg`.")


class MediaError(RuntimeError):
    pass


def ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def have_ffmpeg() -> bool:
    return ffmpeg_path() is not None


def need_ffmpeg() -> str:
    p = ffmpeg_path()
    if p is None:
        raise MediaError(INSTALL_HINT)
    return p


def ffmpeg_version() -> str | None:
    p = ffmpeg_path()
    if p is None:
        return None
    r = subprocess.run([p, "-hide_banner", "-version"], capture_output=True, text=True)
    first = (r.stdout or "").splitlines()[:1]
    return first[0] if first else None


def encoders() -> set[str]:
    p = ffmpeg_path()
    if p is None:
        return set()
    r = subprocess.run([p, "-hide_banner", "-encoders"], capture_output=True, text=True)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
            out.add(parts[1])
    return out


def read_audio(path, sr: int = 16000) -> np.ndarray:
    """Decode any audio file to mono float32 at ``sr``."""
    path = Path(path)
    if not path.is_file():
        raise MediaError(f"audio not found: {path}")
    r = subprocess.run([need_ffmpeg(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "s16le", "-"], capture_output=True)
    if r.returncode != 0:
        raise MediaError(f"could not read audio {path.name}: {r.stderr.decode(errors='replace').strip()[-400:]}")
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0


def probe(path) -> dict:
    exe = ffprobe_path()
    if exe is None:
        raise MediaError("ffprobe was not found on PATH (it comes with ffmpeg)")
    r = subprocess.run([exe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise MediaError(f"ffprobe failed on {Path(path).name}: {r.stderr.strip()}")
    d = json.loads(r.stdout)
    out = {"duration": float(d.get("format", {}).get("duration", 0) or 0), "video": None, "audio": None}
    for s in d.get("streams", []):
        if s.get("codec_type") == "video" and out["video"] is None:
            rate = s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1"
            try:
                fps = float(Fraction(rate)) if rate != "0/0" else 0.0
            except (ValueError, ZeroDivisionError):
                fps = 0.0
            out["video"] = {"codec": s.get("codec_name"), "width": s.get("width"), "height": s.get("height"),
                            "pix_fmt": s.get("pix_fmt", ""), "fps": fps}
        elif s.get("codec_type") == "audio" and out["audio"] is None:
            out["audio"] = {"codec": s.get("codec_name"), "sample_rate": s.get("sample_rate")}
    return out


def read_frame(path, t: float, size) -> np.ndarray:
    """One decoded RGBA frame at time ``t`` (alpha kept for mov and webm)."""
    path = Path(path)
    pre = ["-c:v", "libvpx-vp9"] if path.suffix.lower() == ".webm" else []
    r = subprocess.run([need_ffmpeg(), "-v", "error", "-nostdin", "-ss", f"{t:.3f}", *pre, "-i", str(path),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise MediaError(f"could not read a frame from {path.name}: {r.stderr.decode(errors='replace').strip()}")
    w, h = size
    return np.frombuffer(r.stdout, np.uint8)[: w * h * 4].reshape(h, w, 4)


def writer_command(out: Path, size, fps: float, audio: Path | None, start: float, duration: float) -> list[str]:
    """ffmpeg command that reads raw RGBA frames on stdin and writes ``out``."""
    suffix = out.suffix.lower()
    if suffix not in FORMATS:
        raise MediaError(f"unsupported output {out.name}: use .mp4, .mov or .webm")
    vargs, pix_fmt, aargs, _ = FORMATS[suffix]
    w, h = size
    cmd = [need_ffmpeg(), "-v", "error", "-nostdin", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", f"{fps:g}", "-i", "-"]
    if audio is not None:
        cmd += ["-ss", f"{max(0.0, start):.3f}", "-t", f"{duration:.3f}", "-i", str(audio), "-map", "0:v", "-map", "1:a"]
    cmd += vargs + ["-pix_fmt", pix_fmt]
    if suffix == ".webm":
        cmd += ["-auto-alt-ref", "0"]   # keeps alpha with libvpx
    if audio is not None:
        cmd += aargs
    cmd += ["-t", f"{duration:.3f}"]
    if suffix in (".mp4", ".mov"):
        cmd += ["-movflags", "+faststart"]
    cmd.append(str(out))
    return cmd
