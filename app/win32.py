"""Chamadas diretas à API do Windows (ctypes): o que o pywebview e a biblioteca padrão não oferecem.
Tudo em pixels reais da tela (o processo é "DPI aware")."""
import ctypes
import ctypes.wintypes as wt
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetForegroundWindow.restype = ctypes.c_void_p
kernel32.OpenProcess.restype = ctypes.c_void_p

# SetWindowPos
NOSIZE, NOMOVE, NOZORDER, NOACTIVATE = 0x1, 0x2, 0x4, 0x10
TOPMOST = ctypes.c_void_p(-1)
# estilos estendidos (GWL_EXSTYLE)
EX_TRANSPARENT, EX_TOOLWINDOW, EX_LAYERED = 0x20, 0x80, 0x80000
# estilos normais (GWL_STYLE)
MINIMIZEBOX, SYSMENU = 0x20000, 0x80000


@contextmanager
def keep_awake():
    """Impede o Windows de suspender enquanto esta thread trabalha (o estado é por thread)."""
    kernel32.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    try:
        yield
    finally:
        kernel32.SetThreadExecutionState(0x80000000)  # ES_CONTINUOUS: libera


class _JOB_LIMITS(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wt.DWORD), ("sizes", ctypes.c_size_t * 2),
                ("active", wt.DWORD), ("affinity", ctypes.c_size_t), ("priority", wt.DWORD * 2),
                ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]


def children_die_with_me():
    """ffmpeg, deno e WebView2 terminam junto com o app, mesmo que ele trave ou seja encerrado à força.
    Por isso o que deve continuar aberto depois (navegador, pastas) sai pelo Explorer: ver open_outside."""
    kernel32.CreateJobObjectW.restype = kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel32.CreateJobObjectW(None, None))  # nunca fechado: o Windows fecha quando o app sai
    limits = _JOB_LIMITS(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel32.AssignProcessToJobObject(job, ctypes.c_void_p(kernel32.GetCurrentProcess()))


class _PROCESSENTRY(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD), ("heap", ctypes.c_size_t),
                ("module", wt.DWORD), ("threads", wt.DWORD), ("parent", wt.DWORD), ("priority", wt.LONG),
                ("flags", wt.DWORD), ("exe", wt.WCHAR * 260)]


def end_child(parent, marker):
    """Encerra o filho direto de `parent` (pid) que tem `marker` na linha de comando. True se encerrou."""
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot = ctypes.c_void_p(kernel32.CreateToolhelp32Snapshot(0x2, 0))  # TH32CS_SNAPPROCESS
    entry, ended = _PROCESSENTRY(ctypes.sizeof(_PROCESSENTRY)), False
    more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        if entry.parent == parent:
            handle = ctypes.c_void_p(kernel32.OpenProcess(0x1001, False, entry.pid))  # TERMINATE | QUERY_LIMITED
            line = ctypes.create_string_buffer(65536)  # UNICODE_STRING (16 bytes) seguido do texto
            if handle and not ctypes.windll.ntdll.NtQueryInformationProcess(handle, 60, line, len(line), None) \
                    and marker in line.raw[16:].decode("utf-16-le", "replace"):  # 60 = ProcessCommandLineInformation
                ended = bool(kernel32.TerminateProcess(handle, 0))
            kernel32.CloseHandle(handle)
        more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return ended


def end_me():
    """Encerra o app na hora, sem despedidas; os filhos vão junto (children_die_with_me)."""
    kernel32.TerminateProcess(ctypes.c_void_p(-1), 0)  # -1 = este processo


def open_outside(path):
    """Abre uma pasta ou arquivo no programa padrão, fora da árvore de processos do app."""
    subprocess.Popen(["explorer", str(path)])


def hide_file(path):
    kernel32.SetFileAttributesW(str(path), 0x2)  # FILE_ATTRIBUTE_HIDDEN


# ---------- janelas e monitores ----------

class _MONITORINFO(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("monitor", wt.RECT), ("work", wt.RECT), ("flags", ctypes.c_uint32)]


def monitor_info(h):
    """.monitor = monitor inteiro, .work = área útil (sem a barra de tarefas), do monitor onde a janela está."""
    info = _MONITORINFO(ctypes.sizeof(_MONITORINFO))
    user32.GetMonitorInfoW(ctypes.c_void_p(user32.MonitorFromWindow(h, 2)), ctypes.byref(info))
    return info


def window_rect(h):
    r = wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return [r.left, r.top, r.right - r.left, r.bottom - r.top]


def move_window(h, x, y, w, ht):
    user32.SetWindowPos(h, None, int(x), int(y), int(w), int(ht), NOACTIVATE | NOZORDER)


