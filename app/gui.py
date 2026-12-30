"""A janela principal e o que fala com ela: chamar funções do JS, rodar código na thread da janela, servir as
páginas, ícone na bandeja (notificações) e progresso no ícone da barra de tarefas."""
import ctypes
import json
import os
import re
import sys
import threading
import urllib.parse
from pathlib import Path

from . import win32
from .config import APP_HOST, APP_ID, APP_NAME, ENTRY_SCRIPT, FROZEN, ICON, LAUNCHER, MEDIA_HOST, WEB_DIR

window = None    # janela principal (pywebview)
api = None       # objeto exposto ao JS (api.Api); o overlay usa o mesmo
hwnd = None      # handle da janela principal
tray = None      # ícone na bandeja
taskbar = None   # win32.Taskbar
_progress = {}   # id -> fração dos trabalhos ativos (downloads, conversões)
_lock = threading.Lock()
had_error = False  # algo falhou desde a última vez que você olhou o app (ícone fica vermelho)
restore_rect = None  # maximizada: o retângulo para onde voltar
closed = False  # a janela principal fechou: não há mais com quem falar


def js(fn, *args):
    """Chama uma função do index.html: js("rowState", id, "busy", "...")."""
    if closed:
        return
    window.evaluate_js(f"{fn}({', '.join(json.dumps(a) for a in args)})")


def ui_invoke(fn, win=None):
    """Roda fn na thread da janela (WinForms e WebView2 só aceitam chamadas de lá)."""
    from System import Action
    (win or window).native.Invoke(Action(fn))


def map_host(host, folder, win=None):
    """https://<host>/arquivo passa a servir <folder>/arquivo dentro do WebView2 da janela."""
    win = win or window

    def run():
        from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind
        core = win.native.webview.CoreWebView2
        core.ClearVirtualHostNameToFolderMapping(host)
        core.SetVirtualHostNameToFolderMapping(host, str(folder), CoreWebView2HostResourceAccessKind.Allow)
    ui_invoke(run, win)


def serve(win, page):
    """Abre uma página de web/ na janela. Chamado quando o WebView2 dela fica pronto.

    A página precisa vir de um host virtual (e não do servidor http://127.0.0.1 do pywebview), senão o WebView2
    não entrega os vídeos do disco. E os mapeamentos só valem para páginas carregadas depois deles, então cada
    unidade (C:, F:...) é mapeada antes: assim o player alcança qualquer pasta de download. As páginas são só
    as nossas (nenhum script de fora), então expor as unidades a elas é ok."""
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if os.path.exists(f"{letter}:\\"):
            map_host(f"{letter.lower()}.{MEDIA_HOST}", f"{letter}:\\", win)
    map_host(APP_HOST, WEB_DIR, win)
    win.load_url(f"https://{APP_HOST}/{page}")


def media_url(path):
    """Endereço de um arquivo do disco para o player: C:\\x\\v.mp4 -> https://c.media.example/x/v.mp4."""
    path = Path(path)
    if not path.exists() or not re.fullmatch(r"[A-Za-z]:", path.drive):  # pasta de rede: não mapeada
        return None
    return f"https://{path.drive[0].lower()}.{MEDIA_HOST}/{urllib.parse.quote(path.as_posix()[3:])}"


# ---------- barra de título própria: maximizar e restaurar ----------
# A janela não tem a moldura do Windows (main.py: frameless). Maximizar pelo Windows cobriria a barra de tarefas,
# então o app mesmo leva a janela para a área útil do monitor e lembra para onde voltar.

def handle():
    return ctypes.c_void_p(hwnd)


def toggle_maximize():
    """Devolve True se ficou maximizada."""
    global restore_rect
    if restore_rect:
        win32.move_window(handle(), *restore_rect)
        restore_rect = None
        win32.set_round_corners(handle(), True)
        return False
    restore_rect = win32.window_rect(handle())
    area = win32.monitor_info(handle()).work
    win32.move_window(handle(), area.left, area.top, area.right - area.left, area.bottom - area.top)
    win32.set_round_corners(handle(), False)
    return True


