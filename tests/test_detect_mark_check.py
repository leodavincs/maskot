import json
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
import pytest
from PIL import Image

from maskot.check import contact_sheet
from maskot.detect import components, detect
from maskot.mark import make_server
from maskot.mascot import Mascot
from tests.conftest import draw_face


def test_components_counts_and_8_connectivity():
    m = np.zeros((10, 10), bool)
    m[1, 1] = m[2, 2] = True          # diagonal neighbours: one component
    m[5:8, 5:9] = True
    comps = components(m)
    assert sorted(c.area for c in comps) == [2, 12]
    big = max(comps, key=lambda c: c.area)
    assert (big.x, big.y, big.w, big.h) == (5, 5, 4, 3)


def test_detect_finds_head_and_mouth_inside():
    r = detect(draw_face())
    hx, hy, hw, hh = r["head"]
    assert 5 <= hx <= 16 and 5 <= hy <= 16 and 170 <= hw <= 190
    mx, my = r["mouth"]
    assert hx < mx < hx + hw and hy < my < hy + hh
    assert abs(mx - 100) < 4 and abs(my - 150) < 4
    assert 25 <= r["mouth_half_width"] <= 35
    assert r["always_draw"] is False


def test_detect_open_mouth_sets_always_draw():
    assert detect(draw_face(open_mouth=True))["always_draw"] is True


def test_detect_is_tolerant():
    r = detect(Image.new("RGBA", (50, 50), (0, 0, 0, 0)))
    assert r["head"] is None and r["mouth"] is None
    face_no_mouth = draw_face(half=0)
    r = detect(face_no_mouth)
    assert r["head"] is not None


