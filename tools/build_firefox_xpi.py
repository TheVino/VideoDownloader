"""Gera browser-extension/video-downloader-firefox.xpi, a versão da extensão para Firefox e LibreWolf.

O código é o mesmo da pasta browser-extension/ (que o Chrome/Edge carregam direto); o Firefox só precisa de um
id próprio, do background em "scripts" e do pacote zipado (.xpi). Rode de novo sempre que mudar algo na extensão:

    .venv\\Scripts\\python tools\\build_firefox_xpi.py
"""
import json
import zipfile
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "browser-extension"
OUT = EXT / "video-downloader-firefox.xpi"
GECKO_ID = "video-downloader@local"  # identidade da extensão no Firefox (não mude: é como ele reconhece atualizações)

manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
manifest["browser_specific_settings"] = {"gecko": {"id": GECKO_ID, "strict_min_version": "121.0"}}
manifest["background"] = {"scripts": ["background.js"]}  # o Firefox não usa service_worker; o mesmo arquivo serve

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as xpi:
    xpi.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    for f in sorted(EXT.rglob("*")):
        if f.is_file() and f.name != "manifest.json" and f.suffix != ".xpi":
            xpi.write(f, f.relative_to(EXT).as_posix())
print("gerado:", OUT)