def start_rect(saved, w, h):
    """Onde abrir a janela: no lugar salvo, se a barra de título dele ainda cai em algum monitor (um deles pode ter
    sido desligado); senão, no centro do monitor principal."""
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    if saved and user32.MonitorFromPoint(wt.POINT(saved[0] + saved[2] // 2, saved[1] + 10), 0):
        return saved
    area = wt.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)  # SPI_GETWORKAREA: sem a barra de tarefas
    h = min(h, area.bottom - area.top)
    return [(area.left + area.right - w) // 2, (area.top + area.bottom - h) // 2, w, h]


def animations_on():
    """False se você desligou os efeitos de animação nas configurações do Windows."""
    on = wt.BOOL(True)
    user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(on.value)


def bring_to_top(h):
    """Reafirma o "sempre no topo" sem ativar a janela."""
    user32.SetWindowPos(h, TOPMOST, 0, 0, 0, 0, NOMOVE | NOSIZE | NOACTIVATE)


def set_ex_style(h, add=0, remove=0):
    user32.SetWindowLongPtrW(h, -20, (user32.GetWindowLongPtrW(h, -20) | add) & ~remove)


def set_style(h, add):
    user32.SetWindowLongPtrW(h, -16, user32.GetWindowLongPtrW(h, -16) | add)  # GWL_STYLE


def set_round_corners(h, on):
    """Cantos arredondados do Windows 11 (janelas sem moldura vêm com cantos retos)."""
    value = ctypes.c_int(2 if on else 1)  # DWMWCP_ROUND / DWMWCP_DONOTROUND
    ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(value), 4)  # DWMWA_WINDOW_CORNER_PREFERENCE


def set_alpha(h, percent):
    """Opacidade da janela inteira (precisa do estilo EX_LAYERED)."""
    user32.SetLayeredWindowAttributes(h, 0, round(255 * percent / 100), 0x2)  # LWA_ALPHA


def window_class(h):
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(ctypes.c_void_p(h), buf, 64)
    return buf.value


def process_name(h):
    """Nome do exe dono da janela (ex.: "League of Legends.exe")."""
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
    proc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not proc:
        return None
    buf, size = ctypes.create_unicode_buffer(520), ctypes.c_ulong(520)
    kernel32.QueryFullProcessImageNameW(ctypes.c_void_p(proc), 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(ctypes.c_void_p(proc))
    return Path(buf.value).name or None


# ---------- COM ----------

class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]


class _PROPVARIANT(ctypes.Structure):  # só o caso VT_LPWSTR (texto)
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("text", ctypes.c_wchar_p), ("pad", ctypes.c_void_p)]


def _guid(s):
    return _GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


def com_call(ptr, index, *args, argtypes=()):
    """Chama o método número `index` da vtable de um objeto COM."""
    vtbl = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])(ptr, *args)


class Taskbar:
    """ITaskbarList3: barra de progresso no ícone da barra de tarefas. Só pode ser usado na thread da janela."""
    NONE, BUSY, NORMAL, ERROR = 0, 1, 2, 4

    def __init__(self, hwnd):
        self.hwnd = ctypes.c_void_p(hwnd)
        self.ptr = ctypes.c_void_p()
        ctypes.windll.ole32.CoCreateInstance(ctypes.byref(_guid("56FDF344-FD6D-11d0-958A-006097C9A090")), None, 1,
                                             ctypes.byref(_guid("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF")), ctypes.byref(self.ptr))
        com_call(self.ptr, 3)  # HrInit

    def show(self, state, value=0.0):
        if state in (self.NORMAL, self.ERROR):
            com_call(self.ptr, 9, self.hwnd, int(value * 1000), 1000,  # SetProgressValue
                     argtypes=(ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_ulonglong))
        com_call(self.ptr, 10, self.hwnd, state, argtypes=(ctypes.c_void_p, ctypes.c_int))  # SetProgressState


def set_taskbar_identity(hwnd, app_id, name, icon, relaunch):
    """O Python da Microsoft Store roda como app empacotado: na barra de tarefas o Windows mostra o ícone
    do pacote do Python e ignora o ID do processo. Definindo ID + ícone na própria janela, vale o nosso.
    `relaunch` é o comando usado quando o app está fixado na barra e é aberto por ela."""
    ctypes.windll.ole32.CoInitialize(None)
    store = ctypes.c_void_p()
    iid = _guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")  # IPropertyStore
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(ctypes.c_void_p(hwnd), ctypes.byref(iid), ctypes.byref(store)):
        return
    key = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"  # PKEY_AppUserModel_*: 2 comando, 3 ícone, 4 nome, 5 ID
    props = ((2, relaunch), (3, icon + ",0"), (4, name), (5, app_id))  # o ID por último, depois do "relaunch"
    for pid, text in props:  # vtable: 6 = SetValue, 7 = Commit, 2 = Release
        com_call(store, 6, ctypes.byref(_PROPERTYKEY(_guid(key), pid)), ctypes.byref(_PROPVARIANT(31, 0, 0, 0, text)),
                 argtypes=(ctypes.c_void_p, ctypes.c_void_p))
    com_call(store, 7)
    com_call(store, 2)


# ---------- atalhos globais ----------

def register_hotkey(id_, vk, repeat):
    """Ctrl+Alt+tecla. Só funciona na thread que vai ler as mensagens (ver overlay.hotkey_loop)."""
    return user32.RegisterHotKey(None, id_, 0x1 | 0x2 | (0 if repeat else 0x4000), vk)  # ALT|CTRL|NOREPEAT
