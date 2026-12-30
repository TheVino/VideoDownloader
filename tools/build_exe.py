"""Gera os arquivos da release em dist/ (não precisam de Python instalado):

- VideoDownloader_<versão>_x64-portable.zip  a pasta "Video Downloader" com o .exe, ffmpeg e deno
- VideoDownloader_<versão>_x64-setup.exe     instalador por usuário (se o Inno Setup 6 estiver instalado)
- SHA256SUMS.txt

    python -m pip install -r requirements.txt pyinstaller
    winget install JRSoftware.InnoSetup
    python tools/build_exe.py <versão>

Quem publica é o GitHub (.github/workflows/release.yml), a cada tag v*; rodar aqui serve para testar.
O "Video Downloader.exe" da raiz do projeto é outra coisa: o lançador de desenvolvimento (tools/launcher.cs)."""
import hashlib
import importlib.metadata
import os
import shutil
import subprocess
import sys
from pathlib import Path

import deno
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST = ROOT / "build", ROOT / "dist"
APP = "Video Downloader"
# A biblioteca padrão inteira vai junto: um yt-dlp mais novo (app/ytdlp.py) pode usar um módulo que o de hoje não usa.
STDLIB = sorted(m for m in sys.stdlib_module_names - {"antigravity", "this", "idlelib", "turtledemo", "test"}
                if not m.startswith("_"))

SPEC = f"""
from PyInstaller.utils.hooks import collect_submodules
root = {str(ROOT)!r}
packages = ["concurrent", "email", "html", "http", "json", "logging", "urllib", "xml", "zoneinfo"]
app = Analysis([root + "/VideoDownloader.py"], pathex=[root],
               hiddenimports={STDLIB!r} + ["yt_dlp_ejs"] + [m for p in packages for m in collect_submodules(p)]
                             + collect_submodules("yt_dlp") + collect_submodules("yt_dlp_ejs"),
               excludes=["deno", "imageio_ffmpeg", "pip", "setuptools"],
               binaries=[({deno.find_deno_bin()!r}, "bin"), ({str(BUILD / 'ffmpeg.exe')!r}, "bin")],
               datas=[(root + "/web", "web"), (root + "/assets", "assets"),
                      (root + "/browser-extension", "browser-extension"),
                      ({str(BUILD / 'licenses')!r}, "licenses"), ({str(BUILD / 'yt-dlp-version.txt')!r}, ".")])
exe = EXE(PYZ(app.pure), app.scripts, [], exclude_binaries=True, name={APP!r}, console=False, upx=False,
          icon=root + "/assets/icon.ico")
COLLECT(exe, app.binaries, app.datas, name={APP!r}, upx=False)
"""

README = """Video Downloader
================

Run "Video Downloader.exe". Keep this folder together: the .exe needs the _internal folder next to it.
Abra o "Video Downloader.exe". Mantenha a pasta inteira: o .exe precisa da pasta _internal ao lado dele.

Windows may say "Windows protected your PC" because the .exe is not signed: click "More info", then "Run anyway".
O Windows pode avisar "O Windows protegeu o computador", porque o .exe não é assinado: "Mais informações" e
"Executar assim mesmo".

Only download your own content, or content you have permission to download.
Baixe só conteúdo próprio ou com permissão do autor.

Licenses of the bundled programs and libraries: _internal\\licenses
https://github.com/TheVino/VideoDownloader
"""


def copy_licenses(out):
    """A licença de cada biblioteca do pacote, e a do ffmpeg (GPL), que não vem com o imageio-ffmpeg."""
    shutil.copytree(ROOT / "licenses", out)
    shutil.copy(ROOT / "LICENSE", out / "Video Downloader.txt")
    shutil.copy(ROOT / "web/fonts/OFL.txt", out / "Chakra Petch.txt")
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", out / "Python.txt")
    for dist in importlib.metadata.distributions():
        for f in dist.files or []:
            if ".dist-info" in f.parts[0] and any(w in f.name.upper() for w in ("LICEN", "COPYING", "NOTICE", "AUTHORS")):
                target = out / dist.name / f.name
                target.parent.mkdir(exist_ok=True)
                shutil.copy(dist.locate_file(f), target)


def main(version):
    for folder in (BUILD, DIST):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
    shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), BUILD / "ffmpeg.exe")
    (BUILD / "yt-dlp-version.txt").write_text(importlib.metadata.version("yt-dlp"), "utf-8")
    copy_licenses(BUILD / "licenses")
    subprocess.run([sys.executable, ROOT / "tools/build_firefox_xpi.py"], check=True)
    spec = BUILD / "app.spec"
    spec.write_text(SPEC, "utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", DIST, "--workpath", BUILD / "work",
                    spec], check=True)
    out = DIST / APP
    (out / "README.txt").write_text(README, "utf-8")

    result = BUILD / "self-test.txt"  # o .exe confere a si mesmo (app/selftest.py)
    code = subprocess.run([out / f"{APP}.exe", "--self-test", result]).returncode
    print(result.read_text("utf-8"))
    if code:
        sys.exit("o .exe não passou no --self-test")

    name = f"VideoDownloader_{version}_x64"
    shutil.make_archive(str(DIST / f"{name}-portable"), "zip", DIST, APP)
    iscc = shutil.which("ISCC") or next((p for p in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Inno Setup 6/ISCC.exe",
        Path("C:/Program Files (x86)/Inno Setup 6/ISCC.exe")) if p.exists()), None)
    if iscc:
        subprocess.run([iscc, "/Q", f"/DAppVersion={version}", f"/DRoot={ROOT}", f"/DOutName={name}-setup",
                        ROOT / "tools/installer.iss"], check=True)
    elif os.environ.get("CI"):
        sys.exit("Inno Setup 6 não encontrado")
    else:
        print("Inno Setup 6 não encontrado: sem instalador")
    files = sorted(DIST.glob(f"{name}-*"))
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
    (DIST / "SHA256SUMS.txt").write_text(sums, "utf-8", newline="\n")
    print(sums, *(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB\n" for f in files))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "0.0.0")
