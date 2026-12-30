"""O que sobrevive entre aberturas (configurações, histórico, downloads pendentes, posições) e o estado
compartilhado entre as threads."""
import ctypes
import json
import os
import threading
from datetime import datetime
from pathlib import Path

from . import gui
from .config import (ARCHIVES, AUDIO_QUALITIES, DATA, HISTORY_FILE, HISTORY_MAX, PENDING_FILE, POSITIONS_FILE,
                     SETTINGS_FILE)

lock = threading.RLock()  # histórico e gravação em disco (a API do pywebview chama em várias threads)
cancelled = set()         # ids cancelados pelo "×" (downloads e conversões olham isso para parar)
paused = set()            # "Pausar" num download em andamento: para e guarda o que já baixou (pending.json)


def load(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def save(path, data):
    with lock:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        os.replace(tmp, path)  # troca atômica: um crash no meio não corrompe o arquivo


# 1ª abertura: português se o Windows estiver em português (LANG_PORTUGUESE = 0x16), senão inglês
LANG = "pt" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x16 else "en"
settings = {"lang": LANG, "folder": str(Path.home() / "Downloads"), "quality": "Melhor", "subs": False, "layout": "",
            "sponsor": False, "chapters": False, "normalize": False, "follows": []} | load(SETTINGS_FILE, {})
history = load(HISTORY_FILE, [])      # itens finalizados, do mais antigo ao mais novo
pending = load(PENDING_FILE, [])      # downloads não terminados
positions = load(POSITIONS_FILE, {})  # caminho do arquivo -> segundos


def save_settings():
    save(SETTINGS_FILE, settings)


# ---------- histórico ----------

def find_entry(rid):
    return next((e for e in history if e["id"] == rid), None)


def entry_file(rid):
    """O arquivo de um item, se ele ainda existe."""
    entry = find_entry(rid)
    path = Path(entry["file"]) if entry and entry.get("file") else None
    return path if path and path.exists() else None


def new_entry(rid, url, title, thumb, params):
    return {"id": rid, "url": url, "title": title, "thumb": thumb, "file": None, "params": params,
            "date": datetime.now().isoformat(timespec="minutes")}


def file_size(entry):
    """Bytes do que foi baixado (todas as partes, se dividido em capítulos ou playlist), ou None."""
    paths = {entry.get("file"), *entry.get("files", [])} - {None}
    return sum(os.path.getsize(p) for p in paths if os.path.exists(p)) or None


def finish(entry, state, detail=""):
    """Registra o fim de um trabalho (done, fail ou skipped) e avisa a interface.
    `detail`: mensagem ou lista de mensagens, como chaves de web/js/i18n.js ("chave" ou ["chave", {variáveis}])."""
    entry.update(state=state, detail=detail)
    if state == "done":
        entry["size"] = file_size(entry)
    with lock:
        history.append(entry)
        del history[:-HISTORY_MAX]
        save(HISTORY_FILE, history)
    if state == "fail":
        gui.mark_error()
    gui.js("rowFinish", entry)
    if state in ("done", "fail"):
        en = settings.get("lang") == "en"
        gui.notify_os(("Done" if en else "Concluído") if state == "done" else ("Failed" if en else "Falhou"), entry["title"])


def remove_entries(ids):
    with lock:
        history[:] = [e for e in history if e["id"] not in ids]
        save(HISTORY_FILE, history)


def save_position(rid, seconds, duration=0):
    """Onde parou. Perto do fim conta como assistido (e a próxima vez começa do início). Avisa a linha da lista."""
    watched = bool(duration) and seconds > duration - 5
    with lock:
        entry = find_entry(rid)
        if not entry:
            return 0 if watched else seconds
        entry["pos"] = 0 if watched else seconds
        if duration:
            entry["dur"] = duration
        entry["watched"] = entry.get("watched", False) or watched
        save(HISTORY_FILE, history)
    gui.js("rowSeen", rid, {"pos": entry["pos"], "dur": entry.get("dur"), "watched": entry["watched"]})
    return entry["pos"]


def save_file_position(path, seconds, duration=0):
    if duration and seconds > duration - 5:
        seconds = 0
    positions[str(path)] = seconds
    save(POSITIONS_FILE, positions)
    return seconds


# ---------- pendentes ----------

def add_pending(job):
    with lock:
        pending.append(job)
        save(PENDING_FILE, pending)


def pending_job(rid):
    return next((j for j in pending if j["id"] == rid), None)


def set_paused(rid, on):
    """Pausado fica em pending.json (com a pasta de trabalho), para continuar depois, até com o app reaberto."""
    with lock:
        job = pending_job(rid)
        if job:
            job["paused"] = on
            save(PENDING_FILE, pending)
    return job


def drop_pending(rid):
    with lock:
        pending[:] = [j for j in pending if j["id"] != rid]
        save(PENDING_FILE, pending)


# ---------- já baixados ----------

def archive_for(quality):
    return ARCHIVES["audio" if quality in AUDIO_QUALITIES else "video"]


def archive_add(entries, quality):
    """Marca vídeos como já baixados (mesmo formato de linha que o yt-dlp usa)."""
    with lock:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(archive_for(quality), "a", encoding="utf-8") as f:
            for e in entries:
                f.write(f"{(e.get('ie_key') or e.get('extractor_key') or 'Youtube').lower()} {e['id']}\n")
