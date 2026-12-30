"""Testes da lógica que não precisa de janela nem de internet: python test_app.py"""
import json
import os
import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import downloads, instance, integration, media, win32, ytdlp

ROOT = Path(__file__).resolve().parent


class Tests(unittest.TestCase):
    def test_parse_time(self):
        self.assertEqual([downloads.parse_time(t) for t in ("", "80", "1:20", "0:01:20", "1.5")], [None, 80, 80, 80, 1.5])
        for bad in ("abc", "1:2:3:4", "-5", "1:"):
            self.assertRaises(ValueError, downloads.parse_time, bad)

    def test_external_url(self):
        self.assertEqual(integration.external_url("videodownloader://add?url=https%3A%2F%2Fa.example%2Fv%3Fx%3D1"),
                         "https://a.example/v?x=1")
        self.assertEqual(integration.external_url("https://a.example/v"), "https://a.example/v")
        for bad in ("videodownloader://add?url=file%3A%2F%2F%2FC%3A%2Fx.exe", "C:\\x.exe", "--flag"):
            self.assertIsNone(integration.external_url(bad))

    def test_end_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "--type=x"])
        self.assertFalse(win32.end_child(os.getpid(), "--type=y"))
        self.assertIsNone(child.poll())
        self.assertTrue(win32.end_child(os.getpid(), "--type=x"))
        child.wait(5)

    def test_reopen_while_closing(self):
        """Clicar no app enquanto o anterior ainda fecha (sem janela) tem de abrir, e não sair calado."""
        with mock.patch.multiple(instance, APP_ID="VDTeste", APP_NAME="janela que não existe"):
            closing = win32.kernel32.CreateMutexW(None, False, "Local\\VDTeste")
            threading.Timer(0.3, win32.kernel32.CloseHandle, [closing]).start()
            self.assertFalse(instance.focus_existing())

    def test_start_rect(self):
        center = win32.start_rect(None, 400, 300)
        self.assertEqual(win32.start_rect(center, 900, 900), center)  # lugar salvo, ainda visível
        self.assertEqual(win32.start_rect([-90000, 0, 800, 600], 400, 300), center)  # o monitor de antes sumiu

    def test_fits_in_size(self):
        self.assertEqual(media.parts_needed(60, 10), 1)
        parts = media.parts_needed(3600, 10)
        self.assertGreater(parts, 1)
        audio, video = media.bitrates(3600 / parts, 10)
        self.assertLessEqual((audio + video) * 3600 / parts / 8000, 10)

    def test_version_order(self):
        self.assertGreater(ytdlp.version_key("2026.12.12"), ytdlp.version_key("2026.9.30"))
        self.assertGreater(ytdlp.version_key("2026.12.12.1"), ytdlp.version_key("2026.12.12"))

    def test_wheel_checksum(self):
        original, ytdlp._get = ytdlp._get, lambda url: b"adulterado"
        try:
            release = {"urls": [{"filename": "x-py3-none-any.whl", "url": "", "digests": {"sha256": "0" * 64}}]}
            self.assertRaises(ValueError, ytdlp._unpack, release, ".")
        finally:
            ytdlp._get = original

    def test_same_texts_in_both_languages(self):
        source = (ROOT / "web/js/i18n.js").read_text("utf-8")
        pt, en = source.split("\n  en: {")
        keys = lambda block: set(re.findall(r'(?:^|, |\{ ?|\s)"([a-z]+\d?\.[\w.]+|empty)":', block))
        self.assertEqual(keys(pt.split("\n  pt: {")[1]), keys(en.split("\n  },")[0]))

    def test_firefox_extension_is_current(self):
        import zipfile
        xpi = zipfile.ZipFile(ROOT / "browser-extension/video-downloader-firefox.xpi")
        source = json.loads((ROOT / "browser-extension/manifest.json").read_text("utf-8"))
        packed = json.loads(xpi.read("manifest.json"))
        self.assertEqual(packed["version"], source["version"])
        normal = lambda data: data.replace(b"\r\n", b"\n")
        self.assertEqual(normal(xpi.read("background.js")), normal((ROOT / "browser-extension/background.js").read_bytes()))


if __name__ == "__main__":
    unittest.main()
