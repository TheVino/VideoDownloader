"""Video Downloader: ponto de entrada (é o que o .exe, o Ctrl+Shift+B e o botão do navegador abrem).
O código fica em app/ e a interface em web/; o mapa está no README.md."""
import sys

from app.instance import focus_existing

if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-test"]:  # confere o pacote sem abrir janela (tools/build_exe.py)
        from app import ytdlp
        ytdlp.activate()
        from app.selftest import run
        sys.exit(run(sys.argv[2]))
    if focus_existing():  # já aberto: só traz a janela (e repassa o link, se veio um)
        sys.exit()
    from app import ytdlp
    ytdlp.activate()  # antes de qualquer módulo importar o yt_dlp
    from app.main import run  # bibliotecas pesadas só depois da checagem: a 2ª abertura é instantânea
    run()
 