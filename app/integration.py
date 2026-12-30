"""Integração com o resto do Windows: protocolo videodownloader:// (botão do navegador), links vindos de uma
2ª abertura do app e atualização automática do yt-dlp."""
import re
import socket
import subprocess
import sys
import urllib.parse
import winreg

from . import gui, win32, ytdlp
from .config import DATA, FROZEN, ICON, IPC_FILE, NO_WINDOW, PROTOCOL, WEB_DIR

external = []  # links recebidos na abertura (o JS baixa assim que carrega)


def external_url(arg):
    """Link vindo de fora: 'videodownloader://add?url=...' (botão do navegador) ou um http(s) direto."""
    if arg.startswith(PROTOCOL + ":"):
        arg = urllib.parse.parse_qs(urllib.parse.urlparse(arg).query).get("url", [""])[0]
    return arg if re.match(r"https?://", arg) else None


def collect_args():
    external.extend(u for u in map(external_url, sys.argv[1:]) if u)


def ipc_server():
    """Recebe links de uma 2ª abertura do app (ex.: botão do navegador com o app já aberto; ver instance.py)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    DATA.mkdir(parents=True, exist_ok=True)
    IPC_FILE.write_text(str(srv.getsockname()[1]))
    while True:
        conn, _ = srv.accept()
        with conn:
            url = external_url(conn.recv(65536).decode("utf-8", "replace").strip())
            if url:
                gui.js("externalLinks", [url])


def register_protocol():
    """videodownloader://... passa a abrir o app (registro só do seu usuário, em HKCU)."""
    command = gui.relaunch_command() + ' "%1"'
    base = rf"Software\Classes\{PROTOCOL}"
    for key, name, value in ((base, "", "URL:Video Downloader"), (base, "URL Protocol", ""),
                             (base + r"\DefaultIcon", "", ICON), (base + r"\shell\open\command", "", command)):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def open_bookmarklet_page():
    """Abre web/bookmarklet.html no navegador padrão: instruções da extensão (browser-extension/) e do "favorito".
    O favorito precisa ser arrastado de lá: de dentro do app, o WebView2 não deixa arrastar um link para outro
    programa. Os dois mandam o link pelo protocolo videodownloader://, registrado aqui."""
    register_protocol()
    win32.open_outside(WEB_DIR / "bookmarklet.html")


def update_ytdlp():
    """Roda ao abrir o app. O YouTube muda com frequência; quase sempre a correção é só um yt-dlp novo."""
    if FROZEN:
        updated = ytdlp.update()
    else:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        updated = "Successfully installed" in r.stdout
    if updated:
        gui.js("notify", "msg.ytdlpUpdated")
