"""WhatsUpCams kamere v config/cameras.yaml preklopi iz mode: direct (preview JPG) v mode: hls (kader iz toka).

    python scripts/wuc_to_hls.py config/cameras.yaml                 # vse WhatsUpCams kamere
    python scripts/wuc_to_hls.py config/cameras.yaml --only id1 id2  # samo izbrane
    python scripts/wuc_to_hls.py config/cameras.yaml --back          # nazaj na direct
Naredi varnostno kopijo <datoteka>.bak_hls. image_url ostane (rezerva, če tok ne deluje).
"""
import argparse
import re
import shutil

ap = argparse.ArgumentParser()
ap.add_argument("path")
ap.add_argument("--only", nargs="*")
ap.add_argument("--back", action="store_true")
a = ap.parse_args()

src, dst = ("hls", "direct") if a.back else ("direct", "hls")
txt = open(a.path, encoding="utf-8").read()
parts = re.split(r"(?m)^(?=\s*- id:)", txt)
n = 0
for i, blk in enumerate(parts):
    m = re.match(r"\s*- id:\s*['\"]?([a-z0-9-]+)", blk)
    if not m or "provider: whatsupcams" not in blk and "cdn.whatsupcams.com" not in blk:
        continue
    if a.only and m[1] not in a.only:
        continue
    new, k = re.subn(rf"(?m)^(\s*mode:\s*){src}\b", rf"\g<1>{dst}", blk, count=1)
    if k:
        parts[i] = new
        n += 1
shutil.copy(a.path, a.path + ".bak_hls")
open(a.path, "w", encoding="utf-8").write("".join(parts))
print(f"preklopljenih kamer: {n} ({src} -> {dst})")
