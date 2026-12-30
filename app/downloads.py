"""Downloads com o yt-dlp: opções, a fila de trabalhos, cada download do começo ao fim, prévia, busca e
canais/playlists acompanhados."""
import re
from collections import deque
import shutil
import threading
import time
import uuid
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError, ExistingVideoReached, download_range_func

from . import gui, library, media, overlay, win32
from .config import AUDIO_QUALITIES, BIN_DIR, FROZEN, MEDIA_EXT, WORKERS

# deno: o YouTube exige um runtime JavaScript para liberar os formatos
if FROZEN:
    DENO = str(BIN_DIR / "deno.exe")
else:
    import deno
    DENO = deno.find_deno_bin()
LAYOUTS = {  # subpastas dentro da pasta de destino
    "": "%(title)s.%(ext)s",
    "canal": "%(channel,uploader|Outros)s/%(title)s.%(ext)s",
    "playlist": "%(playlist_title|)s/%(title)s.%(ext)s",  # vídeo avulso: sem subpasta
}
SPONSOR = ["sponsor", "selfpromo", "interaction", "intro", "outro", "music_offtopic"]  # categorias do SponsorBlock

waiting = []                     # fila: {"id", "url", "params"}; WORKERS threads consomem do começo
_queue = threading.Condition()   # protege `waiting` e acorda as threads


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
        postprocessors=[],
    )
    if not p.get("force"):
        opts["download_archive"] = str(library.archive_for(p["quality"]))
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
        opts.update(writesubtitles=True, writeautomaticsub=True, subtitleslangs=["pt", "pt-BR", "en"])
        pps.append({"key": "FFmpegEmbedSubtitle"})
    pps += [{"key": "FFmpegMetadata", "add_metadata": True}, {"key": "EmbedThumbnail"}]  # título, canal, capa
    if p.get("chapters"):
        pps.append({"key": "FFmpegSplitChapters"})
    if p["start"] is not None or p["end"] is not None:
        end = p["end"] if p["end"] is not None else float("inf")
        opts["download_ranges"] = download_range_func(None, [(p["start"] or 0, end)])
        opts["force_keyframes_at_cuts"] = True  # corte exato (re-encoda só as bordas)
    return opts


def parse_time(text):
    """'80', '1:20' ou '0:01:20' -> segundos; vazio -> None."""
    text = text.strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise ValueError(text)
    secs = 0.0
    for p in parts:
        secs = secs * 60 + float(p)
    return secs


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
        if rid in library.cancelled or rid in library.paused:  # pausar só vale aqui, durante o download em si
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
            gui.set_progress(rid, pct)
            # a interface formata no idioma escolhido (app.js: progressText)
            gui.js("rowProgress", rid, pct, ["progress", {"pct": pct, "bps": speed, "n": info.get("playlist_index"),
                                                          "of": info.get("n_entries", "?")}])
        elif d["status"] == "finished":
            gui.js("rowState", rid, "busy", "verb.finishing")
    return hook


def stage_dir(folder, rid):
    """Pasta oculta .vd-<id> dentro do destino, onde o download trabalha; no fim só os arquivos prontos saem dela.
    Assim os .part não aparecem, cancelar é apagar a pasta, o yt-dlp não "reaproveita" um arquivo seu (ex.: um MP3
    usaria e depois apagaria um .m4a de mesmo nome já baixado) e mover o resultado é instantâneo (mesmo disco).
    Mesmo id ao retomar: o yt-dlp continua os .part."""
    stage = Path(folder) / f".vd-{rid[:8]}"
    stage.mkdir(parents=True, exist_ok=True)
    win32.hide_file(stage)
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


