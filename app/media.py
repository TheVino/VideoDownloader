"""Tudo que usa o ffmpeg: duração, conversões com progresso, volume uniforme, reduzir tamanho e legendas."""
import math
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import DownloadCancelled, PostProcessingError

from . import gui, library, win32
from .config import BIN_DIR, FROZEN, NO_CONSOLE

# O YouTube só entrega vídeo e áudio separados, e o ffmpeg junta. O corte de trechos do yt-dlp ignora
# ffmpeg_location e procura "ffmpeg.exe" no PATH, então expomos o binário do imageio-ffmpeg com esse nome.
if FROZEN:
    FFMPEG = BIN_DIR / "ffmpeg.exe"
else:
    import imageio_ffmpeg
    FFMPEG = Path(imageio_ffmpeg.get_ffmpeg_exe()).with_name("ffmpeg.exe")
    if not FFMPEG.exists():
        os.link(imageio_ffmpeg.get_ffmpeg_exe(), FFMPEG)  # hardlink: mesmo arquivo, sem ocupar espaço
os.environ["PATH"] = f"{FFMPEG.parent}{os.pathsep}{os.environ['PATH']}"

converting = set()  # ids de cortes e reduções em andamento (stop_conversions)
LANGS = {"por": "lang.por", "pt": "lang.por", "eng": "lang.eng", "en": "lang.eng", "spa": "lang.spa", "es": "lang.spa"}  # web/js/i18n.js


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


# ponytail: o yt-dlp mede duração (pular patrocínio, capítulos) só com ffprobe, que o imageio-ffmpeg não traz;
# trocamos por media_duration (ffmpeg -i). Se um dia instalar o ffprobe, dá para remover estas linhas.
FFmpegPostProcessor._get_real_video_duration = _duration_without_ffprobe


def run_ffmpeg(args, duration, rid, verb, start=0.0, span=1.0):
    """Roda o ffmpeg mostrando progresso na linha rid (de start a start+span). O "×" mata o processo."""
    cmd = [str(FFMPEG), "-y", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
                            errors="replace", creationflags=NO_CONSOLE)
    last = 0.0
    for line in proc.stdout:
        if rid in library.cancelled:
            proc.kill()
            proc.wait()
            raise DownloadCancelled()
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit() and duration and time.monotonic() - last > 0.2:
            last = time.monotonic()
            pct = start + span * min(int(value) / 1e6 / duration, 1)
            gui.set_progress(rid, pct)
            gui.js("rowProgress", rid, pct, f"{pct:.0%}", verb)
    return proc.wait() == 0


def stop_conversions():
    """O app está fechando: cancela cortes e reduções e espera apagarem os arquivos pela metade."""
    library.cancelled.update(converting)
    end = time.monotonic() + 3
    while converting and time.monotonic() < end:
        time.sleep(0.05)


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


def stamp(seconds):
    """Tempo para nome de arquivo (sem ":"): 80 -> "1m20s"."""
    s = int(seconds)
    return f"{s // 60}m{s % 60:02d}s"


def chapters(path):
    """Capítulos embutidos no arquivo (o yt-dlp grava os do YouTube): [{start, title}]. Menos de 2: nenhum."""
    found = [{"start": float(m[1]), "title": (m[2] or "").strip()} for m in re.finditer(
        r"Chapter #\d+:\d+: start ([\d.]+), end [\d.]+(?:\s*\n\s*Metadata:\s*\n\s*title\s*: ([^\n]*))?", probe(path))]
    return found if len(found) > 1 else []


def snapshot(path, seconds):
    """Salva o quadro em `seconds` como PNG ao lado do vídeo. Devolve o caminho, ou None."""
    dst = path.with_name(f"{path.stem} ({stamp(seconds)}).png")
    subprocess.run([str(FFMPEG), "-v", "error", "-y", "-ss", str(seconds), "-i", str(path), "-map", "0:V:0",
                    "-frames:v", "1", str(dst)], creationflags=NO_CONSOLE)
    return dst if dst.exists() else None


def start_cut(entry, rid, start, end, gif=False):
    threading.Thread(target=cut, args=(entry, rid, start, end, gif), daemon=True).start()


def cut(entry, rid, start, end, gif=False):
    """Salva o trecho start..end como um item novo: vídeo/áudio sem recodificar (na hora, mas o começo cai no
    quadro-chave anterior, até uns segundos antes) ou GIF (480px, 12 quadros/s, paleta própria)."""
    src = Path(entry["file"])
    span = end - start
    name = f"{src.stem} ({stamp(start)}-{stamp(end)})"
    if gif:
        dst, verb = src.with_name(name + ".gif"), "verb.gif"
        args = ["-ss", str(start), "-t", str(span), "-i", str(src), "-map", "0:V:0", "-vf",
                "fps=12,scale='min(480,iw)':-2:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
                "[b][p]paletteuse=dither=bayer:bayer_scale=4", "-loop", "0"]
    else:
        dst, verb = src.with_name(name + src.suffix), "verb.cutting"
        args = ["-ss", str(start), "-i", str(src), "-t", str(span), "-map", "0", "-c", "copy",
                "-avoid_negative_ts", "make_zero"]
    new = library.new_entry(rid, entry["url"], f"{entry['title']} ({stamp(start)}-{stamp(end)})",
                            entry.get("thumb"), entry.get("params"))
    gui.js("rowNew", rid, new["title"], new["thumb"], verb)
    converting.add(rid)
    ok = None
    gui.set_progress(rid, 0)
    try:
        ok = run_ffmpeg([*args, str(dst)], span, rid, verb)
    except DownloadCancelled:
        pass
    finally:
        library.cancelled.discard(rid)
        gui.drop_progress(rid)
        if not ok:
            dst.unlink(missing_ok=True)
        converting.discard(rid)
    if not ok:
        return None if ok is None else library.finish(new, "fail", "note.ffmpegFailed")
    new["file"] = str(dst)
    library.finish(new, "done")


