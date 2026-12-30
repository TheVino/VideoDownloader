"""Gera os arquivos da release em dist/ (não precisam de nada instalado, só do WebView2, que já vem no Windows 11):

- VideoDownloader_<versão>_x64-portable.zip  a pasta "Video Downloader"
- VideoDownloader_<versão>_x64-setup.exe     instalador por usuário (se o Inno Setup 6 estiver instalado)
- SHA256SUMS.txt

    python -m pip install -r engine/requirements.txt pyinstaller
    winget install Rustlang.Rustup JRSoftware.InnoSetup
    python tools/build.py          tudo; a versão é a de src-tauri/Cargo.toml
    python tools/build.py --bin    só a pasta bin/ (ffmpeg e deno), que o `cargo run` também usa

Quem publica é o GitHub (.github/workflows/release.yml), a cada tag v*; rodar aqui serve para testar."""
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import deno
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST = ROOT / "build", ROOT / "dist"
VERSION = tomllib.loads((ROOT / "src-tauri/Cargo.toml").read_text("utf-8"))["package"]["version"]
APP = "Video Downloader"
ENGINE = "Video Downloader Engine"
# A biblioteca padrão inteira vai junto: um yt-dlp mais novo (engine/ytdlp.py) pode usar um módulo que o de hoje não usa.
STDLIB = sorted(m for m in sys.stdlib_module_names - {"antigravity", "this", "idlelib", "turtledemo", "test"}
                if not m.startswith("_"))

SPEC = f"""
from PyInstaller.utils.hooks import collect_submodules
root = {str(ROOT)!r}
packages = ["concurrent", "email", "html", "http", "json", "logging", "urllib", "xml", "zoneinfo"]
engine = Analysis([root + "/engine/__main__.py"], pathex=[root],
                  hiddenimports={STDLIB!r} + ["yt_dlp_ejs"] + [m for p in packages for m in collect_submodules(p)]
                                + collect_submodules("engine") + collect_submodules("yt_dlp") + collect_submodules("yt_dlp_ejs"),
                  excludes=["deno", "imageio_ffmpeg", "numpy", "pip", "setuptools", "tkinter", "turtle"],
                  datas=[({str(BUILD / 'yt-dlp-version.txt')!r}, ".")])
exe = EXE(PYZ(engine.pure), engine.scripts, [], exclude_binaries=True, name={ENGINE!r}, console=False, upx=False,
          icon=root + "/assets/icon.ico", version={str(BUILD / 'engine-version.txt')!r})
COLLECT(exe, engine.binaries, engine.datas, name="engine", upx=False)
"""

README = """Video Downloader
================

Run "Video Downloader.exe". Keep this folder together: the .exe needs the other folders next to it.
Abra o "Video Downloader.exe". Mantenha a pasta inteira: o .exe precisa das outras pastas ao lado dele.

Windows may say "Windows protected your PC" because the .exe is not signed: click "More info", then "Run anyway".
O Windows pode avisar "O Windows protegeu o computador", porque o .exe não é assinado: "Mais informações" e
"Executar assim mesmo".

Only download your own content, or content you have permission to download.
Baixe só conteúdo próprio ou com permissão do autor.

Licenses of the bundled programs and libraries: licenses
https://github.com/TheVino/VideoDownloader
"""


def version_info(description, original, filename):
    from PyInstaller.utils.win32 import versioninfo as v
    numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
    strings = {"CompanyName": "TheVino", "FileDescription": description, "FileVersion": VERSION, "ProductName": original,
               "ProductVersion": VERSION, "OriginalFilename": filename}
    return v.VSVersionInfo(ffi=v.FixedFileInfo(filevers=numbers, prodvers=numbers), kids=[
        v.StringFileInfo([v.StringTable("040904B0", [v.StringStruct(*s) for s in strings.items()])]),
        v.VarFileInfo([v.VarStruct("Translation", [1033, 1200])])])


def brand(exe, description, original):
    """Nome e ícone do app num .exe do pacote: é o que o Gerenciador de Tarefas mostra. O nome do projeto original
    continua nas propriedades do arquivo, e a licença dele vai em licenses/. (Não serve para o motor: o PyInstaller
    guarda o programa no fim do .exe, e a troca apagaria. Lá o nome e o ícone vão na SPEC.)"""
    import pefile
    from PyInstaller.config import CONF
    from PyInstaller.utils.win32 import icon, versioninfo
    # mudar o .exe invalida a assinatura de quem o fez (só o deno tem): melhor sem assinatura do que com uma quebrada
    pe = pefile.PE(str(exe), fast_load=True)
    signature = pe.OPTIONAL_HEADER.DATA_DIRECTORY[4]
    start = signature.VirtualAddress
    signature.VirtualAddress = signature.Size = 0
    data = pe.write()
    pe.close()
    exe.write_bytes(data[:start] if start else data)
    BUILD.mkdir(exist_ok=True)
    CONF["workpath"] = str(BUILD)  # o CopyIcons exige uma pasta de trabalho
    icon.CopyIcons(str(exe), str(ROOT / "assets/icon.ico"))
    versioninfo.write_version_info_to_executable(str(exe), version_info(description, original, exe.name))


