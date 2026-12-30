"""Motor de downloads: tudo que precisa do yt-dlp, que é feito em Python e muda toda semana. Não tem janela.
O app (src-tauri/src/engine.rs) liga o motor quando precisa dele e desliga quando fica ocioso."""
import json
import os
import sys
import threading

if __package__ in (None, ""):  # rodando do .exe distribuído
    __package__ = "engine"

from engine import bridge, ytdlp


def handle(request, ops):
    try:
        result = {"result": ops[request["op"]](**request["args"])}
    except Exception as e:
        result = {"error": str(e).replace("ERROR: ", "") or type(e).__name__}
    bridge.send({"id": request["id"], **result})


def main():
    requests = os.fdopen(os.dup(0), "r", encoding="utf-8")
    bridge.open_output()
    ytdlp.activate()  # antes de qualquer módulo importar o yt_dlp
    from engine import downloads
    ops = {"download": downloads.run_job, "preview": downloads.preview, "search": downloads.search,
           "follow": downloads.follow, "stream": downloads.stream, "update": ytdlp.update}
    for line in requests:
        request = json.loads(line)
        if request["op"] == "stop":
            bridge.stopping[request["args"]["rid"]] = request["args"]["how"]
        else:
            if request["op"] == "download":  # um "parar" que chegou tarde, da vez anterior deste mesmo item
                bridge.stopping.pop(request["args"]["rid"], None)
            threading.Thread(target=handle, args=(request, ops), daemon=True).start()
    os._exit(0)  # o app fechou a conversa: não espera threads presas na rede


if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-test"]:  # confere o pacote (tools/build.py)
        ytdlp.activate()
        from engine.selftest import run
        sys.exit(run(sys.argv[2]))
    main()
