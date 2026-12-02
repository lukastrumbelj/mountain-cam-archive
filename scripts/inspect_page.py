"""Diagnostika: kaj prikazuje stran/widget (video, slika, canvas, tok)?

    python scripts/inspect_page.py "https://www.whatsupcams.com/wgt/si_bovec?hribi.net" [--wait 12]

Izpiše elemente, omrežne zahteve (video/tok/slike) in shrani out/inspect.png + out/inspect.html.
Uporabi ga samo za strani, za katere imaš dovoljenje.
"""
import argparse
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('video,img,canvas,iframe,source,object,embed')) {
    const r = el.getBoundingClientRect();
    out.push({tag: el.tagName.toLowerCase(), src: (el.currentSrc || el.src || el.data || '').slice(0, 200),
              w: Math.round(r.width), h: Math.round(r.height),
              vw: el.videoWidth || null, ready: el.readyState ?? null, paused: el.paused ?? null,
              cls: (el.className && el.className.toString().slice(0, 60)) || ''});
  }
  return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--wait", type=float, default=12)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    net = []
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, locale="sl-SI")
        page = ctx.new_page()

        def on_resp(r):
            h = r.headers
            ct = h.get("content-type", "")
            if re.search(r"video|mpegurl|mp4|mp2t|octet-stream|image/", ct) or re.search(r"\.(m3u8|mp4|ts|jpe?g|png|webp)(\?|$)", r.url):
                net.append((r.status, ct.split(";")[0], h.get("content-length", "?"), r.url[:170]))

        page.on("response", on_resp)
        resp = page.goto(a.url, wait_until="load", timeout=40000)
        print("HTTP:", resp.status if resp else "?", "| končni naslov:", page.url[:150])
        page.wait_for_timeout(int(a.wait * 1000))
        print("\n== ELEMENTI (glavna stran) ==")
        for e in page.evaluate(JS):
            print(" ", e)
        for fr in page.frames[1:]:
            print(f"\n== OKVIR {fr.url[:120]} ==")
            try:
                for e in fr.evaluate(JS):
                    print(" ", e)
            except Exception as ex:
                print("  (ni berljiv:", type(ex).__name__, ")")
        print("\n== OMREŽJE (video/tok/slike), prvih 25 ==")
        for n in net[:25]:
            print(" ", n)
        page.screenshot(path=str(out / "inspect.png"))
        (out / "inspect.html").write_text(page.content(), encoding="utf-8")
        print("\nShranjeno: out/inspect.png, out/inspect.html")
        b.close()


if __name__ == "__main__":
    main()
