// Lançador do Video Downloader: só abre o VideoDownloader.py com o Python do .venv.
// Como o app em si é lido do disco a cada abertura, mudanças no .py/.html valem sem recompilar este .exe.
// Compilar (task "Gerar .exe" do VS Code): csc.exe do .NET Framework, que já vem no Windows. O .exe fica na
// raiz do projeto (ele procura o .venv e o VideoDownloader.py ao lado dele).
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Launcher
{
    [STAThread]
    static void Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(dir, @".venv\Scripts\python.exe");
        string pythonw = Path.Combine(dir, @".venv\Scripts\pythonw.exe");
        if (!File.Exists(pythonw))
        {
            MessageBox.Show("Ambiente Python (.venv) não encontrado.\nAbra o projeto no VS Code e rode Ctrl+Shift+B uma vez.",
                            "Video Downloader", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        // requirements.txt mudou desde a última vez? instala antes de abrir
        string req = Path.Combine(dir, "requirements.txt");
        string stamp = Path.Combine(dir, @".venv\requirements.stamp");
        if (!File.Exists(stamp) || File.GetLastWriteTimeUtc(req) > File.GetLastWriteTimeUtc(stamp))
        {
            var pip = Process.Start(new ProcessStartInfo(python, "-m pip install -q --disable-pip-version-check -r \"" + req + "\"")
                                    { WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true });
            pip.WaitForExit();
            if (pip.ExitCode == 0) File.WriteAllText(stamp, DateTime.Now.ToString("o"));
        }

        // repassa argumentos (ex.: o link vindo do botão do navegador, videodownloader://add?url=...)
        string extra = "";
        foreach (string a in args) extra += " \"" + a.Replace("\"", "") + "\"";
        Process.Start(new ProcessStartInfo(pythonw, "\"" + Path.Combine(dir, "VideoDownloader.py") + "\"" + extra)
                      { WorkingDirectory = dir, UseShellExecute = false });
    }
}
