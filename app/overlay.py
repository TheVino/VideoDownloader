"""Overlay: mini-player sempre por cima das outras janelas, inclusive de jogos em tela cheia sem bordas.

- fila: as faixas de uma playlist/capítulos, ou o item e os seguintes da lista do app;
- modos vídeo e música (barra compacta com a capa), cada um com tamanho e lugar próprios;
- jogos: detecta o jogo em tela cheia em foco, aplica o perfil dele (lugar, opacidade) e o modo atravessar;
- atalhos globais Ctrl+Alt+... (funcionam com o jogo em foco), só registrados com o overlay aberto.

Em tela cheia *exclusiva* nenhuma janela aparece por cima (limite do Windows)."""
import ctypes
import ctypes.wintypes as wt
import json
import queue
import threading
import time
from pathlib import Path

import webview

from . import gui, library, win32
from .config import APP_ID, APP_NAME, AUDIO_EXT, MEDIA_EXT, OVERLAY_ICON
from .win32 import kernel32, user32

window = None  # janela do mini-player
# "queue"/"index": fila tocando; "game": exe do jogo em foco; "through": modo atravessar; "mode": video/music
state = {"queue": [], "index": 0, "through": False, "taken": [], "mode": "video", "game": None}
SIZE = {"video": (480, 270), "music": (400, 96)}  # pixels "lógicos" (vezes a escala da tela)


def hwnd():
    return ctypes.c_void_p(window.native.Handle.ToInt64())


def js(code):
    if window:
        window.evaluate_js(code)


# ---------- a fila ----------

def file_item(path, title, poster, rid=None):
    return {"key": str(path), "rid": rid, "title": title, "poster": poster, "src": gui.media_url(path),
            "kind": "audio" if Path(path).suffix.lower() in AUDIO_EXT else "video", "stream": False}


def queue_for(rid):
    """Fila ao abrir um item: as faixas dele (playlist, capítulos) ou ele e os seguintes da lista do app."""
    entry = library.find_entry(rid)
    files = [f for f in entry.get("files") or [] if Path(f).exists()]
    if files:
        return [file_item(f, Path(f).stem, entry.get("thumb")) for f in files]
    done = [e for e in reversed(library.history) if e.get("state") == "done" and library.entry_file(e["id"])
            and library.entry_file(e["id"]).suffix.lower() in MEDIA_EXT]  # GIFs e fotos não tocam
    start = next((i for i, e in enumerate(done) if e["id"] == rid), None)
    if start is None:  # sem arquivo (ex.: "Já baixado"): open_items avisa
        return []
    return [file_item(library.entry_file(e["id"]), e["title"], e.get("thumb"), e["id"]) for e in done[start:]]


def current():
    return state["queue"][state["index"]] if state["queue"] else None


def item_pos(item):
    """Onde continuar: itens da lista guardam no histórico; faixas soltas, em positions.json."""
    if item.get("stream"):
        return 0
    if item.get("rid"):
        return (library.find_entry(item["rid"]) or {}).get("pos", 0)
    return library.positions.get(item["key"], 0)


def save_pos(item, pos):
    """pos: [segundos, duração] (a página manda os dois; perto do fim conta como assistido). Devolve onde ficou."""
    seconds, duration = pos if isinstance(pos, list) else (pos, 0)
    if not item or item.get("stream"):
        return seconds
    if item.get("rid"):
        return library.save_position(item["rid"], seconds, duration)
    return library.save_file_position(item["key"], seconds, duration)


def go(delta, pos):
    """Anterior/próximo. Guarda onde parou no atual. False se não há para onde ir."""
    target = state["index"] + delta
    if not 0 <= target < len(state["queue"]):
        return False
    save_pos(current(), pos)
    state["index"] = target
    return True


def info():
    """O item atual, onde continuar e o estado do overlay (lido pela página quando carrega um item)."""
    item = current()
    start = state.pop("start", None)
    return {"item": item, "pos": start if start is not None else item_pos(item), "index": state["index"],
            "count": len(state["queue"]), "opacity": opacity(), "through": state["through"],
            "auto": library.settings.get("auto_through", True), "keys": [h[2] for h in HOTKEYS.values()],
            "taken": state["taken"], "lang": library.settings.get("lang", "pt")}


# ---------- abrir e fechar ----------

def open_items(items, index=0, pos=None, append=False):
    """Abre o overlay com uma fila (ou acrescenta na fila de um overlay já aberto). Devolve um aviso ou None."""
    global window
    items = [i for i in items if i.get("src")]
    if not items:
        return "msg.notFound"
    if window and append:
        state["queue"] += items
        js(f"queued({len(items)})")
        return None
    state.update(queue=items, index=index, start=pos)
    if window:
        js("load()")
        return None
    window = webview.create_window(f"{APP_NAME} - overlay", html='<body style="background:#000">', js_api=gui.api,
                                   width=SIZE["video"][0], height=SIZE["video"][1], min_size=(240, 80),
                                   frameless=True, easy_drag=False, on_top=True, focus=False, background_color="#000000")
    window.events.loaded += _loaded
    window.events.shown += _shown
    state.update(through=False, game=None, taken=start_hotkeys())
    if not getattr(watch_loop, "started", False):
        watch_loop.started = True
        threading.Thread(target=watch_loop, daemon=True).start()
    return None


