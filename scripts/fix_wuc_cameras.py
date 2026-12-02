"""Enkratni popravek config/cameras.yaml za že uvožene WhatsUpCams kamere:
  1) novo besedilo opozorila (Možnost premične kamere),
  2) pokvarjene povezave na izvor ("/undefined/") nadomesti z naslovom widgeta.

    python scripts/fix_wuc_cameras.py config/cameras.yaml
Naredi varnostno kopijo <datoteka>.bak_wuc. Ukaz lahko zaženeš večkrat (ponovna zamenjava je neškodljiva).
"""
import re
import shutil
import sys

path = sys.argv[1]
txt = open(path, encoding="utf-8").read()
shutil.copy(path, path + ".bak_wuc")

NOTICE = "notice: 'Možnost premične kamere: kader se lahko spreminja, zato slika ni vedno enaka.'"
txt, n1 = re.subn(r"notice: '[^']*Slike so objavljene z dovoljenjem WhatsUpCams\.'", NOTICE, txt)

# url z "/undefined" -> widget iz imena posnetka (si_xxx.jpg -> /wgt/si_xxx)
pat = re.compile(r"(url: )(https://www\.whatsupcams\.com/[^\n]*?/undefined[^\n]*)(\n(?:(?!\n  - id:).)*?image_url: https://cdn\.whatsupcams\.com/snapshot/([A-Za-z0-9_]+)\.jpg)", re.S)
txt, n2 = pat.subn(lambda m: f"{m[1]}https://www.whatsupcams.com/wgt/{m[4]}?hribi.net{m[3]}", txt)

open(path, "w", encoding="utf-8").write(txt)
print(f"zamenjanih opozoril: {n1}; popravljenih povezav: {n2}")
