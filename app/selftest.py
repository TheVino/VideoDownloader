"""Confere o .exe distribuído por dentro, sem abrir janela: "Video Downloader.exe" --self-test resultado.txt
Sai com 0 se tudo o que o app precisa está no pacote e funciona. Usado por tools/build_exe.py."""
import subprocess
import tempfile
import traceback
from pathlib import Path


def checks():
    from . import downloads, main, media  # noqa: F401 - importa tudo que o app usa (pywebview, .NET, yt-dlp)
    from .config import APP_DIR, ICON, NO_WINDOW, WEB_DIR
    import clr
    import yt_dlp
    clr.AddReference("System.Windows.Forms")
    import System.Windows.Forms  # noqa: F401 - bandeja e área de transferência
    import yt_dlp_ejs  # noqa: F401
    for path in (ICON, WEB_DIR / "index.html", APP_DIR / "browser-extension" / "manifest.json"):
        assert Path(path).exists(), path
    yield f"yt-dlp {yt_dlp.version.__version__} ({yt_dlp.__file__})"
    run = lambda *args: subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", check=True,
                                       creationflags=NO_WINDOW).stdout.splitlines()[0]
    yield run(downloads.DENO, "--version") + f" ({downloads.DENO})"
    yield run(media.FFMPEG, "-version") + f" ({media.FFMPEG})"
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "clip.mp4"
        subprocess.run([str(media.FFMPEG), "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2", str(clip)], check=True,
                       creationflags=NO_WINDOW)
        assert 1.9 < media.media_duration(clip) < 2.1
    with yt_dlp.YoutubeDL(downloads.base_opts()) as ydl:
        assert ydl.params["js_runtimes"]["deno"]["path"] == downloads.DENO
    yield "ok"


def run(output):
    lines = []
    try:
        lines.extend(checks())
    except BaseException:
        lines.append(traceback.format_exc())
    Path(output).write_text("\n".join(lines) + "\n", "utf-8")
    return 0 if lines[-1] == "ok" else 1
