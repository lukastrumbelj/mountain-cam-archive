"""Stanje kamere iz prstnih odtisov: `frozen` (opozorilo) in `auto_off` (samodejno izklopljena).

Zapiše se v meta/status.json:
  frozen:   {"since": <čas zadnje spremembe slike>, "captures": <nespremenjenih dnevnih zajemov>} | None
  auto_off: {"since": <čas izklopa>, "reason": "frozen"} | None
Povrnitev: prvi zajem, ki se razlikuje, ponastavi števec in odstrani obe oznaki.
"""
from __future__ import annotations

from datetime import datetime

from .metadata.metadata_manager import iso
from .timeutil import nearest_slot


def apply_health(status: dict, fps: dict | None, cams, settings: dict, now_utc: datetime) -> list[str]:
    """Posodobi frozen/auto_off v statusu. Vrne ID-je kamer, ki so bile PRAVKAR samodejno izklopljene."""
    if fps is None:  # odtisov ni mogoče brati: ničesar ne spreminjaj
        return []
    warn = int(settings.get("freeze_warn_captures", 6))
    off = int(settings.get("freeze_off_captures", 18))
    newly_off = []
    for cam in cams:
        e = status["cameras"].get(cam.id)
        if e is None:
            continue
        if not cam.active:  # ročno izklopljena v cameras.yaml: samodejne oznake ne veljajo
            e["frozen"] = e["auto_off"] = None
            continue
        f = fps["cameras"].get(cam.id) or {}
        n = int(f.get("day_unchanged", 0))
        e["frozen"] = ({"since": f.get("last_change_utc"), "captures": n} if n >= warn else None)
        if n >= off:
            if not e.get("auto_off"):
                e["auto_off"] = {"since": iso(now_utc), "reason": "frozen"}
                newly_off.append(cam.id)
        elif n < warn:
            e["auto_off"] = None
    return newly_off


def is_probe_time(settings: dict, now_utc: datetime) -> bool:
    """Samodejno izklopljene kamere se zajamejo samo ob preizkusnem terminu (privzeto 12:00)."""
    near = nearest_slot(now_utc, settings["slots"], settings["timezone"],
                        settings.get("slot_tolerance_minutes", 90))
    return bool(near) and near[1].startswith(f"{int(settings.get('probe_hour', 12)):02d}-")
