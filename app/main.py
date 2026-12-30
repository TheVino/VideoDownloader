"""Monta e abre o app."""
import os
import threading

import webview

from . import downloads, gui, integration, library, media, win32
from .api import Api
from .config import APP_NAME, ICON, WEBVIEW_DIR

BACKGROUND = "#0e0a1a"  # o mesmo --page do css/theme.css: evita um clarão branco ao abrir
MIN_SIZE = (760, 640)   # o mesmo MIN_W/MIN_H de web/js/app.js
# O WebView2 abre um processo para cada função. Aqui a placa de vídeo, a rede e o áudio ficam no processo principal
# dele, e as duas janelas dividem um só para as páginas: com o mini-player aberto, 4 processos em vez de 9
# (o quinto, do registro de falhas, é encerrado em gui.end_crash_reporter).
# (ElasticOverscroll repete o que o pywebview pede: só vale a última lista de --disable-features.)
WEBVIEW_ARGS = ("--in-process-gpu --renderer-process-limit=1 --enable-features=NetworkServiceInProcess2 "
                "--disable-features=ElasticOverscroll,AudioServiceOutOfProcess")


def build_window():
    """Cria a janela principal (começa vazia: a página só abre quando o WebView2 está pronto, ver gui.serve)."""
    gui.api = Api()
    gui.window = webview.create_window(APP_NAME, html=f'<body style="background:{BACKGROUND}">', js_api=gui.api,
                                       width=900, height=900, min_size=MIN_SIZE, background_color=BACKGROUND,
                                       frameless=True, easy_drag=False)  # a barra de título é do index.html
    gui.window.events.before_show += lambda: gui.on_before_show(library.settings.get("window"), len(library.history))
    gui.window.events.loaded += gui.open_ui
    gui.window.events.shown += gui.on_shown
    gui.window.events.closing += remember_window
    gui.window.events.closing += gui.on_closing
    downloads.start_workers()
    return gui.window


def remember_window():
    """Reabre no mesmo lugar e tamanho (sem isso, o Windows empilha cada abertura um pouco abaixo e à direita)."""
    rect = gui.current_rect()
    if rect:
        library.settings["window"] = rect
        library.save_settings()


def run():
    win32.children_die_with_me()
    extra = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"{WEBVIEW_ARGS} {extra}"
    integration.collect_args()
    threading.Thread(target=integration.ipc_server, daemon=True).start()
    build_window()
    # Perfil fixo: com o padrão do pywebview (temporário), abrir recria tudo e fechar leva uns 5 s para apagar,
    # e nesse tempo o app ainda conta como aberto.
    webview.start(integration.update_ytdlp, icon=ICON, private_mode=False, storage_path=str(WEBVIEW_DIR))
    media.stop_conversions()
    # Não espera threads presas na rede (downloads pela metade continuam na próxima abertura) nem as DLLs do WebView2,
    # que num os._exit seguram o processo por mais 2 s.
    win32.end_me()
