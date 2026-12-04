"""A damaged pose image must end the render with an error, never hang waiting for ffmpeg."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_truncated_pose_fails_fast(tmp_path):
    work = tmp_path / "blob"
    shutil.copytree(ROOT / "examples" / "blob", work)
    pose = work / "poses" / "point.png"
    pose.write_bytes(pose.read_bytes()[:2000])
    r = subprocess.run([sys.executable, "-m", "maskot", "render", str(work / "plan.json"), "-o", str(tmp_path / "o.mp4"), "-q"],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0
    assert "point" in (r.stderr + r.stdout)
