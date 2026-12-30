"""Confere o motor distribuído por dentro: "Video Downloader Engine.exe" --self-test resultado.txt
Sai com 0 se tudo o que ele precisa está no pacote e funciona. Usado por tools/build.py."""
import subprocess
import tempfile
import traceback
from pathlib import Path


def checks():
    from . import downloads, ffmpeg
    from .config import NO_WINDOW
    import yt_dlp
    import yt_dlp_ejs  # noqa: F401
    yield f"yt-dlp {yt_dlp.version.__version__} ({yt_dlp.__file__})"
    run = lambda *args: subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", check=True,
                                       creationflags=NO_WINDOW).stdout.splitlines()[0]
    yield run(downloads.DENO, "--version") + f" ({downloads.DENO})"
    yield run(ffmpeg.FFMPEG, "-version") + f" ({ffmpeg.FFMPEG})"
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "clip.mp4"
        subprocess.run([str(ffmpeg.FFMPEG), "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2", str(clip)], check=True,
                       creationflags=NO_WINDOW)
        assert 1.9 < ffmpeg.media_duration(clip) < 2.1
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