# Reduzir: (kbps do áudio, mínimo de kbps do vídeo). Tenta o normal; se não couber, aperta (240p, áudio 64k).
TIERS = ((96, 150), (64, 80))


def bitrates(seconds, mb):
    """(áudio, vídeo) em kbps para `seconds` de vídeo caber em `mb` MB, ou None se nem apertando fica aceitável."""
    budget = mb * 8000 * 0.96 / seconds  # 96% do limite (margem do contêiner)
    for audio, floor in TIERS:
        if budget - audio >= floor:
            return audio, int(budget - audio)
    return None


def parts_needed(seconds, mb):
    """1 se cabe inteiro (mesmo apertando); senão, quantas partes de até `mb` MB, cada uma na qualidade normal."""
    if bitrates(seconds, mb):
        return 1
    audio, floor = TIERS[0]
    return math.ceil(seconds / (mb * 8000 * 0.96 / (audio + floor)))


def start_compress(entry, rid, mb, parts=1):
    threading.Thread(target=compress, args=(entry, rid, mb, parts), daemon=True).start()


def compress(entry, rid, mb, parts=1):
    """Recodifica em duas passadas para caber em `mb` MB (ou em `parts` arquivos de até `mb` MB cada, divididos por
    tempo; a interface pergunta antes). O resultado vira um item novo na lista."""
    src = Path(entry["file"])
    new = library.new_entry(rid, entry["url"], f"{entry['title']} ({mb} MB)", entry.get("thumb"), entry.get("params"))
    gui.js("rowNew", rid, new["title"], new["thumb"], "verb.shrinking")
    duration = media_duration(src)
    piece = duration / parts
    word = "part" if library.settings.get("lang") == "en" else "parte"
    outputs = [src.with_name(f"{src.stem} ({mb} MB).mp4")] if parts == 1 else \
        [src.with_name(f"{src.stem} ({mb} MB) {word} {i + 1}-{parts}.mp4") for i in range(parts)]
    rates = bitrates(piece, mb)
    if not rates:  # só acontece com parts=1 vindo de fora do fluxo normal
        return library.finish(new, "fail", ["note.tooLong", {"mb": mb}])
    audio, video_kbps = rates
    height = 1080 if video_kbps >= 4000 else 720 if video_kbps >= 1500 else 480 if video_kbps >= 700 \
        else 360 if video_kbps >= 150 else 240
    log = str(src.parent / f".vd-pass-{rid[:8]}")  # log das duas passadas, apagado no fim
    video = ["-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{video_kbps}k",
             "-vf", f"scale=-2:'min({height},ih)'", "-passlogfile", log]
    converting.add(rid)
    ok = True
    gui.set_progress(rid, 0)
    try:
        with win32.keep_awake():
            for i, dst in enumerate(outputs):
                cut = ["-ss", str(i * piece), "-t", str(piece), "-i", str(src)] if parts > 1 else ["-i", str(src)]
                step = 1 / parts
                ok = (run_ffmpeg([*cut, *video, "-pass", "1", "-an", "-f", "null", "NUL"],
                                 piece, rid, "verb.shrinking", i * step, step / 2)
                      and run_ffmpeg([*cut, *video, "-pass", "2", "-c:a", "aac", "-b:a", f"{audio}k",
                                      "-movflags", "+faststart", str(dst)], piece, rid, "verb.shrinking",
                                     i * step + step / 2, step / 2))
                if not ok:
                    break
    except DownloadCancelled:
        ok = None
    finally:
        for f in src.parent.glob(f".vd-pass-{rid[:8]}*"):
            f.unlink(missing_ok=True)
        library.cancelled.discard(rid)
        gui.drop_progress(rid)
        if not ok:
            for dst in outputs:
                dst.unlink(missing_ok=True)
        converting.discard(rid)
    if not ok:
        return None if ok is None else library.finish(new, "fail", "note.reencodeFailed")
    new["file"] = str(outputs[0])
    notes = []
    if parts > 1:
        new["files"] = [str(d) for d in outputs]
        notes.append(["note.parts", {"n": parts}])
    if video_kbps < TIERS[0][1]:
        notes.append(["note.lowQuality", {"mb": mb}])
    library.finish(new, "done", notes)  # o tamanho aparece ao lado de "Concluído"


def subtitle_tracks(path):
    """Legendas embutidas no arquivo, convertidas para WebVTT (o formato que o <video> entende)."""
    tracks = []
    for n, lang in enumerate(re.findall(r"Stream #0:\d+(?:\[\w+\])?(?:\((\w+)\))?: Subtitle", probe(path))):
        vtt = subprocess.run([str(FFMPEG), "-v", "error", "-i", str(path), "-map", f"0:s:{n}", "-f", "webvtt", "-"],
                             capture_output=True, encoding="utf-8", errors="replace", creationflags=NO_CONSOLE).stdout
        if vtt.strip():
            tracks.append({"lang": lang or "und", "label": LANGS.get(lang, lang or ["lang.n", {"n": n + 1}]), "vtt": vtt})
    return tracks