def watch_after(entry):
    """"Assistir no overlay ao terminar": abre o overlay, ou entra na fila se ele já estiver aberto."""
    items = queue_for(entry["id"])
    open_items(items if entry.get("files") else items[:1], append=bool(window))
    if window:
        js(f"flash({json.dumps(['ov.queued', {'title': entry['title'][:60]}])})")


def close():
    global window
    stop_hotkeys()
    if window:
        remember_rect()
        library.save_settings()
        win, window = window, None
        win.destroy()


def _loaded():
    window.events.loaded -= _loaded
    gui.serve(window, "overlay.html")


def _shown():
    h = hwnd()
    # ícone próprio na barra de tarefas (ID diferente do app: grupo e ícone separados) e na moldura da janela
    win32.set_taskbar_identity(h.value, APP_ID + ".Overlay", APP_NAME + " - overlay", OVERLAY_ICON, gui.relaunch_command())

    def set_icon():
        from System.Drawing import Icon
        window.native.Icon = Icon(OVERLAY_ICON)
    gui.ui_invoke(set_icon, window)
    # fora da barra de tarefas e do Alt+Tab (TOOLWINDOW); LAYERED para a opacidade
    win32.set_ex_style(h, add=win32.EX_TOOLWINDOW | win32.EX_LAYERED)
    win32.set_alpha(h, library.settings.get("overlay_opacity", 100))
    user32.ShowWindow(h, 0)  # o estilo de "ferramenta" só vale depois de esconder e mostrar de novo
    user32.ShowWindow(h, 4)  # SW_SHOWNOACTIVATE: o jogo continua com o teclado
    saved = library.settings.get(_slot(state["mode"]))
    scale = user32.GetDpiForWindow(h) / 96
    w, ht = SIZE[state["mode"]]
    win32.move_window(h, *(saved or corner_rect(0, w * scale, ht * scale)))
    if user32.GetForegroundWindow() == h.value:  # ao ser criada a janela ganha o foco: devolve para o app
        user32.SetForegroundWindow(ctypes.c_void_p(gui.hwnd))


# ---------- tamanho, lugar, modo ----------

def corner_rect(corner, w, h):
    """Retângulo encostado num canto da área útil: 0 ↘, 1 ↙, 2 ↖, 3 ↗."""
    area, margin = win32.monitor_info(hwnd()).work, 16
    x = area.right - w - margin if corner in (0, 3) else area.left + margin
    y = area.bottom - h - margin if corner in (0, 1) else area.top + margin
    return x, y, w, h


def next_corner():
    state["corner"] = (state.get("corner", 0) + 1) % 4
    _, _, w, h = win32.window_rect(hwnd())
    win32.move_window(hwnd(), *corner_rect(state["corner"], w, h))


def place(x, y, w, h):  # arrastar/redimensionar: a página manda o retângulo inteiro, em pixels reais
    win32.move_window(hwnd(), x, y, max(w, 240), max(h, 80))


def _slot(mode):
    return "overlay" if mode == "video" else "overlay_music"


def _profile(game):
    return library.settings.setdefault("profiles", {}).setdefault(game, {}) if game else {}


def remember_rect():
    """Guarda onde o overlay está: no perfil do jogo em foco (modo vídeo) ou no lugar padrão do modo."""
    rect = win32.window_rect(hwnd())
    if state["game"] and state["mode"] == "video":
        _profile(state["game"])["rect"] = rect
    else:
        library.settings[_slot(state["mode"])] = rect


def _rect_for(mode):
    saved = _profile(state["game"]).get("rect") if mode == "video" else None
    saved = saved or library.settings.get(_slot(mode))
    if saved:
        return saved
    scale = user32.GetDpiForWindow(hwnd()) / 96
    w, h = SIZE[mode][0] * scale, SIZE[mode][1] * scale
    x, y, cw, ch = win32.window_rect(hwnd())
    return x + cw - w, y + ch - h, w, h  # tamanho padrão, mantendo o canto inferior direito


def set_mode(mode):
    """Vídeo ou música. Cada modo lembra o próprio tamanho e lugar."""
    if mode != state["mode"]:
        remember_rect()
        state["mode"] = mode
        win32.move_window(hwnd(), *_rect_for(mode))


def opacity():
    return _profile(state["game"]).get("opacity") or library.settings.get("overlay_opacity", 100)


def set_opacity(percent):
    """20% a 100%. Em jogo, fica no perfil dele."""
    percent = max(20, min(100, int(percent)))
    if state["game"]:
        _profile(state["game"])["opacity"] = percent
    else:
        library.settings["overlay_opacity"] = percent
    win32.set_alpha(hwnd(), percent)
    js(f"showOpacity({percent})")


