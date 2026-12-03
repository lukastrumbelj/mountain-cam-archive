"""Diagnostika WhatsUpCams: kaj widget prikaže pred klikom in po kliku na predvajanje.

Uporaba:
  python scripts/inspect_wuc.py "https://www.whatsupcams.com/wgt/si_bovec?hribi.net" --id si_bovec
Izhod: out/wuc_inspect/<id>/ (before.png, after.png, snapshot.jpg, requests.txt, report.txt)
"""
import argparse
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

CLICKABLE = [
    "#wuc-player-wrapper",
    "[class*=play i]",
    "button",
    "video",
]
INTERESTING = re.compile(r"\.(m3u8|mp4|ts|jpg|jpeg|webp|png|mpd)(\?|$)|snapshot|stream|live|hls", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--id", default=None, help="npr. si_bovec (za pridobitev snapshot JPG)")
    ap.add_argument("--wait", type=int, default=12, help="sekund po kliku")
    ap.add_argument("--out", default="out/wuc_inspect")
    a = ap.parse_args()

    cam = a.id or re.search(r"/wgt/([\w-]+)", a.url).group(1)
    out = Path(a.out) / cam
    out.mkdir(parents=True, exist_ok=True)
    lines, report = [], []

    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()

        def on_resp(r):
            u = r.url
            ct = r.headers.get("content-type", "")
            if INTERESTING.search(u) or ct.startswith(("video", "image", "application/vnd.apple", "application/x-mpegurl")):
                lines.append(f"{r.status}\t{ct}\t{r.headers.get('content-length', '?')}\t{u}")

        page.on("response", on_resp)
        page.goto(a.url, wait_until="load", timeout=60000)
        page.wait_for_timeout(3000)
        page.screenshot(path=str(out / "before.png"))
        lines.append("--- PO KLIKU ---")

        clicked = None
        for sel in CLICKABLE:
            try:
                el = page.locator(sel).first
                if el.count() and el.is_visible():
                    el.click(timeout=3000)
                    clicked = sel
                    break
            except Exception as e:  # noqa: BLE001
                report.append(f"klik {sel}: {e}")
        report.append(f"kliknjeno: {clicked}")

        page.wait_for_timeout(a.wait * 1000)
        page.screenshot(path=str(out / "after.png"))

        vids = page.evaluate(
            """() => [...document.querySelectorAll('video')].map(v => ({
                src: v.src, currentSrc: v.currentSrc, w: v.videoWidth, h: v.videoHeight,
                paused: v.paused, ready: v.readyState}))"""
        )
        report.append(f"video elementi: {vids}")
        bg = page.evaluate(
            """() => { const e = document.querySelector('#wuc-player-wrapper');
                return e ? getComputedStyle(e).backgroundImage : null }"""
        )
        report.append(f"background-image wrapperja: {bg}")
        (out / "page.html").write_text(page.content(), encoding="utf-8")

        try:
            r = ctx.request.get(f"https://cdn.whatsupcams.com/snapshot/{cam}.jpg")
            (out / "snapshot.jpg").write_bytes(r.body())
            report.append(f"snapshot.jpg: {r.status}, {len(r.body())} B")
        except Exception as e:  # noqa: BLE001
            report.append(f"snapshot napaka: {e}")
        br.close()

    (out / "requests.txt").write_text("\n".join(lines), encoding="utf-8")
    (out / "report.txt").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    print("\nZahteve:")
    print("\n".join(lines))
    print(f"\nShranjeno v {out}")


if __name__ == "__main__":
    main()
