"""Tudo que usa o yt-dlp: opções, cada download do começo ao fim, prévia, busca, canais acompanhados e streaming.
A fila, o histórico e as configurações são do app (src-tauri/src/queue.rs e store.rs); aqui nada fica guardado."""
import ctypes
import re
import shutil
import time
from collections import deque
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError, ExistingVideoReached, download_range_func

from . import ffmpeg
from .bridge import js, stopping
from .config import ARCHIVES, AUDIO_QUALITIES, BIN_DIR, MEDIA_EXT

DENO = str(BIN_DIR / "deno.exe")  # o YouTube exige um runtime JavaScript para liberar os formatos
LAYOUTS = {  # subpastas dentro da pasta de destino
    "": "%(title)s.%(ext)s",
    "canal": "%(channel,uploader|Outros)s/%(title)s.%(ext)s",
    "playlist": "%(playlist_title|)s/%(title)s.%(ext)s",  # vídeo avulso: sem subpasta
}
SUB_LANGS = ["pt", "pt-BR", "en"]
SPONSOR = ["sponsor", "selfpromo", "interaction", "intro", "outro", "music_offtopic"]  # categorias do SponsorBlock


# ---------- opções do yt-dlp ----------

def base_opts(**extra):
    return {"quiet": True, "noprogress": True, "js_runtimes": {"deno": {"path": DENO}},
            "format_sort": ["res", "vcodec:h264", "acodec:aac"],  # empate de resolução -> codecs que tocam em tudo
            **extra}


def build_options(p, hook, stage):
    """p (params do download): quality, playlist, subs, start, end, folder, layout, sponsor, chapters,
    normalize, force, follow, watch. Baixa em `stage` (ver stage_dir)."""
    layout = LAYOUTS.get(p.get("layout", ""), LAYOUTS[""])
    chapter_dir = layout.rsplit("/", 1)[0] + "/" if "/" in layout else ""
    opts = base_opts(
        # capítulos vão para uma pasta com o nome do vídeo; nomes curtos: o caminho inteiro precisa caber em 260
        outtmpl={"default": layout,
                 "chapter": chapter_dir + "%(title).70s/%(section_number)02d - %(section_title).70s.%(ext)s"},
        paths={"home": str(stage)},
        trim_file_name=120,  # títulos enormes estourariam o limite de caminho do Windows
        noplaylist=not p["playlist"],
        progress_hooks=[hook],
        writethumbnail=True,  # vira a capa embutida (EmbedThumbnail apaga o arquivo depois)
        allow_playlist_files=False,  # senão a capa da playlist em si sobraria na pasta
        postprocessors=[],
    )
    if not p.get("force"):
        opts["download_archive"] = str(archive_for(p["quality"]))
    if p.get("follow") == "channel":
        opts["break_on_existing"] = True  # canal vem do mais novo: parou no 1º já baixado, acabaram os novos
    pps = opts["postprocessors"]  # a ordem importa
    if p.get("sponsor"):
        pps.append({"key": "SponsorBlock", "categories": SPONSOR, "when": "after_filter"})
    if p["quality"] in AUDIO_QUALITIES:
        opts["format"] = "ba[ext=m4a]/ba"
        if p["quality"] == "MP3":
            pps.append({"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"})
    else:
        h = "" if p["quality"] == "Melhor" else f"[height<={p['quality'][:-1]}]"
        opts["format"] = f"bv*{h}+ba/b{h}/bv*+ba/b"
        opts["merge_output_format"] = "mp4"
    if p.get("sponsor"):
        pps.append({"key": "ModifyChapters", "remove_sponsor_segments": SPONSOR})
    if p["subs"] and p["quality"] not in AUDIO_QUALITIES:  # automáticas incluídas: poucos vídeos têm legenda manual
        opts.update(writesubtitles=True, writeautomaticsub=True, subtitleslangs=p.get("langs", SUB_LANGS))
        pps.append({"key": "FFmpegEmbedSubtitle"})
    pps += [{"key": "FFmpegMetadata", "add_metadata": True}, {"key": "EmbedThumbnail"}]  # título, canal, capa
    if p.get("chapters"):
        pps.append({"key": "FFmpegSplitChapters"})
    if p["start"] is not None or p["end"] is not None:
        end = p["end"] if p["end"] is not None else float("inf")
        opts["download_ranges"] = download_range_func(None, [(p["start"] or 0, end)])
        opts["force_keyframes_at_cuts"] = True  # corte exato (re-encoda só as bordas)
    return opts