def run_job(job):
    """Um download do começo ao fim. Devolve "paused" se foi pausado (a pasta de trabalho fica, para continuar)."""
    rid, url, p = job["id"], job["url"], job["params"]
    paused = False
    gui.js("rowState", rid, "busy", "verb.checkingNew" if p.get("follow") else "verb.fetching")
    entry = library.new_entry(rid, url, url, None, p)
    stage = stage_dir(p["folder"], rid)
    notes = []
    result = {}
    gui.set_progress(rid, 0)
    try:
        if url.startswith("ytsearch1:"):  # linha de texto (app.js: start): baixa o primeiro resultado da busca
            query = entry["title"] = url.removeprefix("ytsearch1:")
            found = search(query)[:1]
            if not found:
                return library.finish(entry, "fail", ["note.noResult", {"query": query}])
            url = entry["url"] = found[0]["url"]
        while True:
            try:
                with YoutubeDL(build_options(p, make_hook(rid), stage)) as ydl:
                    info = ydl.extract_info(url, download=False, process=False)
                    if info is None:  # já está no archive: o yt-dlp nem extrai
                        previous = next((h for h in reversed(library.history) if h["url"] == url), None)
                        if previous:
                            entry.update(title=previous["title"], thumb=previous["thumb"])
                        return library.finish(entry, "skipped", "note.alreadyDownloaded")
                    entry.update(title=clean_title(info.get("title")) or url, thumb=best_thumb(info))
                    gui.js("rowInfo", rid, entry["title"], entry["thumb"])
                    is_video = info.get("_type", "video") == "video"
                    if is_video and not p.get("force") and ydl.in_download_archive(info):
                        return library.finish(entry, "skipped", "note.alreadyDownloaded")
                    if rid in library.cancelled:
                        raise DownloadCancelled()
                    try:
                        result = ydl.process_ie_result(info, download=True) or {}
                    except ExistingVideoReached:  # acompanhando um canal: chegou nos já baixados
                        pass
                break
            except DownloadError as e:
                if p["subs"] and "subtitles" in str(e):  # o YouTube recusou a legenda: baixa sem ela
                    p = p | {"subs": False}
                    notes.append("note.noSubs")
                    continue
                raise
        if p.get("normalize") and p["quality"] in AUDIO_QUALITIES:
            for f in list(stage.rglob("*")):
                if f.suffix.lower() in (".mp3", ".m4a"):
                    media.normalize(f, rid)
        moved = deliver(stage, p["folder"]) if stage.exists() else {}
        files = [d for d in moved.values() if d.suffix.lower() in MEDIA_EXT]
        if p.get("follow"):
            if not files:  # nada novo: nem aparece na lista
                return gui.js("rowRemove", rid)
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
        library.finish(entry, "done", notes)
        if p.get("watch") and entry["file"]:
            overlay.watch_after(entry)
    except DownloadCancelled:
        if rid in library.paused and rid not in library.cancelled:
            paused = True
            gui.js("rowState", rid, "paused", "verb.paused")
            return "paused"
        # cancelado: a pasta de trabalho é apagada no finally
    except Exception as e:
        message = str(e).replace("ERROR: ", "")
        if p.get("follow"):
            library.finish(entry, "fail", ["note.followFailed", {"error": message[:120]}])
        else:
            library.finish(entry, "fail", message[:150])
    finally:
        if not paused:  # já vazia se deu certo; app fechado no meio ou pausado: fica, para retomar
            shutil.rmtree(stage, ignore_errors=True)
        library.paused.discard(rid)
        gui.drop_progress(rid)


def worker():
    while True:
        with _queue:
            while not waiting:
                _queue.wait()
            job = waiting.pop(0)
        result = None
        try:
            if job["id"] not in library.cancelled:
                with win32.keep_awake():
                    result = run_job(job)
        finally:
            library.cancelled.discard(job["id"])
            if result == "paused":
                library.set_paused(job["id"], True)
            else:
                library.drop_pending(job["id"])


def start_workers():
    for _ in range(WORKERS):
        threading.Thread(target=worker, daemon=True).start()


def enqueue(job, remember=True):
    """Coloca na fila. `remember`: grava em pending.json para retomar se o app fechar no meio."""
    if remember:
        library.add_pending(job)
    with _queue:
        waiting.append(job)
        _queue.notify()


def bump(rid):
    """"Baixar a seguir": passa para o começo da fila."""
    with _queue:
        job = next((j for j in waiting if j["id"] == rid), None)
        if job:
            waiting.remove(job)
            waiting.insert(0, job)


def pause(rid):
    """Na fila: sai dela. Baixando: o hook para o download na próxima atualização (run_job avisa a interface)."""
    with _queue:
        job = next((j for j in waiting if j["id"] == rid), None)
        if job:
            waiting.remove(job)
    if job:
        library.set_paused(rid, True)
        gui.js("rowState", rid, "paused", "verb.paused")
    else:
        library.paused.add(rid)


def unpause(rid):
    job = library.set_paused(rid, False)
    if job:
        gui.js("rowState", rid, "queued", "verb.queued")
        enqueue(job, remember=False)


def discard_paused(rid):
    """O "×" num pausado: ele não está rodando, então apaga aqui o que já tinha baixado."""
    job = library.pending_job(rid)
    if job and job.get("paused"):
        library.drop_pending(rid)
        shutil.rmtree(Path(job["params"]["folder"]) / f".vd-{rid[:8]}", ignore_errors=True)
        library.cancelled.discard(rid)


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
    with YoutubeDL(base_opts(noplaylist=True)) as ydl:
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

def follow(url):
    """Passa a acompanhar um canal/playlist. O que já existe é marcado como visto: só os novos serão baixados."""
    settings = library.settings
    if re.search(r"youtube\.com/(@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+)/?$", url):
        url = url.rstrip("/") + "/videos"  # canal: a aba de vídeos, do mais novo para o mais antigo
    channel = url.endswith("/videos")
    known = next((f for f in settings["follows"] if f["url"] == url), None)
    if known:
        return {"title": known["title"], "already": True}
    opts = base_opts(extract_flat="in_playlist", **({"playlistend": 50} if channel else {}))
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    library.archive_add([e for e in info.get("entries") or [] if e.get("id")], settings["quality"])
    title = clean_title(info.get("title")) or url
    settings["follows"].append({"url": url, "title": title, "quality": settings["quality"], "channel": channel})
    library.save_settings()
    return {"title": title, "already": False}


def check_follows():
    """Ao abrir o app: procura vídeos novos nos canais/playlists acompanhados."""
    for f in library.settings["follows"]:
        rid = str(uuid.uuid4())
        gui.js("rowNew", rid, f["title"], None, "verb.checkingNew")
        params = {"quality": f["quality"], "playlist": True, "subs": False, "start": None, "end": None,
                  "folder": library.settings["folder"], "layout": "canal" if f["channel"] else "playlist",
                  "follow": "channel" if f["channel"] else "playlist"}
        enqueue({"id": rid, "url": f["url"], "params": params}, remember=False)
