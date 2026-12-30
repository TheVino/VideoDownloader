"""A conversa com o app: uma linha JSON por mensagem, pedidos pela entrada e respostas pela saída.

    app -> motor   {"id": 7, "op": "preview", "args": {"url": "..."}}
    motor -> app   {"id": 7, "result": ...}  ou  {"id": 7, "error": "..."}
    motor -> app   {"js": "rowProgress", "args": [...]}   chama essa função da interface (web/js/app.js)"""
import json
import os
import sys
import threading

_lock = threading.Lock()
_out = None
stopping = {}  # id do download -> "pause" ou "cancel"; quem trabalha olha isso para parar


def open_output():
    """Guarda a saída verdadeira só para as mensagens: um print perdido de uma biblioteca estragaria a conversa."""
    global _out
    _out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")


def send(message):
    with _lock:
        _out.write(json.dumps(message, ensure_ascii=False) + "\n")
        _out.flush()


def js(fn, *args):
    if _out:
        send({"js": fn, "args": args})