def archive_for(quality):
    return ARCHIVES["audio" if quality in AUDIO_QUALITIES else "video"]


def clean_title(title):
    """Aba de vídeos de um canal vem como "Canal - Videos"."""
    return re.sub(r" - (Videos|Vídeos)$", "", title or "")


def best_thumb(info):
    if info.get("thumbnail"):
        return info["thumbnail"]
    thumbs = [t for t in info.get("thumbnails") or [] if t.get("url")]
    return max(thumbs, key=lambda t: (t.get("preference") or 0, t.get("width") or 0))["url"] if thumbs else None


# ---------- um download do começo ao fim ----------

SPEED_WINDOW = 3.0  # segundos de amostras na média da velocidade


def make_hook(rid):
    """Progresso do yt-dlp -> linha da interface e ícone da barra de tarefas. Também é onde o "×" cancela.

    A velocidade é a média dos últimos SPEED_WINDOW segundos, calculada aqui: a do yt-dlp é instantânea, pula muito
    e vira "Unknown" quando ele não consegue medir. Conexão parada é avisada pela interface (rowProgress/watchStalls)."""
    last = 0.0
    samples = deque()  # (hora, bytes baixados)
    speed = None  # bytes/s

    def hook(d):
        nonlocal last, speed
        if rid in stopping:  # pausar só vale aqui, durante o download em si
            raise DownloadCancelled()
        info = d.get("info_dict", {})
        if d["status"] == "downloading":
            now, done = time.monotonic(), d["downloaded_bytes"]
            if samples and done < samples[-1][1]:  # começou o próximo arquivo (ex.: o áudio depois do vídeo)
                samples.clear()
            samples.append((now, done))
            while now - samples[0][0] > SPEED_WINDOW:
                samples.popleft()
            if now - last < 0.1:  # o yt-dlp chama isso centenas de vezes por segundo
                return
            last = now
            span = samples[-1][0] - samples[0][0]
            if span >= 0.5:  # pouca amostra ainda: mantém a última velocidade (ou nenhuma) em vez de chutar
                speed = (samples[-1][1] - samples[0][1]) / span
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = done / total if total else 0
            # a interface formata no idioma escolhido (app.js: progressText)
            js("rowProgress", rid, pct, ["progress", {"pct": pct, "bps": speed, "n": info.get("playlist_index"),
                                                          "of": info.get("n_entries", "?")}])
        elif d["status"] == "finished":
            js("rowState", rid, "busy", "verb.finishing")
    return hook


def stage_dir(folder, rid):
    """Pasta oculta .vd-<id> dentro do destino, onde o download trabalha; no fim só os arquivos prontos saem dela.
    Assim os .part não aparecem, cancelar é apagar a pasta, o yt-dlp não "reaproveita" um arquivo seu (ex.: um MP3
    usaria e depois apagaria um .m4a de mesmo nome já baixado) e mover o resultado é instantâneo (mesmo disco).
    Mesmo id ao retomar: o yt-dlp continua os .part."""
    stage = Path(folder) / f".vd-{rid[:8]}"
    stage.mkdir(parents=True, exist_ok=True)
    ctypes.windll.kernel32.SetFileAttributesW(str(stage), 0x2)  # FILE_ATTRIBUTE_HIDDEN
    return stage


def deliver(stage, folder):
    """Move os arquivos prontos de stage para folder (mantendo subpastas). Devolve {origem: destino}."""
    moved = {}
    for f in list(stage.rglob("*")):
        if f.is_file() and not f.name.endswith((".part", ".ytdl")):
            dest = Path(folder) / f.relative_to(stage)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.unlink(missing_ok=True)  # baixou de novo: substitui
            shutil.move(f, dest)
            moved[f] = dest
    shutil.rmtree(stage, ignore_errors=True)
    return moved


def interrupted(stage):
    """O arquivo que já estava pronto na pasta de trabalho quando o app foi fechado (ex.: uniformizando o volume).
    O yt-dlp já o conta como baixado, então ele não viria de novo. Vídeo sem som (.f137), .temp e .norm não contam."""
    ready = [f for f in stage.rglob("*") if f.suffix.lower() in MEDIA_EXT and not re.search(r"\.(f[\d-]+|temp|norm)$", f.stem)]
    return min(ready, key=lambda f: len(f.parts), default=None)  # o vídeo inteiro fica acima dos capítulos dele