def set_through(on, quiet=False):
    """Modo atravessar: os cliques passam para a janela de baixo (o jogo)."""
    if on:
        win32.set_ex_style(hwnd(), add=win32.EX_TRANSPARENT)
    else:
        win32.set_ex_style(hwnd(), remove=win32.EX_TRANSPARENT)
    state["through"] = on
    js(f"showThrough({json.dumps(on)}, {json.dumps(quiet)})")


def toggle_hidden():
    h = hwnd()
    user32.ShowWindow(h, 0 if user32.IsWindowVisible(h) else 4)  # esconde / mostra sem ativar


# ---------- jogos: perfil e modo atravessar automático ----------

def foreground_game():
    """Nome do exe se a janela em foco ocupa o monitor inteiro (jogo em tela cheia ou sem bordas);
    None se é uma janela comum; "manter" se o foco está no próprio app (não muda nada)."""
    h = user32.GetForegroundWindow()
    if not h or h in (gui.hwnd, hwnd().value):
        return "manter"
    if win32.window_class(h) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return None  # área de trabalho, barra de tarefas
    m = win32.monitor_info(ctypes.c_void_p(h)).monitor
    if win32.window_rect(ctypes.c_void_p(h)) != [m.left, m.top, m.right - m.left, m.bottom - m.top]:
        return None
    return win32.process_name(h)


def switch_game(game):
    """Entrou num jogo: aplica o perfil dele e liga o modo atravessar. Saiu: guarda o perfil e desfaz."""
    if state["mode"] == "video":
        remember_rect()  # guarda onde estava (perfil do jogo anterior ou posição normal)
    state["game"] = game
    if state["mode"] == "video":
        win32.move_window(hwnd(), *_rect_for("video"))
    win32.set_alpha(hwnd(), opacity())
    if library.settings.get("auto_through", True) and state["through"] != bool(game):
        set_through(bool(game), quiet=True)
    if game:
        known = "rect" in _profile(game) or "opacity" in _profile(game)
        js(f"flash({json.dumps(['ov.profile' if known else 'ov.game', {'game': game.removesuffix('.exe')}])})")
    library.save_settings()


def watch_loop():
    """A cada meio segundo: acompanha qual jogo está em foco e reafirma o "sempre no topo" (jogos em tela cheia
    sem bordas às vezes também ficam no topo e cobrem o overlay quando ganham o foco)."""
    tick = 0
    while True:
        time.sleep(0.5)
        tick += 1
        if not window:
            continue
        try:
            if tick % 3 == 0:
                win32.bring_to_top(hwnd())
            game = foreground_game()
            if game != "manter" and game != state["game"]:
                switch_game(game)
        except Exception:
            pass  # janela fechando


# ---------- atalhos globais ----------

HOTKEYS = {  # id: (tecla virtual, repete segurando?, nome, ação)
    1: (0x20, False, "Ctrl+Alt+{space}", lambda: js("toggle()")),
    2: (0x25, True, "Ctrl+Alt+←", lambda: js("seekBy(-10)")),
    3: (0x27, True, "Ctrl+Alt+→", lambda: js("seekBy(10)")),
    4: (0x26, True, "Ctrl+Alt+↑", lambda: set_opacity(opacity() + 10)),
    5: (0x28, True, "Ctrl+Alt+↓", lambda: set_opacity(opacity() - 10)),
    6: (0x4F, False, "Ctrl+Alt+O", lambda: set_through(not state["through"])),
    7: (0x48, False, "Ctrl+Alt+H", toggle_hidden),
    8: (0x4E, False, "Ctrl+Alt+N", lambda: js("go(1)")),
    9: (0x42, False, "Ctrl+Alt+B", lambda: js("go(-1)")),
}
_hotkey_thread = None


def _hotkey_loop(ready):
    """Registra os atalhos e espera por eles (o Windows entrega na fila de mensagens desta thread)."""
    msg = wt.MSG()
    user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # cria a fila antes de avisar que está pronta
    taken = [name for i, (vk, repeat, name, _) in HOTKEYS.items() if not win32.register_hotkey(i, vk, repeat)]
    ready.put((kernel32.GetCurrentThreadId(), taken))
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:  # WM_QUIT encerra
        if msg.message == 0x312 and msg.wParam in HOTKEYS:  # WM_HOTKEY
            try:
                HOTKEYS[msg.wParam][3]()
            except Exception:
                pass  # overlay fechando no meio do atalho
    for i in HOTKEYS:
        user32.UnregisterHotKey(None, i)


def start_hotkeys():
    """Devolve os atalhos que outro programa já usa (esses não vão funcionar)."""
    global _hotkey_thread
    if _hotkey_thread:
        return []
    ready = queue.Queue()
    threading.Thread(target=_hotkey_loop, args=(ready,), daemon=True).start()
    _hotkey_thread, taken = ready.get(timeout=5)
    return taken


def stop_hotkeys():
    global _hotkey_thread
    if _hotkey_thread:
        user32.PostThreadMessageW(_hotkey_thread, 0x12, 0, 0)  # WM_QUIT
        _hotkey_thread = None
