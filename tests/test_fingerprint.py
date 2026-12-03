import io
import random
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw

from backend import fingerprint as fp
from backend.config import DEFAULTS
from backend.freeze_report import collect, fingerprints, replay
from backend.storage.r2_storage import LocalStorage

CFG = dict(DEFAULTS)


def img(seed=1, noise=0, clock=None, size=(640, 360)):
    r = random.Random(seed)
    im = Image.new("RGB", size, (90, 120, 160))
    d = ImageDraw.Draw(im)
    for _ in range(25):
        x, y = r.randrange(size[0]), r.randrange(size[1])
        d.rectangle([x, y, x + r.randrange(20, 120), y + r.randrange(20, 90)],
                    fill=tuple(r.randrange(256) for _ in range(3)))
    if clock:
        d.text((10, 10), clock, fill=(255, 255, 255))
    if noise:
        px = im.load()
        n = random.Random(noise)
        for _ in range(3000):
            x, y = n.randrange(size[0]), n.randrange(size[1])
            px[x, y] = tuple(max(0, min(255, c + n.randrange(-8, 9))) for c in px[x, y])
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return b.getvalue()


def t(day, hour):
    return datetime(2026, 12, day, hour - 1, 0, tzinfo=timezone.utc)  # lokalno = UTC+1


def run(frames, cfg=CFG):
    st, out = None, []
    for day, hour, data in frames:
        st = fp.observe(st, fp.compute(data), t(day, hour), hour, cfg)
        out.append(st)
    return out


def test_ista_slika_z_uro_in_sumom_je_nespremenjena():
    f = [(1, h, img(1, noise=h, clock=f"{h}:00")) for h in (9, 10, 11, 12, 13, 14, 15)]
    assert run(f)[-1]["day_unchanged"] == 6


def test_drugacna_slika_ponastavi():
    f = [(1, 9, img(1)), (1, 10, img(1)), (1, 11, img(1)), (1, 12, img(2))]
    s = run(f)
    assert s[2]["day_unchanged"] == 2 and s[3]["day_unchanged"] == 0 and s[3]["changed"] is True


def test_noc_ne_steje_in_ne_ponastavi():
    f = [(1, 9, img(1)), (1, 19, img(1)), (1, 23, img(1)), (2, 3, img(1)), (2, 10, img(1))]
    s = run(f)
    assert [x["day_unchanged"] for x in s] == [0, 0, 0, 0, 1]


def test_ročni_zagon_znotraj_40_minut_ne_steje_dvakrat():
    st = fp.observe(None, fp.compute(img(1)), t(1, 9), 9, CFG)
    st = fp.observe(st, fp.compute(img(1)), t(1, 10), 10, CFG)
    assert st["day_unchanged"] == 1
    st = fp.observe(st, fp.compute(img(1)), t(1, 10) + timedelta(minutes=10), 10, CFG)
    assert st["day_unchanged"] == 1


def test_dhash_in_mad():
    a, b = fp.compute(img(1)), fp.compute(img(2))
    assert fp.hamming(a["dhash"], a["dhash"]) == 0 and fp.hamming(a["dhash"], b["dhash"]) > 8
    assert fp.mad(a["thumb"], b["thumb"]) > 5


def test_report_replay_na_arhivu(tmp_path):
    st = LocalStorage(tmp_path)
    now = datetime.now(timezone.utc).astimezone().date()
    for h in (9, 10, 11, 12, 13, 14, 15):
        st.put(f"archive/zamrznjena/{now:%Y}/{now:%m}/{now:%d}/{h:02d}-00.jpg", img(1, noise=h), "image/jpeg")
        st.put(f"archive/zivahna/{now:%Y}/{now:%m}/{now:%d}/{h:02d}-00.jpg", img(h), "image/jpeg")
    items = collect(st, 2, "Europe/Ljubljana")
    data = fingerprints(st, items)
    assert replay(data["zamrznjena"], CFG)[1] == 6
    assert replay(data["zivahna"], CFG)[1] == 0