def run_job(rid, url, params):
    """Um download do começo ao fim. Devolve o que o app grava no histórico: {"state": "done", "skipped" ou "fail",
    "detail", "title", "thumb", "url", "file", "files"}; ou só {"state"}: "paused" (a pasta de trabalho fica, para
    continuar), "cancelled" ou "nothing" (canal acompanhado sem vídeo novo)."""
    p = params
    entry = {"url": url, "title": None, "thumb": None, "file": None}
    end = lambda state, detail="": {**entry, "state": state, "detail": detail}
    js("rowState", rid, "busy", "verb.checkingNew" if p.get("follow") else "verb.fetching")
    stage = stage_dir(p["folder"], rid)
    notes = []
    result = {}
    paused = False
    try:
        if url.startswith("ytsearch1:"):  # linha de texto (app.js: start): baixa o primeiro resultado da busca
            query = entry["title"] = url.removeprefix("ytsearch1:")
            found = search(query)[:1]
            if not found:
                return end("fail", ["note.noResult", {"query": query}])
            url = entry["url"] = found[0]["url"]
        while True:
            try:
                with YoutubeDL(build_options(p, make_hook(rid), stage)) as ydl:
                    info = ydl.extract_info(url, download=False, process=False)
                    if info:
                        entry.update(title=clean_title(info.get("title")) or url, thumb=best_thumb(info))
                        js("rowInfo", rid, entry["title"], entry["thumb"])
                    # já está no archive: o yt-dlp às vezes nem extrai (info vazio; o app acha o título no histórico)
                    if not info or (info.get("_type", "video") == "video" and not p.get("force")
                                    and ydl.in_download_archive(info)):
                        ready = interrupted(stage)
                        if not ready:
                            return end("skipped", "note.alreadyDownloaded")
                        entry["title"] = entry["title"] or ready.stem
                        result = {"requested_downloads": [{"filepath": str(ready)}]}
                        break
                    if stopping.get(rid) == "cancel":
                        raise DownloadCancelled()
                    try:
                        result = ydl.process_ie_result(info, download=True) or {}
                    except ExistingVideoReached:  # acompanhando um canal: chegou nos já baixados
                        pass
                break
            except DownloadError as e:
                refused = p["subs"] and re.search(r"subtitles for '([\w-]+)'", str(e))
                if refused:  # o YouTube recusa muito as traduzidas por ele: tenta de novo sem esse idioma
                    langs = [lang for lang in p.get("langs", SUB_LANGS) if lang != refused[1]]
                    p = p | {"langs": langs, "subs": bool(langs)}
                    notes = ["note.someSubs" if langs else "note.noSubs"]
                    continue
                raise
        for f in list(stage.rglob("*.norm.*")):  # app fechado no meio desta mesma etapa
            f.unlink()
        if p.get("normalize") and p["quality"] in AUDIO_QUALITIES:
            for f in list(stage.rglob("*")):
                if f.suffix.lower() in (".mp3", ".m4a"):
                    ffmpeg.normalize(f, rid)
        moved = deliver(stage, p["folder"]) if stage.exists() else {}
        files = [d for d in moved.values() if d.suffix.lower() in MEDIA_EXT]
        if p.get("follow"):
            if not files:
                return {"state": "nothing"}
            notes.insert(0, ["note.newVideos", {"n": len(files)}])
        downloads = result.get("requested_downloads") or []
        if downloads:
            final = moved.get(Path(downloads[-1]["filepath"]))
            entry["file"] = str(final) if final else None
            if p.get("chapters") and len(files) > 1:
                entry["files"] = sorted(str(m) for m in files if m != final)  # as faixas, em ordem
                notes.insert(0, ["note.split", {"n": len(files) - 1, "folder": Path(entry["file"]).stem[:70]}])
        elif files:  # playlist: vários arquivos; toca a partir do primeiro
            entry["files"] = sorted(str(m) for m in files)
            entry["file"] = entry["files"][0]
            if not p.get("follow"):
                notes.insert(0, ["note.files", {"n": len(files)}])
        return end("done", notes)
    except DownloadCancelled:
        paused = stopping.get(rid) == "pause"
        return {"state": "paused" if paused else "cancelled"}  # cancelado: a pasta de trabalho é apagada no finally
    except Exception as e:
        message = str(e).replace("ERROR: ", "")
        if p.get("follow"):
            return end("fail", ["note.followFailed", {"error": message[:120]}])
        return end("fail", message[:150])
    finally:
        if not paused:  # já vazia se deu certo; app fechado no meio ou pausado: fica, para retomar
            shutil.rmtree(stage, ignore_errors=True)
        stopping.pop(rid, None)


