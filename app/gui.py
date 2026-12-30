"""A janela principal e o que fala com ela: chamar funções do JS, rodar código na thread da janela, servir as
páginas, ícone na bandeja (notificações) e progresso no ícone da barra de tarefas."""
import ctypes
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from . import win32
from .config import APP_HOST, APP_ID, APP_NAME, ENTRY_SCRIPT, FROZEN, ICON, LAUNCHER, MEDIA_HOST, WEB_DIR

SHINE_SECONDS = 1.1  # uma passada do brilho no esqueleto

window = None    # janela principal (pywebview)
api = None       # objeto exposto ao JS (api.Api); o overlay usa o mesmo
hwnd = None      # handle da janela principal
tray = None      # ícone na bandeja
taskbar = None   # win32.Taskbar
_progress = {}   # id -> fração dos trabalhos ativos (downloads, conversões)
_lock = threading.Lock()
had_error = False  # algo falhou desde a última vez que você olhou o app (ícone fica vermelho)
restore_rect = None  # maximizada: o retângulo para onde voltar
skeleton = None  # contornos da interface enquanto o WebView2 liga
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


def current_rect():
    """O retângulo normal da janela, ou None se ela está minimizada ou maximizada pelo Windows (Win + seta)."""
    hidden = win32.user32.IsIconic(handle()) or win32.user32.IsZoomed(handle())
    return restore_rect or (None if hidden else win32.window_rect(handle()))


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


def on_before_show(saved_rect, rows):
    """Na thread da janela, antes de ela aparecer: lugar, tamanho e o esqueleto."""
    global hwnd
    hwnd = window.native.Handle.ToInt64()
    win32.move_window(handle(), *win32.start_rect(saved_rect, *win32.window_rect(handle())[2:]))
    show_skeleton(rows)


def show_skeleton(rows):
    """Desenha os contornos da interface, com um brilho passando, por cima do WebView2, que leva cerca de meio segundo
    para ligar. Sai de cena em open_ui, quando a página fica pronta. As medidas acompanham web/css/app.css."""
    global skeleton
    from System import Array, Single
    from System.Drawing import Color, ColorTranslator, PointF, SolidBrush
    from System.Drawing.Drawing2D import ColorBlend, LinearGradientBrush
    from System.Windows.Forms import DockStyle, PictureBox, Timer
    form = window.native
    scale = win32.user32.GetDpiForWindow(handle()) / 96
    w = form.ClientSize.Width / scale
    dark, soft = "#080312", "#2a2140"
    wrap = 36 if w < 900 else 0  # janela estreita: as opções quebram em duas linhas
    blocks = [(dark, 0, 0, w, 36), (soft, 28, 52, 210, 24), (soft, 28, 86, 270, 10), (soft, w - 158, 58, 130, 26),
              (dark, 28, 118, w - 197, 76), (soft, w - 159, 118, 131, 44), (soft, w - 159, 170, 131, 24)]
    blocks += [(soft, 28 + 70 * i, 207, 62, 24) for i in range(6)] + [(soft, 28 + 146 * i, 244, 128, 12) for i in range(5)]
    blocks += [(soft, 28, 273 + wrap, 330, 26), (soft, 28, 321 + wrap, 200, 12), (soft, w - 260, 313 + wrap, 232, 28)]
    for y in range(400 + wrap, 400 + wrap + 99 * min(rows, 12), 99):
        blocks += [(soft, 28, y, 128, 72), (soft, 172, y + 4, 260, 12), (dark, 172, y + 28, w - 208, 18), (soft, 172, y + 58, 90, 10)]
    skeleton = PictureBox()  # e não Panel: já desenha com buffer duplo, sem piscar
    skeleton.BackColor, skeleton.Dock = form.BackColor, DockStyle.Fill
    span = form.ClientSize.Width * 1.5  # o brilho atravessa a janela e some um instante antes de voltar
    shine = LinearGradientBrush(PointF(0, 0), PointF(span, span / 6), Color.Black, Color.Black)
    blend = ColorBlend()
    blend.Colors = Array[Color]([ColorTranslator.FromHtml(c) for c in (soft, soft, "#5d4d8c", soft, soft)])
    blend.Positions = Array[Single]([0, .3, .5, .7, 1])
    shine.InterpolationColors = blend
    brushes = {soft: shine, dark: SolidBrush(ColorTranslator.FromHtml(dark))}
    start = time.perf_counter()

    def paint(_, e):
        shine.ResetTransform()
        shine.TranslateTransform(span * ((time.perf_counter() - start) / SHINE_SECONDS % 1 - .5), 0)
        for color, *rect in blocks:
            e.Graphics.FillRectangle(brushes[color], *(int(v * scale) for v in rect))
    skeleton.Paint += paint
    timer = Timer()
    timer.Interval = 15
    timer.Tick += lambda *_: skeleton.Invalidate()
    skeleton.Disposed += lambda *_: timer.Dispose()
    form.Controls.Add(skeleton)
    skeleton.BringToFront()
    if win32.animations_on():
        timer.Start()


def on_shown():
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
    """O WebView2 está pronto: abre a interface, já com os dados dentro (window.BOOT). Se ela tivesse que pedi-los
    pela ponte do pywebview, os textos e a lista só apareceriam depois de a página inteira carregar."""
    boot = json.dumps(api.init())

    def prepare():
        core = window.native.webview.CoreWebView2
        core.AddScriptToExecuteOnDocumentCreatedAsync(f"window.BOOT = {boot}")
        core.DOMContentLoaded += lambda *_: skeleton.Dispose()
    ui_invoke(prepare)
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
