"""Caminhos e constantes. Sem dependências pesadas: é importado antes de tudo, até pela checagem de instância única."""
import os
import subprocess
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # rodando do .exe distribuído (tools/build_exe.py), sem Python instalado
APP_DIR = Path(__file__).resolve().parent.parent  # raiz do projeto (no .exe distribuído: a pasta _internal)
BIN_DIR = APP_DIR / "bin"  # só no .exe distribuído: ffmpeg.exe e deno.exe
WEB_DIR = APP_DIR / "web"
ICON = str(APP_DIR / "assets" / "icon.ico")
OVERLAY_ICON = str(APP_DIR / "assets" / "overlay.ico")  # o mesmo quadrado, com uma janelinha (tools/make_icon.py)
LAUNCHER = Path(sys.executable) if FROZEN else APP_DIR / "Video Downloader.exe"  # como reabrir o app
ENTRY_SCRIPT = APP_DIR / "VideoDownloader.py"
APP_NAME = "Video Downloader"  # título da janela: a instância única procura a janela por ele
APP_ID = "VideoDownloader"     # identidade na barra de tarefas e nome do mutex

# Dados do app fora do AppData de propósito: o Python da Microsoft Store é um app empacotado e o Windows
# redireciona o que ele grava no AppData para uma pasta privada, que o ffmpeg (outro programa) não enxerga.
# VIDEODOWNLOADER_DATA aponta para outra pasta (útil para testar sem mexer nos seus dados).
DATA = Path(os.environ.get("VIDEODOWNLOADER_DATA") or Path.home() / ".videodownloader")
SETTINGS_FILE = DATA / "settings.json"
HISTORY_FILE = DATA / "history.json"     # itens finalizados
PENDING_FILE = DATA / "pending.json"     # downloads não terminados: retomados ao reabrir
POSITIONS_FILE = DATA / "positions.json"  # onde parou em arquivos que não são itens da lista (faixas, capítulos)
IPC_FILE = DATA / "ipc.port"             # porta onde o app aberto recebe links de uma 2ª abertura
WEBVIEW_DIR = DATA / "webview"           # perfil do WebView2 (cache da interface e das miniaturas)
YTDLP_DIR = DATA / "yt-dlp"              # só no .exe distribuído: versões novas do yt-dlp (app/ytdlp.py)
# ids já baixados (formato do yt-dlp), separados por tipo: ter o MP3 de um vídeo não impede baixar o MP4 dele
ARCHIVES = {"video": DATA / "archive-video.txt", "audio": DATA / "archive-audio.txt"}

PROTOCOL = "videodownloader"  # videodownloader://add?url=... (botão do navegador)
# As páginas e os vídeos são servidos pelo próprio WebView2 a partir de pastas do disco (ver gui.serve).
# ".example" é reservado e nunca resolve na internet; ".local" trava (o Chromium tenta mDNS).
APP_HOST, MEDIA_HOST = "app.example", "media.example"

QUALITIES = ("Melhor", "1080p", "720p", "480p", "M4A", "MP3")
AUDIO_QUALITIES = ("M4A", "MP3")
MEDIA_EXT = {".mp4", ".webm", ".mkv", ".mov", ".m4a", ".mp3", ".opus", ".ogg", ".flac", ".wav"}
AUDIO_EXT = {".mp3", ".m4a", ".opus", ".ogg", ".flac", ".wav"}

WORKERS = 3          # downloads simultâneos
HISTORY_MAX = 300    # ponytail: histórico em JSON regravado a cada item; trocar por sqlite se crescer muito
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # subprocessos sem piscar janela de console
NO_CONSOLE = getattr(subprocess, "DETACHED_PROCESS", 0)  # idem, e sem o conhost.exe junto (para o ffmpeg)
