"""Uma janela só. Roda antes de carregar as bibliotecas pesadas, então a 2ª abertura é instantânea."""
import ctypes
import socket
import sys
import time

from .config import APP_ID, APP_NAME, IPC_FILE

_mutex = None  # precisa viver até o processo sair


def focus_existing():
    """Se o app já está aberto: repassa o link recebido (botão do navegador), traz a janela para a frente
    e devolve True. Senão, marca este processo como "o" app e devolve False.
    Se o outro ainda está abrindo ou fechando (sem janela à vista), espera ele se decidir."""
    global _mutex
    kernel32, user32 = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.windll.user32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    deadline = time.monotonic() + 20
    while True:
        _mutex = kernel32.CreateMutexW(None, False, f"Local\\{APP_ID}")
        if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            return False
        kernel32.CloseHandle(ctypes.c_void_p(_mutex))
        other = user32.FindWindowW(None, APP_NAME)
        if user32.IsWindowVisible(other) or time.monotonic() > deadline:
            break
        time.sleep(0.05)
    if len(sys.argv) > 1:
        try:
            with socket.create_connection(("127.0.0.1", int(IPC_FILE.read_text())), timeout=3) as s:
                s.sendall(sys.argv[1].encode("utf-8"))
        except (OSError, ValueError):
            pass
    if other:
        user32.ShowWindow(other, 9)  # SW_RESTORE
        user32.SetForegroundWindow(other)
    return True
