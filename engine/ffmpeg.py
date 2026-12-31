"""O que os downloads usam do ffmpeg: medir a duração e uniformizar o volume. As conversões pedidas na lista (cortar,
reduzir, GIF) ficam no app: src-tauri/src/media.rs."""
import os
import re
import subprocess
import time

from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import DownloadCancelled, PostProcessingError

from . import bridge
from .config import BIN_DIR, LOW_PRIORITY, NO_CONSOLE

# O YouTube só entrega vídeo e áudio separados, e o ffmpeg junta. O corte de trechos do yt-dlp ignora
# ffmpeg_location e procura "ffmpeg.exe" no PATH.
FFMPEG = BIN_DIR / "ffmpeg.exe"
os.environ["PATH"] = f"{BIN_DIR}{os.pathsep}{os.environ['PATH']}"


def probe(path):
    """O que o `ffmpeg -i` diz do arquivo (duração, faixas...)."""
    return subprocess.run([str(FFMPEG), "-i", str(path)], capture_output=True, encoding="utf-8", errors="replace",
                          creationflags=NO_CONSOLE).stderr


def media_duration(path):
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe(path))
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0


def _duration_without_ffprobe(self, filepath, fatal=True):
    duration = media_duration(filepath)
    if not duration and fatal:
        raise PostProcessingError(f"Não deu para medir a duração de {filepath}")
    return duration or None


# ponytail: o yt-dlp mede duração (pular patrocínio, capítulos) só com ffprobe, que não vai no pacote (100 MB);
# trocamos por media_duration (ffmpeg -i). Se um dia instalar o ffprobe, dá para remover estas linhas.
FFmpegPostProcessor._get_real_video_duration = _duration_without_ffprobe


def run_ffmpeg(args, duration, rid, verb):
    """Roda o ffmpeg mostrando progresso na linha rid. O "×" mata o processo."""
    cmd = [str(FFMPEG), "-y", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
                            errors="replace", creationflags=NO_CONSOLE | LOW_PRIORITY)
    last = 0.0
    for line in proc.stdout:
        if bridge.stopping.get(rid) == "cancel":
            proc.kill()
            proc.wait()
            raise DownloadCancelled()
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit() and duration and time.monotonic() - last > 0.2:
            last = time.monotonic()
            pct = min(int(value) / 1e6 / duration, 1)
            bridge.js("rowProgress", rid, pct, f"{pct:.0%}", verb)
    return proc.wait() == 0


def normalize(path, rid):
    """Volume uniforme (loudnorm, -14 LUFS como os streamings) mantendo capa e metadados."""
    tmp = path.with_name(path.stem + ".norm" + path.suffix)
    codec = ["-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3"] if path.suffix.lower() == ".mp3" \
        else ["-c:a", "aac", "-b:a", "192k"]
    ok = run_ffmpeg(["-i", str(path), "-map", "0", "-c:v", "copy", "-map_metadata", "0",
                     "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100", *codec, str(tmp)],
                    media_duration(path), rid, "verb.normalizing")
    if not ok:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("note.normalizeFailed")  # chave de tradução: vira o detalhe da linha
    os.replace(tmp, path)
