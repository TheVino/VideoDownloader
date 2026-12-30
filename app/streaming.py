"""Assistir sem baixar: o ffmpeg junta vídeo + áudio do YouTube em tempo real, sem recodificar, e um servidor
local entrega o resultado ao player do overlay."""
import http.server
import subprocess
import threading
import urllib.parse
import uuid

from yt_dlp import YoutubeDL

from .config import NO_CONSOLE
from .downloads import base_opts, best_thumb
from .media import FFMPEG

# até 720p em H.264 + AAC: o ffmpeg só copia (quase sem CPU) e qualquer player toca
FORMAT = "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/b[height<=720]/bv*[height<=720]+ba/b"
streams = {}  # id -> {"inputs": [(url, headers)], "duration"}
_port = None


class StreamHandler(http.server.BaseHTTPRequestHandler):
    """GET /stream?id=..&t=segundos -> MP4 fragmentado, tocável enquanto chega. Pular = pedir de novo com outro t."""

    def do_OPTIONS(self):  # pré-checagem do navegador (página https pedindo algo de 127.0.0.1)
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        stream = streams.get(q.get("id", [""])[0])
        if not stream:
            return self.send_error(404)
        start = q.get("t", ["0"])[0]
        args = []
        for url, headers in stream["inputs"]:
            args += ["-ss", start, "-headers", "".join(f"{k}: {v}\r\n" for k, v in headers.items()), "-i", url]
        maps = ["-map", "0:v:0?", "-map", f"{len(stream['inputs']) - 1}:a:0?"]
        cmd = [str(FFMPEG), "-v", "error", *args, *maps, "-c", "copy", "-f", "mp4",
               "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"]
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self._cors()
        self.end_headers()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_CONSOLE)
        try:
            while chunk := proc.stdout.read(65536):
                self.wfile.write(chunk)
        except OSError:
            pass  # o player fechou ou pulou para outro ponto
        finally:
            proc.kill()

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def log_message(self, *args):
        pass


def _server_port():
    global _port
    if not _port:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
        _port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
    return _port


def stream_item(url):
    """Extrai o vídeo e registra no servidor local. Devolve um item da fila do overlay."""
    with YoutubeDL(base_opts(format=FORMAT, noplaylist=True)) as ydl:
        info = ydl.extract_info(url, download=False)
    formats = info.get("requested_formats") or [info]
    sid = uuid.uuid4().hex[:8]
    streams[sid] = {"inputs": [(f["url"], f.get("http_headers") or {}) for f in formats], "duration": info.get("duration")}
    return {"key": "stream:" + sid, "rid": None, "title": info.get("title") or url, "poster": best_thumb(info),
            "src": f"http://127.0.0.1:{_server_port()}/stream?id={sid}", "kind": "video", "stream": True,
            "duration": info.get("duration")}
