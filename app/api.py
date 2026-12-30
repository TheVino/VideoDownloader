"""A ponte com a interface: cada método aqui é chamado pelo JS como `window.pywebview.api.<nome>(...)`
(e devolve uma Promise). Os métodos só validam e delegam para os módulos; a lógica fica lá."""
import json
import os
import subprocess
import tkinter

import webview

from . import downloads, gui, integration, library, media, overlay, streaming, win32
from .config import AUDIO_QUALITIES

# Mensagens para a interface são chaves de web/js/i18n.js: "chave" ou ["chave", {variáveis}].
NOT_FOUND = "msg.notFound"


class Api:
    _resumed = False

    # ---------- início ----------

    def init(self):
        for e in library.history:  # downloads de antes de o tamanho ser guardado
            if e.get("state") == "done" and "size" not in e:
                e["size"] = library.file_size(e)
        return {"settings": library.settings, "history": library.history, "external": integration.external,
                "pending": [{"id": j["id"], "url": j["url"], "paused": j.get("paused", False)} for j in library.pending]}

    def resume(self):
        """Recoloca na fila o que ficou pendente ao fechar o app e procura vídeos novos do que você acompanha.
        Chamado pela interface depois de criar as linhas (senão as respostas chegariam antes delas)."""
        if not Api._resumed:
            Api._resumed = True
            for job in list(library.pending):
                if not job.get("paused"):
                    downloads.enqueue(job, remember=False)
            downloads.check_follows()

    def seen(self):
        """Você voltou ao app: some o vermelho de "algo falhou" no ícone da barra de tarefas."""
        gui.mark_error(False)

    # ---------- downloads ----------

    def download(self, items, options):
        try:
            start, end = downloads.parse_time(options["from"]), downloads.parse_time(options["to"])
        except ValueError as e:
            return ["msg.badTime", {"value": str(e)}]
        if start is not None and end is not None and end <= start:
            return "msg.rangeOrder"
        remembered = ("quality", "subs", "layout", "sponsor", "chapters", "normalize")  # viram o padrão
        library.settings.update({k: options[k] for k in remembered})
        library.save_settings()
        params = {k: options[k] for k in remembered} | {
            "playlist": options["playlist"], "start": start, "end": end,
            "folder": library.settings["folder"], "watch": options.get("watch", False)}
        for it in items:
            downloads.enqueue({"id": it["id"], "url": it["url"], "params": params})
        return None

    def retry(self, rid, force=False):
        """"Tentar de novo" (falhou) ou "Baixar mesmo assim" (já baixado: force)."""
        entry = library.find_entry(rid)
        library.remove_entries([rid])
        params = entry.get("params") or {"quality": library.settings["quality"], "playlist": False, "subs": False,
                                         "start": None, "end": None, "folder": library.settings["folder"], "layout": ""}
        downloads.enqueue({"id": rid, "url": entry["url"], "params": params | {"force": force}})

    def cancel(self, rid):
        library.cancelled.add(rid)
        downloads.discard_paused(rid)

    def pause(self, rid):
        downloads.pause(rid)

    def unpause(self, rid):
        downloads.unpause(rid)

    def bump(self, rid):
        downloads.bump(rid)

    def forget(self, ids):
        library.remove_entries(ids)

    def preview(self, url):
        return downloads.preview(url)

    def search(self, query):
        return downloads.search(query)

    # ---------- canais acompanhados ----------

    def follow(self, url):
        return downloads.follow(url)

    def follows(self):
        return library.settings["follows"]

    def unfollow(self, url):
        library.settings["follows"] = [f for f in library.settings["follows"] if f["url"] != url]
        library.save_settings()

    # ---------- arquivos ----------

    def play(self, rid):
        path = library.entry_file(rid)
        return gui.media_url(path) if path else None

    def save_position(self, rid, seconds, duration=0):
        return library.save_position(rid, seconds, duration)

    def chapters(self, path):
        return media.chapters(path) if path and os.path.exists(path) else []

    def snapshot(self, rid, seconds):
        """Foto do quadro atual: salva ao lado do vídeo e copia a imagem (para colar direto no chat)."""
        path = library.entry_file(rid)
        if not path:
            return NOT_FOUND
        dst = media.snapshot(path, seconds)
        if not dst:
            return "msg.snapshotFailed"

        def run():
            from System.Drawing import Bitmap, Image
            from System.Windows.Forms import Clipboard
            original = Image.FromFile(str(dst))
            copy = Bitmap(original)  # cópia: assim o arquivo não fica preso
            original.Dispose()
            Clipboard.SetImage(copy)
        gui.ui_invoke(run)
        return "msg.snapshot"

    def cut(self, rid, new_id, start, end, gif=False):
        path = library.entry_file(rid)
        if not path:
            return NOT_FOUND
        if gif and end - start > 30:
            return "msg.gifTooLong"
        media.start_cut(library.find_entry(rid), new_id, start, end, gif)

    def trash(self, ids):
        """Manda os arquivos dos itens para a Lixeira (dá para recuperar) e tira os itens da lista."""
        import clr
        clr.AddReference("Microsoft.VisualBasic")
        from Microsoft.VisualBasic.FileIO import FileSystem, RecycleOption, UIOption
        for rid in ids:
            entry = library.find_entry(rid) or {}
            paths = {entry.get("file"), *entry.get("files", [])} - {None}
            for p in paths:
                if os.path.exists(p):
                    FileSystem.DeleteFile(p, UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin)
            for folder in {os.path.dirname(p) for p in entry.get("files", [])}:  # pasta dos capítulos, se vazia
                try:
                    os.rmdir(folder)
                except OSError:
                    pass
        library.remove_entries(ids)

    def reveal(self, rid):
        path = library.entry_file(rid)
        if not path:
            return NOT_FOUND
        subprocess.Popen(f'explorer /select,"{path}"')

    def copy_file(self, rid):
        """Põe o arquivo na área de transferência, para colar num app de mensagem ou e-mail."""
        path = library.entry_file(rid)
        if not path:
            return NOT_FOUND

        def run():
            from System.Collections.Specialized import StringCollection
            from System.Windows.Forms import Clipboard
            files = StringCollection()
            files.Add(str(path))
            Clipboard.SetFileDropList(files)
        gui.ui_invoke(run)
        return "msg.copied"

    def compress(self, rid, new_id, mb, split=False):
        """Reduzir. Se nem apertando couber, devolve {"split": partes} sem começar: a interface explica e pergunta,
        e chama de novo com split=True."""
        path = library.entry_file(rid)
        if not path:
            return NOT_FOUND
        if path.stat().st_size <= mb * 1e6:
            return ["msg.alreadySmall", {"bytes": path.stat().st_size, "mb": mb}]
        duration = media.media_duration(path)
        parts = media.parts_needed(duration, mb)
        if parts > 1 and not split:
            return {"split": parts, "minutes": max(1, round(duration / parts / 60))}
        media.start_compress(library.find_entry(rid), new_id, mb, parts)

    def choose_folder(self):
        picked = gui.window.create_file_dialog(webview.FileDialog.FOLDER, directory=library.settings["folder"])
        if picked:
            library.settings["folder"] = picked[0]
            library.save_settings()
        return library.settings["folder"]

    def open_folder(self):
        win32.open_outside(library.settings["folder"])

    # ---------- área de transferência e botão do navegador ----------

    def paste(self):
        root = tkinter.Tk()  # biblioteca padrão; o clipboard do navegador pediria permissão
        root.withdraw()
        try:
            return root.clipboard_get()
        except tkinter.TclError:
            return ""
        finally:
            root.destroy()

    def set_lang(self, lang):
        library.settings["lang"] = lang
        library.save_settings()
        if overlay.window:
            overlay.js(f"overlayLanguage({json.dumps(lang)})")

    def browser_button(self):
        integration.open_bookmarklet_page()

    # ---------- janela (barra de título própria do index.html) ----------

    def window_rect(self):
        return win32.window_rect(gui.handle())

    def window_place(self, x, y, w, h):
        win32.move_window(gui.handle(), x, y, w, h)

    def window_minimize(self):
        gui.window.minimize()

    def window_toggle_max(self):
        return gui.toggle_maximize()

    def window_restore_at(self, x, y):
        return gui.restore_at(x, y)

    def window_close(self):
        overlay.close()
        gui.window.destroy()

    # ---------- overlay (chamados pelo index.html) ----------

    def open_overlay(self, rid, pos=0):
        """Abre o mini-player com a fila a partir desse item."""
        return overlay.open_items(overlay.queue_for(rid), 0, pos)

    def watch(self, url):
        """Assistir sem baixar."""
        try:
            item = streaming.stream_item(url)
        except Exception as e:
            return ["msg.openFailed", {"error": str(e).replace("ERROR: ", "")[:120]}]
        return overlay.open_items([item])

    # ---------- overlay (chamados pelo overlay.html) ----------

    def overlay_item(self):
        return overlay.info()

    def overlay_go(self, delta, pos):
        return overlay.go(delta, pos)

    def overlay_save(self, pos):
        overlay.save_pos(overlay.current(), pos)

    def overlay_mode(self, mode):
        overlay.set_mode(mode)

    def overlay_auto(self, on):
        library.settings["auto_through"] = on
        library.save_settings()

    def subtitles(self, key):
        return media.subtitle_tracks(key) if os.path.exists(key) else []

    def overlay_rect(self):
        return win32.window_rect(overlay.hwnd())

    def overlay_place(self, x, y, w, h):
        overlay.place(x, y, w, h)

    def overlay_opacity(self, percent):
        overlay.set_opacity(percent)

    def overlay_through(self, on):
        overlay.set_through(on)

    def overlay_corner(self):
        overlay.next_corner()

    def overlay_close(self, pos):
        overlay.save_pos(overlay.current(), pos)
        overlay.close()

    def overlay_back(self, pos):
        """Volta para o app; se o item é da lista, abre o player no mesmo ponto."""
        item = overlay.current()
        pos = overlay.save_pos(item, pos)
        overlay.close()
        gui.bring_back()
        if item.get("rid"):
            gui.js("resumeAt", item["rid"], pos)