# ---------- prévia e busca ----------

def estimate_sizes(info):
    """Tamanho aproximado de cada qualidade, a partir dos formatos (ordenados do pior para o melhor)."""
    formats, duration = info.get("formats") or [], info.get("duration") or 0
    size = lambda f: f.get("filesize") or f.get("filesize_approx") or (f.get("tbr") or 0) * 125 * duration
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    video = [f for f in formats if f.get("vcodec") not in (None, "none")]
    best_audio = max((f for f in audio if f.get("ext") == "m4a"), key=lambda f: f.get("abr") or 0, default=None)
    best_audio = best_audio or (audio[-1] if audio else None)
    a = size(best_audio) if best_audio else 0
    sizes = {}
    for quality, h in (("Melhor", 10 ** 5), ("1080p", 1080), ("720p", 720), ("480p", 480)):
        fits = [f for f in video if (f.get("height") or 0) <= h]
        if fits:
            f = fits[-1]
            sizes[quality] = {"size": size(f) + (a if f.get("acodec") == "none" else 0), "height": f.get("height")}
    sizes["M4A"] = {"size": a}
    sizes["MP3"] = {"size": duration * 192 * 125}
    return sizes


def preview(url):
    """Título, tamanhos e capítulos não precisam do desafio em JavaScript do YouTube, que só libera os endereços para
    baixar e leva uns 4 s. Se o YouTube não mostrar os formatos sem ele, faz do jeito completo."""
    try:
        return _preview(url, extractor_args={"youtube": {"player_skip": ["js"]}})
    except DownloadError:
        return _preview(url)


def _preview(url, **extra):
    with YoutubeDL(base_opts(noplaylist=True, **extra)) as ydl:
        raw = ydl.extract_info(url, download=False, process=False)
        if raw.get("_type") == "url":  # ex.: link de canal redireciona para a aba de vídeos
            raw = ydl.extract_info(raw["url"], download=False, process=False)
        if raw.get("_type") in ("playlist", "multi_video"):
            return {"kind": "playlist", "url": url, "title": raw.get("title"), "count": raw.get("playlist_count"),
                    "channel": raw.get("channel") or raw.get("uploader"), "thumb": best_thumb(raw)}
        info = ydl.process_ie_result(raw, download=False)
    return {"kind": "video", "url": url, "title": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
            "duration": info.get("duration"), "thumb": best_thumb(info), "sizes": estimate_sizes(info),
            "chapters": len(info.get("chapters") or [])}


def search(query):
    with YoutubeDL(base_opts(extract_flat="in_playlist")) as ydl:
        result = ydl.extract_info(f"ytsearch8:{query}", download=False)
    return [{"url": e.get("url"), "title": e.get("title"), "channel": e.get("channel") or e.get("uploader"),
             "duration": e.get("duration"), "thumb": best_thumb(e)} for e in result.get("entries") or []]


# ---------- canais e playlists acompanhados ----------

def follow(url, quality):
    """Começa a acompanhar um canal/playlist. O que já existe é marcado como visto: só os novos serão baixados."""
    channel = url.endswith("/videos")  # do mais novo para o mais antigo
    with YoutubeDL(base_opts(extract_flat="in_playlist", **({"playlistend": 50} if channel else {}))) as ydl:
        info = ydl.extract_info(url, download=False)
    path = archive_for(quality)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:  # o mesmo formato de linha que o yt-dlp usa
        for e in info.get("entries") or []:
            if e.get("id"):
                f.write(f"{(e.get('ie_key') or e.get('extractor_key') or 'Youtube').lower()} {e['id']}\n")
    return {"url": url, "title": clean_title(info.get("title")) or url, "quality": quality, "channel": channel}


# ---------- assistir sem baixar ----------

# até 720p em H.264 + AAC: o ffmpeg só copia (quase sem CPU) e qualquer player toca
STREAM_FORMAT = "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/b[height<=720]/bv*[height<=720]+ba/b"


def stream(url):
    """Os endereços do vídeo e do áudio no site; quem junta e entrega ao mini-player é src-tauri/src/stream.rs."""
    with YoutubeDL(base_opts(format=STREAM_FORMAT, noplaylist=True)) as ydl:
        info = ydl.extract_info(url, download=False)
    return {"title": info.get("title") or url, "poster": best_thumb(info), "duration": info.get("duration"),
            "inputs": [[f["url"], f.get("http_headers") or {}] for f in info.get("requested_formats") or [info]]}
