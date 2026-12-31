"""Caminhos e constantes do motor. O app (src-tauri/) liga o motor e diz onde as coisas estão."""
import os
import subprocess
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # rodando do .exe distribuído (tools/build.py), sem Python instalado
ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = Path(os.environ.get("VIDEODOWNLOADER_BIN") or ROOT / "bin")  # ffmpeg.exe e deno.exe
DATA = Path(os.environ.get("VIDEODOWNLOADER_DATA") or Path.home() / ".videodownloader")
YTDLP_DIR = DATA / "yt-dlp"  # versões novas do yt-dlp (ytdlp.py)
# ids já baixados (formato do yt-dlp), separados por tipo: ter o MP3 de um vídeo não impede baixar o MP4 dele
ARCHIVES = {"video": DATA / "archive-video.txt", "audio": DATA / "archive-audio.txt"}

AUDIO_QUALITIES = ("M4A", "MP3")
MEDIA_EXT = {".mp4", ".webm", ".mkv", ".mov", ".m4a", ".mp3", ".opus", ".ogg", ".flac", ".wav"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # subprocessos sem piscar janela de console
LOW_PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # conversões: só o que sobra do processador
NO_CONSOLE = getattr(subprocess, "DETACHED_PROCESS", 0)  # idem, e sem o conhost.exe junto (para o ffmpeg)
