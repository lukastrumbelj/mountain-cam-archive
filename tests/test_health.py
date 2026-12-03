import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_fingerprint import img  # noqa: E402

from backend import fingerprint as fp  # noqa: E402
from backend.capture.capture_manager import CaptureResult  # noqa: E402
from backend.config import DEFAULTS, Camera  # noqa: E402
from backend.health import apply_health, is_probe_time  # noqa: E402
from backend.main import run_capture  # noqa: E402
from backend.storage.r2_storage import LocalStorage  # noqa: E402


S = {**DEFAULTS, "slots": [f"{h:02d}:00" for h in range(24)], "slot_tolerance_minutes": 30}


def cam(i="a", active=True):
    return Camera(id=i, name=i.upper(), location="x, Julijske Alpe", url="https://e.si", mode="direct",
                  image_url="https://e.si/a.jpg", active=active)


def ts(hour, minute=1, day=3):  # lokalno (UTC+1)
    return datetime(2026, 12, day, hour - 1, minute, tzinfo=timezone.utc)


def test_apply_health_pragovi_in_povrnitev():
    c = cam()
    status = {"cameras": {"a": {}}}
    fps = {"cameras": {"a": {"day_unchanged": 5, "last_change_utc": "2026-12-01T09:00:00Z"}}}
    assert apply_health(status, fps, [c], DEFAULTS, ts(12)) == []
    assert status["cameras"]["a"]["frozen"] is None and not status["cameras"]["a"]["auto_off"]
    fps["cameras"]["a"]["day_unchanged"] = 6
    apply_health(status, fps, [c], DEFAULTS, ts(12))
    assert status["cameras"]["a"]["frozen"] == {"since": "2026-12-01T09:00:00Z", "captures": 6}
    assert not status["cameras"]["a"]["auto_off"]
    fps["cameras"]["a"]["day_unchanged"] = 18
    assert apply_health(status, fps, [c], DEFAULTS, ts(12)) == ["a"]
    since = status["cameras"]["a"]["auto_off"]["since"]
    assert apply_health(status, fps, [c], DEFAULTS, ts(13)) == []  # ni ponovno "pravkar"
    assert status["cameras"]["a"]["auto_off"]["since"] == since
    fps["cameras"]["a"]["day_unchanged"] = 0  # slika se je spremenila
    apply_health(status, fps, [c], DEFAULTS, ts(14))
    assert status["cameras"]["a"]["frozen"] is None and status["cameras"]["a"]["auto_off"] is None


def test_apply_health_brez_odtisov_ne_spreminja():
    status = {"cameras": {"a": {"auto_off": {"since": "x"}}}}
    assert apply_health(status, None, [cam()], DEFAULTS, ts(12)) == []
    assert status["cameras"]["a"]["auto_off"] == {"since": "x"}


def test_probe_time():
    assert is_probe_time(S, ts(12, 5)) and not is_probe_time(S, ts(10, 5))
    assert is_probe_time(S, ts(11, 45))  # zamuda zagona: še vedno termin 12:00 (toleranca)


def _setup(n=20):
    st = LocalStorage(tempfile.mkdtemp())
    thumb = fp.compute(img(1))
    fps = {"version": 1, "cameras": {"a": {**thumb, "at": "2026-12-03T08:00:00Z",
           "last_change_utc": "2026-12-01T09:00:00Z", "counted_at": None, "day_unchanged": n}}}
    st.put("meta/fingerprints.json", json.dumps(fps).encode(), "application/json")
    st.put("meta/status.json", json.dumps({"version": 1, "cameras": {"a": {
        "dates": [], "consecutive_failures": 0, "status": "ok",
        "auto_off": {"since": "2026-12-02T12:00:00Z", "reason": "frozen"}}}}).encode(), "application/json")
    return st


def _fake(data, calls):
    def f(c, s):
        calls.append(c.id)
        return CaptureResult(c.id, True, data, 640, 360, len(data), captured_at_utc=datetime.now(timezone.utc))
    return f


def test_izklopljena_kamera_se_zajame_samo_ob_preizkusu():
    st, calls = _setup(), []
    run_capture([cam()], S, st, capture_fn=_fake(img(1), calls), now=ts(10))
    assert calls == []  # ni preizkusni termin
    run_capture([cam()], S, st, capture_fn=_fake(img(1), calls), now=ts(12))
    assert calls == ["a"]  # preizkus ob 12:00
    s = json.loads(st.get("meta/status.json"))["cameras"]["a"]
    assert s["auto_off"] and s["frozen"]  # slika še vedno enaka -> ostane izklopljena
    run_capture([cam()], S, st, capture_fn=_fake(img(1), calls), manual=True)
    assert calls == ["a", "a"]  # ročni zagon zajame vse


def test_povrnitev_ko_se_slika_spremeni():
    st, calls = _setup(), []
    now = datetime.now(timezone.utc)
    run_capture([cam()], S, st, capture_fn=_fake(img(2), calls), manual=True, now=now)
    s = json.loads(st.get("meta/status.json"))["cameras"]["a"]
    assert not s["auto_off"] and not s["frozen"]
    run_capture([cam()], S, st, capture_fn=_fake(img(2), calls), now=ts(10))
    assert calls == ["a", "a"]  # spet normalno zajemanje
