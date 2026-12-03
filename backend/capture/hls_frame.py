"""Način hls: zadnji kader iz živega toka HLS (npr. WhatsUpCams), ne iz preview slike.

Postopek: playlist .m3u8 -> zadnji segment .ts -> dekodiranje (PyAV) -> zadnji kader -> JPEG.
Naslov playlista: extra.hls_url, sicer iz JSONP https://services.whatsupcams.com/streams/<si_id>,
sicer https://cdn-002.whatsupcams.com/hls/<si_id>.m3u8. ID (si_xxx) se prebere iz image_url
ali extra.stream_id. Če tok ne deluje, se (razen pri extra.hls_fallback: false) shrani preview image_url.
"""
from __future__ import annotations

import io
import re
from urllib.parse import urljoin

import httpx

from ..config import Camera
from .errors import CaptureError

_M3U8_RE = re.compile(r"https?:\\?/\\?/[^\"'\s\\]+?\.m3u8[^\"'\s\\]*")


def _stream_id(cam: Camera) -> str | None:
    sid = cam.extra.get("stream_id")
    if sid:
        return sid
    m = re.search(r"/(si_[A-Za-z0-9_-]+)\.jpg", cam.image_url or "")
    return m.group(1) if m else None


def _headers(settings: dict, cam: Camera) -> dict:
    h = {
        "User-Agent": settings["user_agent"],
        "Referer": "https://www.whatsupcams.com/",
        "Origin": "https://www.whatsupcams.com",
    }
    h.update(cam.extra.get("headers") or {})
    return h


def _playlist_url(cam: Camera, client: httpx.Client) -> str:
    if cam.extra.get("hls_url"):
        return cam.extra["hls_url"]
    sid = _stream_id(cam)
    if not sid:
        raise CaptureError("hls: manjka hls_url ali stream_id/image_url (si_xxx.jpg)", "invalid")
    try:
        r = client.get(f"https://services.whatsupcams.com/streams/{sid}?jsonp=true")
        m = _M3U8_RE.search(r.text) if r.status_code == 200 else None
        if m:
            return m.group(0).replace("\\/", "/")
    except httpx.HTTPError:
        pass
    return f"https://cdn-002.whatsupcams.com/hls/{sid}.m3u8"


def _last_uri(playlist: str, base: str) -> tuple[str, bool]:
    """Vrne (uri, is_variant_playlist)."""
    lines = [ln.strip() for ln in playlist.splitlines() if ln.strip()]
    uris = [ln for ln in lines if not ln.startswith("#")]
    if not uris:
        raise CaptureError("hls: playlist je prazen", "invalid")
    is_master = any(ln.startswith("#EXT-X-STREAM-INF") for ln in lines)
    return urljoin(base, uris[-1]), is_master


def _decode_last_frame(ts: bytes, quality: int) -> bytes:
    import av  # težka odvisnost: uvozi se samo pri uporabi

    last = None
    try:
        with av.open(io.BytesIO(ts)) as container:
            for frame in container.decode(video=0):
                last = frame
            if last is None:
                raise CaptureError("hls: segment nima video kadrov", "invalid")
            img = last.to_image()
    except CaptureError:
        raise
    except Exception as e:  # noqa: BLE001
        raise CaptureError(f"hls: dekodiranje ni uspelo: {type(e).__name__}: {e}", "invalid")
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def _from_stream(cam: Camera, settings: dict) -> bytes:
    timeout = httpx.Timeout(settings["timeout_seconds"], connect=8.0)
    try:
        with httpx.Client(headers=_headers(settings, cam), timeout=timeout, follow_redirects=True) as c:
            url = _playlist_url(cam, c)
            for _ in range(2):  # master playlist -> variant playlist
                r = c.get(url)
                if r.status_code != 200:
                    raise CaptureError(f"hls: playlist HTTP {r.status_code}", "reachable")
                uri, is_master = _last_uri(r.text, str(r.url))
                if not is_master:
                    break
                url = uri
            seg = c.get(uri)
            if seg.status_code != 200:
                raise CaptureError(f"hls: segment HTTP {seg.status_code}", "reachable")
    except httpx.ConnectTimeout as e:
        raise CaptureError(f"vir ni dosegljiv: ConnectTimeout: {e}", "reachable")
    except httpx.HTTPError as e:
        raise CaptureError(f"hls: {type(e).__name__}: {e}", "reachable")
    return _decode_last_frame(seg.content, settings.get("jpeg_quality", 88))


def fetch(cam: Camera, settings: dict) -> bytes:
    try:
        return _from_stream(cam, settings)
    except CaptureError:
        if cam.image_url and cam.extra.get("hls_fallback", True):
            from . import direct_image

            return direct_image.fetch(cam, settings)  # preview, če tok ne deluje
        raise