def restore_at(x, y):
    """Arrastou a janela maximizada: volta ao tamanho normal, centralizada embaixo do mouse."""
    global restore_rect
    _, _, w, h = restore_rect
    restore_rect = None
    scale = win32.user32.GetDpiForWindow(handle()) / 96
    rect = [x - w / 2, y - 18 * scale, w, h]
    win32.move_window(handle(), *rect)
    win32.set_round_corners(handle(), True)
    return rect


def bring_back():
    """Traz a janela principal para a frente."""
    window.restore()
    ui_invoke(window.native.Activate)


def notify_os(title, text):
    """Notificação do Windows, só quando o app não está em primeiro plano."""
    if tray and win32.user32.GetForegroundWindow() != hwnd:
        from System.Windows.Forms import ToolTipIcon
        ui_invoke(lambda: tray.ShowBalloonTip(5000, title, text, ToolTipIcon.Info))


# ---------- progresso no ícone da barra de tarefas ----------

def taskbar_update():
    """Média dos trabalhos ativos; sem nenhum, vermelho se algo falhou desde a última vez que você olhou o app."""
    if not taskbar or closed:
        return
    with _lock:
        values = list(_progress.values())
    if values and any(values):
        args = (win32.Taskbar.NORMAL, sum(values) / len(values))
    elif values:
        args = (win32.Taskbar.BUSY,)
    else:
        args = (win32.Taskbar.ERROR, 1.0) if had_error else (win32.Taskbar.NONE,)
    ui_invoke(lambda: taskbar.show(*args))


def set_progress(rid, value):
    with _lock:
        _progress[rid] = value
    taskbar_update()


def drop_progress(rid):
    with _lock:
        _progress.pop(rid, None)
    taskbar_update()


def mark_error(failed=True):
    global had_error
    had_error = failed
    taskbar_update()


# ---------- eventos da janela ----------

def relaunch_command():
    """Como reabrir o app (atalho fixado, protocolo do navegador): pelo .exe, ou pelo pythonw sem console."""
    if LAUNCHER.exists():
        return f'"{LAUNCHER}"'
    return f'"{Path(sys.executable).with_name("pythonw.exe")}" "{ENTRY_SCRIPT}"'


def on_shown():
    global hwnd
    hwnd = window.native.Handle.ToInt64()
    if not FROZEN:  # no .exe distribuído vale a identidade dele: com outra, o atalho fixado e a janela viram dois ícones
        win32.set_taskbar_identity(hwnd, APP_ID, APP_NAME, ICON, relaunch_command())
    # sem moldura, o Windows deixa de minimizar pelo ícone da barra de tarefas; estes estilos devolvem isso
    win32.set_style(handle(), win32.MINIMIZEBOX | win32.SYSMENU)
    win32.set_round_corners(handle(), True)

    def make_tray():  # ícone na bandeja (notificações) e progresso no ícone da barra de tarefas
        global tray, taskbar
        from System.Drawing import Icon
        from System.Windows.Forms import NotifyIcon
        tray = NotifyIcon()
        tray.Icon, tray.Text, tray.Visible = Icon(ICON), APP_NAME, True
        tray.Click += lambda *_: bring_back()
        tray.BalloonTipClicked += lambda *_: bring_back()
        taskbar = win32.Taskbar(hwnd)
    ui_invoke(make_tray)


def on_closing():
    global closed
    closed = True
    if tray:
        tray.Visible = False  # senão o ícone fica "fantasma" na bandeja até passar o mouse


def open_ui():
    window.events.loaded -= open_ui
    window.events.loaded += end_crash_reporter
    serve(window, "index.html")


def end_crash_reporter():
    """O WebView2 abre um processo só para registrar as próprias falhas (Crashpad) e não tem opção para desligá-lo.
    O app não usa esses registros; o WebView2 segue normal sem ele."""
    window.events.loaded -= end_crash_reporter
    pids = []
    ui_invoke(lambda: pids.append(window.native.webview.CoreWebView2.BrowserProcessId))
    win32.end_child(pids[0], "--type=crashpad-handler")
