"""Mantém o yt-dlp atual no .exe distribuído, que não tem pip.

O .exe traz um yt-dlp dentro, mas ele envelhece rápido: quando um site muda, quase sempre a correção é só um yt-dlp
novo. Na primeira vez que o motor liga, baixa a versão nova do PyPI para DATA/yt-dlp/<versão>/, e ela vale na próxima
vez que ele ligar. Rodando do código-fonte nada disso vale: quem atualiza é o pip.

ponytail: só o yt-dlp e o yt-dlp-ejs se atualizam; as outras bibliotecas e o deno mudam com uma versão nova do app."""
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .config import FROZEN, YTDLP_DIR

PYPI = "https://pypi.org/pypi"


def version_key(version):
    """'2026.12.12' -> (2026, 12, 12), para comparar."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


def activate():
    """Põe a versão baixada mais nova na frente da que veio no .exe. Chamar antes de importar o yt_dlp."""
    if not FROZEN:
        return
    versions = sorted((d for d in YTDLP_DIR.glob("[0-9]*") if d.is_dir()), key=lambda d: version_key(d.name))
    for old in versions[:-1]:
        shutil.rmtree(old, ignore_errors=True)
    for leftover in YTDLP_DIR.glob("tmp*"):  # app fechado no meio de uma atualização
        shutil.rmtree(leftover, ignore_errors=True)
    if not versions:
        return
    folder = str(versions[-1])
    sys.path.insert(0, folder)
    try:
        import yt_dlp
    except Exception:  # a versão nova pede algo que este .exe não tem: fica com a que veio nele
        _forget(folder)
        return
    if Path(yt_dlp.__file__).is_relative_to(folder) and _bundled_is_newer(folder):
        _forget(folder)
        shutil.rmtree(folder, ignore_errors=True)


def _bundled_is_newer(folder):
    """Instalou um .exe novo por cima: o yt-dlp dele pode ser mais novo que o baixado antes."""
    bundled = Path(sys._MEIPASS) / "yt-dlp-version.txt"  # gravado por tools/build_exe.py
    return version_key(bundled.read_text("utf-8")) >= version_key(Path(folder).name)


def _forget(folder):
    sys.path.remove(folder)
    for name in [m for m in sys.modules if m.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
        del sys.modules[name]


def _get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()


def _unpack(release, folder):
    """Baixa o pacote (.whl, um zip só com Python), confere o SHA256 publicado pelo PyPI e abre em `folder`."""
    wheel = next(f for f in release["urls"] if f["filename"].endswith("-py3-none-any.whl"))
    data = _get(wheel["url"])
    if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
        raise ValueError("SHA256 não confere")
    zipfile.ZipFile(io.BytesIO(data)).extractall(folder)


def update():
    """True se baixou uma versão nova (vale na próxima vez que o motor ligar). Sem internet ou com erro: fica como está."""
    if not FROZEN:
        return False
    from yt_dlp.version import __version__ as current
    try:
        release = json.loads(_get(f"{PYPI}/yt-dlp/json"))
        version = release["info"]["version"]
        target = YTDLP_DIR / version
        if version_key(version) <= version_key(current) or target.exists():
            return False
        # o yt-dlp exige uma versão exata do yt-dlp-ejs (os scripts do YouTube que rodam no deno)
        ejs = re.search(r"yt-dlp-ejs==([\w.]+)", " ".join(release["info"]["requires_dist"]))[1]
        YTDLP_DIR.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="tmp", dir=YTDLP_DIR)
        try:
            _unpack(release, tmp)
            _unpack(json.loads(_get(f"{PYPI}/yt-dlp-ejs/{ejs}/json")), tmp)
            Path(tmp).rename(target)  # só aparece com o nome final quando está completo
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return True
    except Exception:
        return False
