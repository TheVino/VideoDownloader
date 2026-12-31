"""Testes do motor (engine/) e da interface (web/) que não precisam de janela nem de internet: python test_app.py
Os do app ficam junto do código dele: cargo test, em src-tauri/."""
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from engine import downloads, ytdlp

ROOT = Path(__file__).resolve().parent


class Tests(unittest.TestCase):
    def test_interrupted(self):
        """App fechado no meio de uma conversão: aproveita o arquivo pronto, nunca um pela metade."""
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            for name in ("a.mp4.part", "a.f137.mp4", "a.f251-1.webm", "a.temp.mp4", "a.norm.mp3", "a.jpg"):
                (stage / name).touch()
            self.assertIsNone(downloads.interrupted(stage))
            (stage / "a").mkdir()
            for name in ("a/01 - capítulo.mp4", "Sr. Fulano.mp4"):
                (stage / name).touch()
            self.assertEqual(downloads.interrupted(stage), stage / "Sr. Fulano.mp4")

    def test_children_stay_out_of_the_conversation(self):
        """Um programa aberto pelo motor não herda a entrada (o ffmpeg travava esperando nela) nem escreve na saída."""
        code = """if 1:
            import subprocess, sys, threading
            from engine import bridge
            requests = bridge.take_over()
            def work():
                child = "import sys; sys.stdin.read(); print('lixo')"
                bridge.send({"code": subprocess.run([sys.executable, "-c", child]).returncode})
            threading.Thread(target=work, daemon=True).start()
            requests.read()"""
        engine = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        timer = threading.Timer(15, engine.kill)
        timer.start()
        answer = engine.stdout.readline()
        timer.cancel()
        engine.communicate()
        self.assertEqual(json.loads(answer or "null"), {"code": 0})

    def test_newer_version(self):
        source = (ROOT / "web/js/app.js").read_text("utf-8")
        function = re.search(r"^function newer\(.*?^}", source, re.M | re.S)[0]
        cases = [["v1.10.0", "1.9.2"], ["v2.0.0", "1.99.99"], ["v1.0.4", "1.0.4"], ["v1.0.4", "2.0.0"], ["v1.9.9", "1.10.0"]]
        script = f"{function}; console.log(JSON.stringify({json.dumps(cases)}.map((c) => newer(...c))))"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [True, True, False, False, False])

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
