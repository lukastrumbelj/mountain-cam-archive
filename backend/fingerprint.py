"""Prstni odtis slike za zaznavo "zamrznjene" kamere (slika se ne spreminja).

Odtis: sivinska sličica 16x16 (256 B) + dHash (64 bit). Primerjava = povprečna absolutna razlika
sličic (MAD, 0-255); uro/šum v kotu slike sličica skoraj ne zazna, zato se tudi ponovno kodirana
ista slika šteje za nespremenjeno. Štejejo samo DNEVNI zajemi (noč je temna tudi pri delujoči kameri).

Stanje (meta/fingerprints.json, bere/piše samo zajem):
  {"version": 1, "cameras": {id: {thumb, dhash, at, last_change_utc, counted_at, day_unchanged}}}
"""
from __future__ import annotations

import io
import json
from datetime import datetime, timezone

from PIL import Image

FP_KEY = "meta/fingerprints.json"
THUMB = 16
MIN_GAP_MIN = 40  # dva zajema znotraj 40 min (npr. ročni zagon) se ne štejeta kot dva termina


def compute(data: bytes) -> dict:
    img = Image.open(io.BytesIO(data))
    if img.format == "JPEG":
        img.draft("L", (256, 256))  # hitrejše dekodiranje pri pomanjšavi
    g = img.convert("L")
    thumb = g.resize((THUMB, THUMB), Image.BOX).tobytes()
    px = g.resize((9, 8), Image.BOX).tobytes()
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (px[y * 9 + x] > px[y * 9 + x + 1])
    return {"thumb": thumb.hex(), "dhash": f"{bits:016x}"}


def mad(a_hex: str, b_hex: str) -> float:
    a, b = bytes.fromhex(a_hex), bytes.fromhex(b_hex)
    return sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a))


def hamming(a_hex: str, b_hex: str) -> int:
    return bin(int(a_hex, 16) ^ int(b_hex, 16)).count("1")


def is_daytime(local_hour: int, cfg: dict) -> bool:
    return cfg.get("day_start_hour", 9) <= local_hour <= cfg.get("day_end_hour", 15)


def _utc(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def observe(entry: dict | None, fp: dict, now_utc: datetime, local_hour: int, cfg: dict) -> dict:
    """Posodobi stanje kamere z novim zajemom; vrne novo stanje (+ polje `changed`: None = prvi zajem)."""
    now = _iso(now_utc)
    if not entry:
        return {**fp, "at": now, "last_change_utc": now, "counted_at": None, "day_unchanged": 0,
                "changed": None}
    d = mad(entry["thumb"], fp["thumb"])
    new = {**entry, **fp, "at": now, "mad": round(d, 3)}
    if d > cfg.get("freeze_mad_threshold", 1.0):
        new.update(day_unchanged=0, last_change_utc=now, counted_at=None, changed=True)
    else:
        new["changed"] = False
        if is_daytime(local_hour, cfg):
            last = new.get("counted_at") or entry.get("at")
            gap = (now_utc - _utc(last)).total_seconds() / 60 if last else 999
            if gap >= MIN_GAP_MIN:
                new["day_unchanged"] = entry.get("day_unchanged", 0) + 1
                new["counted_at"] = now
    return new


def load(storage) -> dict:
    raw = storage.get(FP_KEY)
    return json.loads(raw) if raw else {"version": 1, "cameras": {}}


def save(storage, state: dict) -> None:
    storage.put(FP_KEY, json.dumps(state, separators=(",", ":")).encode("utf-8"),
                "application/json; charset=utf-8", "no-store")
