"""A conversa com o app: uma linha JSON por mensagem, pedidos pela entrada e respostas pela saída.

    app -> motor   {"id": 7, "op": "preview", "args": {"url": "..."}}
    motor -> app   {"id": 7, "result": ...}  ou  {"id": 7, "error": "..."}
    motor -> app   {"js": "rowProgress", "args": [...]}   chama essa função da interface (web/js/app.js)"""
import ctypes
import json
import msvcrt
import os
import sys
import threading

_lock = threading.Lock()
_out = None
stopping = {}  # id do download -> "pause" ou "cancel"; quem trabalha olha isso para parar


def take_over():
    """Guarda a entrada e a saída verdadeiras só para a conversa e devolve a entrada. O resto do processo e os programas
    que ele abre ficam com o vazio: um print perdido estragaria a conversa, e o ffmpeg que herdasse a entrada travaria
    esperando nela."""
    global _out
    requests = os.fdopen(os.dup(0), "r", encoding="utf-8")
    _out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    null = os.open(os.devnull, os.O_RDWR)
    set_std_handle = ctypes.WinDLL("kernel32").SetStdHandle
    set_std_handle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    for fd in 0, 1, 2:
        os.dup2(null, fd)
        set_std_handle(2 ** 32 - 10 - fd, msvcrt.get_osfhandle(fd))  # o dup2 só troca isto em programas de console
    os.close(null)
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    return requests


def send(message):
    with _lock:
        _out.write(json.dumps(message, ensure_ascii=False) + "\n")
        _out.flush()


def js(fn, *args):
    if _out:
        send({"js": fn, "args": args})
