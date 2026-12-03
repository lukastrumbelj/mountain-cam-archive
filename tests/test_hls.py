import functools
import http.server
import shutil
import subprocess
import threading

import pytest

from backend.config import DEFAULTS, Camera, validate_cameras
from backend.capture import capture_manager
from backend.capture.validate import validate_image

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg ni na voljo")

PLAYLIST = "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:4\n#EXT-X-MEDIA-SEQUENCE:1\n{segs}"


def _serve(directory):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    h.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


@pytest.fixture()
def stream(tmp_path):
    # prvi segment: rdeč, zadnji: testna slika -> preverimo, da se vzame ZADNJI segment
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=640x360:d=2:r=10",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp_path / "a-1.ts")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=2:r=10",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp_path / "a-2.ts")], check=True)
    (tmp_path / "a.m3u8").write_text(PLAYLIST.format(segs="#EXTINF:2,\na-1.ts\n#EXTINF:2,\na-2.ts\n"))
    (tmp_path / "master.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\na.m3u8\n")
    srv, base = _serve(tmp_path)
    yield base
    srv.shutdown()


def _cam(**kw):
    return Camera(id="t", name="T", location="x", url="https://example.com", mode="hls", **kw)


def test_hls_zadnji_kader(stream):
    cam = _cam(extra={"hls_url": f"{stream}/a.m3u8"})
    res = capture_manager.capture_camera(cam, dict(DEFAULTS))
    assert res.ok, res.error
    assert (res.width, res.height) == (640, 360)


def test_hls_master_playlist(stream):
    cam = _cam(extra={"hls_url": f"{stream}/master.m3u8"})
    assert capture_manager.capture_camera(cam, dict(DEFAULTS)).ok


def test_hls_fallback_na_preview(stream, tmp_path):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=1",
                    "-frames:v", "1", str(tmp_path / "p.jpg")], check=True)
    cam = _cam(image_url=f"{stream}/p.jpg", extra={"hls_url": f"{stream}/ni.m3u8"})
    assert capture_manager.capture_camera(cam, dict(DEFAULTS)).ok  # preview
    cam.extra["hls_fallback"] = False
    res = capture_manager.capture_camera(cam, dict(DEFAULTS))
    assert not res.ok and "playlist HTTP 404" in res.error


def test_hls_validacija():
    assert validate_cameras([_cam()])  # brez hls_url/image_url -> napaka
    assert not validate_cameras([_cam(image_url="https://cdn.whatsupcams.com/snapshot/si_x1.jpg")])