def make_bin():
    out = ROOT / "bin"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), out / "ffmpeg.exe")
    shutil.copy(deno.find_deno_bin(), out / "deno.exe")
    brand(out / "ffmpeg.exe", f"{APP} Media", "FFmpeg")
    brand(out / "deno.exe", f"{APP} Script", "Deno")


def copy_licenses(out):
    """A licença de cada biblioteca do pacote, e a do ffmpeg (GPL), que não vem com o imageio-ffmpeg."""
    shutil.copytree(ROOT / "licenses", out)
    shutil.copy(ROOT / "LICENSE", out / "Video Downloader.txt")
    shutil.copy(ROOT / "web/fonts/OFL.txt", out / "Chakra Petch.txt")
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", out / "Python.txt")
    wanted = lambda name: any(w in name.upper() for w in ("LICEN", "COPYING", "NOTICE", "AUTHORS"))

    def keep(files, folder):
        for f in files:
            (out / folder).mkdir(parents=True, exist_ok=True)
            shutil.copy(f, out / folder / f.name)
    for dist in importlib.metadata.distributions():
        keep([dist.locate_file(f) for f in dist.files or [] if ".dist-info" in f.parts[0] and wanted(f.name)], dist.name)
    crates = json.loads(subprocess.run(["cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform",
                                        "x86_64-pc-windows-msvc"], cwd=ROOT / "src-tauri", check=True, capture_output=True).stdout)
    for crate in crates["packages"]:
        if crate["source"]:
            folder = Path(crate["manifest_path"]).parent
            keep([f for f in folder.iterdir() if f.is_file() and wanted(f.name)], f"rust/{crate['name']}")


def make_engine():
    (BUILD / "yt-dlp-version.txt").write_text(importlib.metadata.version("yt-dlp"), "utf-8")
    (BUILD / "engine-version.txt").write_text(str(version_info(ENGINE, APP, f"{ENGINE}.exe")), "utf-8")
    spec = BUILD / "engine.spec"
    spec.write_text(SPEC, "utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", BUILD,
                    "--workpath", BUILD / "work", spec], check=True)


def main():
    for folder in (BUILD, DIST):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
    # as três partes demoradas não dependem uma da outra
    cargo = subprocess.Popen(["cargo", "build", "--release", "--locked"], cwd=ROOT / "src-tauri")
    make_bin()
    subprocess.run([sys.executable, ROOT / "tools/build_firefox_xpi.py"], check=True)
    make_engine()
    if cargo.wait():
        sys.exit("o cargo falhou")

    out = DIST / APP
    out.mkdir()
    target = Path(os.environ.get("CARGO_TARGET_DIR") or ROOT / "src-tauri/target")
    shutil.copy(target / "release/video-downloader.exe", out / f"{APP}.exe")
    shutil.copytree(BUILD / "engine", out / "engine")
    for folder in ("bin", "web", "browser-extension"):
        shutil.copytree(ROOT / folder, out / folder)
    copy_licenses(out / "licenses")
    (out / "README.txt").write_text(README, "utf-8")

    result = BUILD / "self-test.txt"  # o motor confere a si mesmo (engine/selftest.py)
    code = subprocess.run([out / f"engine/{ENGINE}.exe", "--self-test", result],
                          env=os.environ | {"VIDEODOWNLOADER_BIN": str(out / "bin")}).returncode
    print(result.read_text("utf-8"))
    if code:
        sys.exit("o motor não passou no --self-test")

    name = f"VideoDownloader_{VERSION}_x64"
    iscc = shutil.which("ISCC") or next((p for p in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Inno Setup 6/ISCC.exe",
        Path("C:/Program Files (x86)/Inno Setup 6/ISCC.exe")) if p.exists()), None)
    setup = iscc and subprocess.Popen([iscc, "/Q", f"/DAppVersion={VERSION}", f"/DRoot={ROOT}", f"/DOutName={name}-setup",
                                       ROOT / "tools/installer.iss"])
    shutil.make_archive(str(DIST / f"{name}-portable"), "zip", DIST, APP)
    if setup and setup.wait():
        sys.exit("o Inno Setup falhou")
    if not setup:
        if os.environ.get("CI"):
            sys.exit("Inno Setup 6 não encontrado")
        print("Inno Setup 6 não encontrado: sem instalador")
    files = sorted(DIST.glob(f"{name}-*"))
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
    (DIST / "SHA256SUMS.txt").write_text(sums, "utf-8", newline="\n")
    print(sums, *(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB\n" for f in files))


if __name__ == "__main__":
    make_bin() if "--bin" in sys.argv else main()