@pytest.fixture
def server(mascot_dir):
    srv = make_server(mascot_dir, port=0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def url(srv, path):
    host, port = srv.server_address[:2]
    return f"http://{host}:{port}{path}"


def get(srv, path):
    with urllib.request.urlopen(url(srv, path), timeout=5) as r:
        return r.status, r.read()


def post(srv, path, data):
    req = urllib.request.Request(url(srv, path), data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, json.loads(r.read())


def test_server_binds_loopback_only(server):
    assert server.server_address[0] == "127.0.0.1"


def test_page_and_pose_list(server):
    status, body = get(server, "/")
    assert status == 200 and b"<canvas" in body
    status, body = get(server, "/api/poses")
    names = [p["name"] for p in json.loads(body)["poses"]]
    assert "şapka göz" in names
    status, png = get(server, "/pose?name=" + urllib.parse.quote("şapka göz"))
    assert status == 200 and png[:8] == b"\x89PNG\r\n\x1a\n"


def test_api_round_trip_saves(server, mascot_dir):
    status, body = post(server, "/api/pose?name=neutral",
                        {"head": [12, 14, 176, 170], "mouth_left": [72, 150], "mouth_right": [128, 152], "always_draw": True})
    assert status == 200 and body["complete"]
    saved = json.loads((mascot_dir / "mascot.json").read_text(encoding="utf-8"))["poses"]["neutral"]
    assert saved["head"] == [12, 14, 176, 170]
    assert saved["mouth"] == [100, 151]
    assert saved["mouth_half_width"] == pytest.approx(28.0, abs=0.1)
    assert saved["always_draw"] is True
    assert len(saved["skin"]) == 3
    p = Mascot.load(mascot_dir).pose("neutral")
    assert p.head_width == 176


def test_preview_draws_a_mouth(server):
    status, png = get(server, "/preview?name=neutral&shape=A")
    assert status == 200 and png[:4] == b"\x89PNG"


@pytest.mark.parametrize("path", ["/pose?name=../mascot.json", "/pose?name=..%2F..%2Fetc%2Fpasswd",
                                  "/pose?name=", "/preview?name=../x", "/nope"])
def test_bad_names_rejected(server, path):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(server, path)
    assert e.value.code in (400, 404)


def test_post_unknown_pose_rejected(server, mascot_dir):
    before = (mascot_dir / "mascot.json").read_text(encoding="utf-8")
    with pytest.raises(urllib.error.HTTPError) as e:
        post(server, "/api/pose?name=../../evil", {"head": [1, 1, 5, 5]})
    assert e.value.code in (400, 404)
    with pytest.raises(urllib.error.HTTPError) as e:
        post(server, "/api/pose?name=neutral", {"head": ["x", 1, 5, 5]})
    assert e.value.code == 400
    assert (mascot_dir / "mascot.json").read_text(encoding="utf-8") == before


def test_pose_file_outside_folder_is_refused(server, mascot_dir):
    (mascot_dir.parent / "outside.png").write_bytes((mascot_dir / "poses" / "neutral.png").read_bytes())
    server.RequestHandlerClass.app.mascot.data["poses"]["neutral"]["file"] = "../outside.png"
    with pytest.raises(urllib.error.HTTPError) as e:
        get(server, "/pose?name=neutral")
    assert e.value.code == 404


def test_auto_mode_fills_marks(tmp_path):
    d = tmp_path / "m"
    (d / "poses").mkdir(parents=True)
    draw_face().save(d / "poses" / "a.png")
    srv = make_server(d, port=0, auto=True)
    srv.server_close()
    data = json.loads((d / "mascot.json").read_text(encoding="utf-8"))
    entry = data["poses"]["a"]
    assert entry["auto"] is True and entry["mouth"] and entry["head"]


def test_mark_command_no_open_prints_url(mascot_dir):
    proc = subprocess.Popen([sys.executable, "-m", "maskot", "mark", str(mascot_dir), "--no-open"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = proc.stdout.readline()
        assert "http://127.0.0.1:" in line
        u = line[line.index("http"):].split()[0]
        with urllib.request.urlopen(u + "api/poses", timeout=5) as r:
            assert r.status == 200
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_check_contact_sheet(mascot_dir, tmp_path):
    sheet = contact_sheet(Mascot.load(mascot_dir))
    a = np.asarray(sheet.convert("RGB")).astype(int)
    assert sheet.width > 300 and sheet.height > 300
    red = (a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)
    assert red.sum() > 10
    out = tmp_path / "c.png"
    r = subprocess.run([sys.executable, "-m", "maskot", "check", str(mascot_dir), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert Image.open(out).size == sheet.size



def raw_post(srv, path, body: bytes, headers: dict):
    import http.client
    host, port = srv.server_address[:2]
    c = http.client.HTTPConnection(host, port, timeout=5)
    try:
        c.request("POST", path, body=body, headers=headers)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


GOOD = json.dumps({"always_draw": True}).encode()


def test_post_from_foreign_origin_is_refused(server, mascot_dir):
    before = (mascot_dir / "mascot.json").read_text(encoding="utf-8")
    status, _ = raw_post(server, "/api/pose?name=neutral", GOOD,
                         {"Content-Type": "application/json", "Origin": "http://evil.example"})
    assert status == 403
    port = server.server_address[1]
    status, _ = raw_post(server, "/api/pose?name=neutral", GOOD,
                         {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port + 1}"})
    assert status == 403
    assert (mascot_dir / "mascot.json").read_text(encoding="utf-8") == before


def test_post_with_text_plain_is_refused(server, mascot_dir):
    before = (mascot_dir / "mascot.json").read_text(encoding="utf-8")
    status, _ = raw_post(server, "/api/pose?name=neutral", GOOD, {"Content-Type": "text/plain"})
    assert status == 415
    status, _ = raw_post(server, "/api/pose?name=neutral", GOOD, {})
    assert status == 415
    assert (mascot_dir / "mascot.json").read_text(encoding="utf-8") == before


def test_foreign_host_is_refused(server):
    status, _ = raw_post(server, "/api/pose?name=neutral", GOOD,
                         {"Content-Type": "application/json", "Host": "evil.example"})
    assert status == 400
    import http.client
    host, port = server.server_address[:2]
    c = http.client.HTTPConnection(host, port, timeout=5)
    try:
        c.request("GET", "/api/poses", headers={"Host": "evil.example:80"})
        assert c.getresponse().status == 400
    finally:
        c.close()


def test_good_post_with_same_origin(server, mascot_dir):
    port = server.server_address[1]
    for origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
        status, body = raw_post(server, "/api/pose?name=neutral", GOOD,
                                {"Content-Type": "application/json; charset=utf-8", "Origin": origin})
        assert status == 200, body
    assert json.loads((mascot_dir / "mascot.json").read_text(encoding="utf-8"))["poses"]["neutral"]["always_draw"] is True


@pytest.mark.parametrize("body", [b'{"head": [1' + b"0" * 400 + b', 1, 5, 5]}', b"[" * 20000 + b"]" * 20000],
                         ids=["huge-int", "deep-nesting"])
def test_hostile_bodies_answer_400(server, body):
    status, _ = raw_post(server, "/api/pose?name=neutral", body, {"Content-Type": "application/json"})
    assert status == 400
