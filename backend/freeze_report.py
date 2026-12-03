"""Poročilo o "zamrznjenih" kamerah na podlagi obstoječega arhiva (suha poizvedba) + neobvezno
zapis začetnega stanja odtisov (--seed), da pravila veljajo takoj.

    python -m backend.freeze_report --days 3                 # R2 (okoljske spremenljivke R2_*)
    python -m backend.freeze_report --local out/archive      # lokalni arhiv
    python -m backend.freeze_report --days 3 --seed          # + zapiše meta/fingerprints.json
"""
from __future__ import annotations

import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fingerprint as fpm
from .config import DEFAULTS, load_config
from .storage.r2_storage import LocalStorage, R2Storage

KEY_RE = re.compile(r"^archive/([a-z0-9-]+)/(\d{4})/(\d{2})/(\d{2})/(\d{2})-(\d{2})\.jpg$")
THRESHOLDS = [0.5, 1.0, 2.0, 4.0]


def collect(storage, days: int, tz: str, only=None):
    """-> {camera_id: [(utc_datetime, local_hour, key)]} za zadnjih `days` koledarskih dni."""
    zi = ZoneInfo(tz)
    cutoff = datetime.now(zi).date() - timedelta(days=days - 1)
    out: dict[str, list] = {}
    for key in storage.list("archive/"):
        m = KEY_RE.match(key)
        if not m or (only and m[1] not in only):
            continue
        y, mo, d, hh, mm = map(int, m.groups()[1:])
        local = datetime(y, mo, d, hh, mm, tzinfo=zi)
        if local.date() < cutoff:
            continue
        out.setdefault(m[1], []).append((local.astimezone(timezone.utc), hh, key))
    for v in out.values():
        v.sort()
    return out


def fingerprints(storage, items: dict, workers: int = 12) -> dict:
    def one(t):
        data = storage.get(t[2])
        try:
            return fpm.compute(data) if data else None
        except Exception:  # noqa: BLE001
            return None

    result = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for cid, seq in items.items():
            result[cid] = list(zip(seq, ex.map(one, seq)))
    return result


def replay(seq, cfg: dict) -> tuple[dict | None, int]:
    """Ponovi pravila po zaporedju zajemov -> (končno stanje, največje število zaporednih nespremenjenih)."""
    st, best = None, 0
    for (utc, hour, _), fp in seq:
        if fp is None:
            continue
        st = fpm.observe(st, fp, utc, hour, cfg)
        best = max(best, st.get("day_unchanged", 0))
    return st, best


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(root / "config" / "cameras.yaml"))
    ap.add_argument("--local")
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--seed", action="store_true", help="zapiši meta/fingerprints.json iz arhiva")
    a = ap.parse_args()

    settings, cams = load_config(a.config)
    names = {c.id: c.name for c in cams}
    storage = LocalStorage(a.local) if a.local else R2Storage.from_env()
    items = collect(storage, a.days, settings["timezone"], a.only)
    total = sum(len(v) for v in items.values())
    print(f"Kamer v arhivu: {len(items)}, slik za analizo: {total} (zadnjih {a.days} dni)", flush=True)
    data = fingerprints(storage, items)

    warn = int(settings.get("freeze_warn_captures", DEFAULTS["freeze_warn_captures"]))
    rows, by_thr = [], {t: [] for t in THRESHOLDS}
    for cid, seq in data.items():
        for t in THRESHOLDS:
            _, best = replay(seq, {**settings, "freeze_mad_threshold": t})
            if best >= warn:
                by_thr[t].append(cid)
        st, best = replay(seq, settings)
        mads = sorted(fpm.mad(p[1]["thumb"], q[1]["thumb"]) for p, q in zip(seq, seq[1:]) if p[1] and q[1])
        med = mads[len(mads) // 2] if mads else float("nan")
        rows.append((best, cid, st.get("day_unchanged", 0) if st else 0, med, len(seq)))

    rows.sort(reverse=True)
    print(f"\nPrag {settings.get('freeze_mad_threshold', 1.0)}, opozorilo pri {warn} dnevnih zajemih")
    print(f"{'največ zapored':>14} {'zdaj':>5} {'mediana MAD':>11} {'slik':>5}  kamera")
    for best, cid, now_n, med, n in rows[:40]:
        print(f"{best:>14} {now_n:>5} {med:>11.2f} {n:>5}  {cid} ({names.get(cid, '?')})")
    print("\nŠtevilo kamer, ki bi bile označene, glede na prag MAD:")
    for t in THRESHOLDS:
        print(f"  prag {t:<4}: {len(by_thr[t])}")

    if a.seed:
        state = {"version": 1, "cameras": {}}
        for cid, seq in data.items():
            st, _ = replay(seq, settings)
            if st:
                st.pop("changed", None)
                st.pop("mad", None)
                state["cameras"][cid] = st
        fpm.save(storage, state)
        print(f"\nZačetno stanje zapisano ({len(state['cameras'])} kamer): {fpm.FP_KEY}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
