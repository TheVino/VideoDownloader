"""Uma janela só. Roda antes de carregar as bibliotecas pesadas, então a 2ª abertura é instantânea."""
import ctypes
import socket
import sys

from .config import APP_ID, APP_NAME, IPC_FILE

_mutex = None  # precisa viver até o processo sair


def focus_existing():
    """Se o app já está aberto: repassa o link recebido (botão do navegador), traz a janela para a frente
    e devolve True. Senão, marca este processo como "o" app e devolve False."""
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, f"Local\\{APP_ID}")
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return False
    if len(sys.argv) > 1:
        try:
            with socket.create_connection(("127.0.0.1", int(IPC_FILE.read_text())), timeout=3) as s:
                s.sendall(sys.argv[1].encode("utf-8"))
        except (OSError, ValueError):
            pass
    other = ctypes.windll.user32.FindWindowW(None, APP_NAME)
    if other:
        ctypes.windll.user32.ShowWindow(other, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(other)
    return True
