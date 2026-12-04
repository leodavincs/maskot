"""`maskot mark`: a local page to mark the head box and mouth corners on every pose.

Standard library only (http.server), bound to 127.0.0.1 on a random free port. Every change is saved to
mascot.json right away.
"""

from __future__ import annotations

import io
import json
import math
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from .detect import detect
from .lipsync import SHAPES
from .mascot import Mascot, MascotError, REQUIRED, default_mouth_box, sample_skin

MAX_BODY = 64 * 1024


def _page() -> bytes:
    return resources.files("maskot").joinpath("web/mark.html").read_bytes()


class MarkApp:
    def __init__(self, mascot_dir, auto: bool = False):
        self.dir = Path(mascot_dir)
        self.lock = threading.Lock()
        self.mascot = Mascot.load_or_new(self.dir)
        if not self.mascot.pose_names():
            raise MascotError(f"no pose PNGs found in {self.dir / 'poses'}")
        if auto:
            self.auto_detect()
        self.mascot.save()

    # helpers -------------------------------------------------------------
    def pose_path(self, name: str) -> Path | None:
        """The pose file for a known pose name, only if it lies inside the mascot folder."""
        if name not in self.mascot.data["poses"]:
            return None
        p = self.mascot.pose_file(name).resolve()
        root = self.dir.resolve()
        if root not in p.parents or not p.is_file():
            return None
        return p

    def auto_detect(self) -> None:
        from PIL import Image
        for name in self.mascot.pose_names():
            if self.mascot.is_complete(name):
                continue
            path = self.pose_path(name)
            if path is None:
                continue
            with Image.open(path) as im:
                r = detect(im)
            entry = self.mascot.data["poses"][name]
            for key in ("head", "mouth", "mouth_half_width", "mouth_box"):
                if r[key] is not None:
                    entry[key] = r[key]
            entry["always_draw"] = r["always_draw"]
            entry["auto"] = True
            self._sample_skin(name)

    def _sample_skin(self, name: str) -> None:
        from PIL import Image
        entry = self.mascot.data["poses"][name]
        path = self.pose_path(name)
        if path is None or entry.get("mouth") is None or entry.get("mouth_half_width") is None:
            return
        box = entry.get("mouth_box") or default_mouth_box(entry["mouth"], entry["mouth_half_width"])
        with Image.open(path) as im:
            skin = sample_skin(im.convert("RGBA"), box, entry["mouth_half_width"])
        if skin:
            entry["skin"] = list(skin)

    def pose_info(self, name: str) -> dict:
        from PIL import Image
        e = self.mascot.data["poses"][name]
        info = {"name": name, "head": e.get("head"), "always_draw": bool(e.get("always_draw", False)),
                "auto": bool(e.get("auto", False)), "complete": self.mascot.is_complete(name),
                "mouth_left": None, "mouth_right": None, "width": None, "height": None}
        if e.get("mouth") is not None and e.get("mouth_half_width") is not None:
            cx, cy = e["mouth"][:2]
            hw = e["mouth_half_width"]
            info["mouth_left"], info["mouth_right"] = e.get("mouth_left", [cx - hw, cy]), e.get("mouth_right", [cx + hw, cy])
        path = self.pose_path(name)
        if path is not None:
            with Image.open(path) as im:
                info["width"], info["height"] = im.size
        return info

    def state(self) -> dict:
        return {"mascot": self.dir.name, "mouth_mode": self.mascot.mouth_mode,
                "poses": [self.pose_info(n) for n in self.mascot.pose_names()]}

    def update(self, name: str, body: dict) -> dict:
        """Apply marks from the page. Raises ValueError on bad input (nothing is saved then)."""
        def nums(v, n, what):
            if not isinstance(v, list) or len(v) != n:
                raise ValueError(f"{what} must be a list of {n} numbers")
            out = []
            for x in v:
                if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
                    raise ValueError(f"{what} must be a list of {n} numbers")
                out.append(round(float(x), 1))
            return out

        with self.lock:
            entry = dict(self.mascot.data["poses"][name])
            if "head" in body:
                hx, hy, hw, hh = nums(body["head"], 4, "head")
                if hw <= 0 or hh <= 0:
                    raise ValueError("head box must have a positive size")
                entry["head"] = [hx, hy, hw, hh]
            if "mouth_left" in body or "mouth_right" in body:
                left = nums(body.get("mouth_left"), 2, "mouth_left")
                right = nums(body.get("mouth_right"), 2, "mouth_right")
                if left[0] > right[0]:
                    left, right = right, left
                half = math.dist(left, right) / 2
                if half < 1:
                    raise ValueError("the two mouth corners are too close")
                entry["mouth"] = [round((left[0] + right[0]) / 2, 1), round((left[1] + right[1]) / 2, 1)]
                entry["mouth_half_width"] = round(half, 1)
                entry["mouth_box"] = default_mouth_box(entry["mouth"], half)
                entry.pop("skin", None)
            if "always_draw" in body:
                entry["always_draw"] = bool(body["always_draw"])
            if body.get("confirm") or "head" in body or "mouth_left" in body:
                entry.pop("auto", None)
            self.mascot.data["poses"][name] = entry
            if entry.get("skin") is None:
                self._sample_skin(name)
            self.mascot.save()
            return self.pose_info(name)

    def preview(self, name: str, shape: str) -> bytes:
        from .mouth import draw_mouth
        pose = self.mascot.pose(name)
        mode = self.mascot.mouth_mode
        imgs = self.mascot.mouth_images() if mode == "images" else None
        im = draw_mouth(pose, SHAPES.get(shape, SHAPES["A"]), self.mascot.style, mode, imgs)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    app: MarkApp  # set on the server subclass

    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, code: int, msg: str) -> None:
        self._json(code, {"error": msg})

    def _host_ok(self) -> bool:
        # refuse requests whose Host is not this loopback server (DNS rebinding guard)
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        return host in ("127.0.0.1", "localhost")

    def _origin_ok(self) -> bool:
        # a page from another site may POST here (simple requests skip CORS): only our own page may write
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        port = self.server.server_address[1]
        return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _json_body(self) -> bool:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        return ctype == "application/json"

    def _name(self, query: dict) -> str | None:
        name = query.get("name", [""])[0]
        return name if name in self.app.mascot.data["poses"] else None

    def do_GET(self):
        if not self._host_ok():
            return self._error(400, "bad host")
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            return self._send(200, _page(), "text/html; charset=utf-8")
        if u.path == "/api/poses":
            with self.app.lock:
                return self._json(200, self.app.state())
        if u.path in ("/pose", "/preview"):
            name = self._name(q)
            path = self.app.pose_path(name) if name is not None else None
            if path is None:
                return self._error(404, "unknown pose")
            if u.path == "/pose":
                return self._send(200, path.read_bytes(), "image/png")
            try:
                with self.app.lock:
                    return self._send(200, self.app.preview(name, q.get("shape", ["A"])[0]), "image/png")
            except MascotError as e:
                return self._error(400, str(e))
        return self._error(404, "not found")

    def do_POST(self):
        if not self._host_ok():
            return self._error(400, "bad host")
        if not self._origin_ok():
            return self._error(403, "foreign origin")
        if not self._json_body():
            return self._error(415, "Content-Type must be application/json")
        u = urllib.parse.urlsplit(self.path)
        if u.path != "/api/pose":
            return self._error(404, "not found")
        name = self._name(urllib.parse.parse_qs(u.query))
        if name is None or self.app.pose_path(name) is None:
            return self._error(404, "unknown pose")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._error(400, "bad length")
        if n <= 0 or n > MAX_BODY:
            return self._error(400, "bad body size")
        try:
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            return self._json(200, self.app.update(name, body))
        except ValueError as e:
            return self._error(400, str(e))
        except (OverflowError, RecursionError):
            return self._error(400, "bad request: number too large or nesting too deep")


def make_server(mascot_dir, port: int = 0, auto: bool = False) -> ThreadingHTTPServer:
    app = MarkApp(mascot_dir, auto=auto)
    handler = type("BoundHandler", (Handler,), {"app": app})
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    srv.daemon_threads = True
    return srv


def serve(mascot_dir, port: int = 0, auto: bool = False, open_browser: bool = True) -> None:
    srv = make_server(mascot_dir, port=port, auto=auto)
    host, real_port = srv.server_address[:2]
    url = f"http://{host}:{real_port}/"
    print(f"maskot mark: {url}  (Ctrl+C to stop; every change is saved)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


__all__ = ["make_server", "serve", "MarkApp", "REQUIRED"]
