# Arquitetura

Notas para quem mexe no código (o [README](../README.md) apresenta o app). A interface é HTML/CSS/JS rodando numa
janela do [pywebview](https://pywebview.flowrl.com/) (motor WebView2, do Edge); o resto é Python.

## Como rodar

- `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt` e `.venv\Scripts\python VideoDownloader.py`.
- No VS Code, `Ctrl+Shift+B` cria o `.venv` na primeira vez e abre o app; a task "Gerar .exe" compila o lançador.
- Mudanças em `app/` e `web/` valem na próxima abertura, sem recompilar nada.
- Testes: `python test_app.py`.

## Estrutura

```
VideoDownloader.py      entrada: checa se já está aberto e chama app/main.py
Video Downloader.exe    lançador de desenvolvimento, fora do git (compilado de tools/launcher.cs): abre com o .venv
requirements.txt
test_app.py             testes da lógica (sem janela nem internet)
app/                    Python
  config.py             caminhos e constantes
  instance.py           uma janela só (roda antes das bibliotecas pesadas: 2ª abertura instantânea)
  main.py               monta a janela e abre o app
  api.py                funções que a interface chama (window.pywebview.api.*) - só validam e delegam
  gui.py                janela principal: chamar o JS, servir as páginas, bandeja, progresso na barra de tarefas
  library.py            dados salvos (configurações, histórico, pendentes, posições) e estado compartilhado
  downloads.py          yt-dlp: opções, fila, um download do começo ao fim, prévia, busca, canais acompanhados
  media.py              ffmpeg: volume uniforme, reduzir tamanho, legendas, duração
  overlay.py            mini-player: fila, modo música, jogos (perfil, modo atravessar), atalhos globais
  streaming.py          assistir sem baixar (servidor local + ffmpeg juntando vídeo e áudio)
  integration.py        protocolo videodownloader:// (botão do navegador), links de outra abertura, atualizar o yt-dlp
  ytdlp.py              mantém o yt-dlp atual no .exe distribuído, que não tem pip
  selftest.py           --self-test: o .exe distribuído confere a si mesmo depois de montado
  win32.py              chamadas diretas ao Windows (ctypes)
web/                    interface
  index.html, js/app.js, css/app.css            janela principal
  overlay.html, js/overlay.js, css/overlay.css  mini-player
  js/i18n.js                                    textos em português e inglês (usado pelas três páginas)
  css/theme.css                                 cores e fonte compartilhadas
  fonts/                                        Chakra Petch (licença OFL em fonts/OFL.txt)
  img/icon.svg                                  ícone (barra de título, abas)
  bookmarklet.html                              aberta no navegador para criar o "botão do navegador"
assets/icon.ico, overlay.ico  ícones do app e do mini-player
browser-extension/      extensão: ícone do app na barra do navegador + clique direito
                        (Chrome/Edge carregam a pasta; LibreWolf/Firefox instalam o video-downloader-firefox.xpi)
licenses/               licença do ffmpeg, copiada para o .exe junto com as das bibliotecas
tools/
  build_exe.py          gera os arquivos da release em dist/ (PyInstaller, zip, instalador e SHA256)
  installer.iss         instalador (Inno Setup), chamado pelo build_exe.py
  launcher.cs           código do lançador (task "Gerar .exe" no VS Code)
  make_icon.py          gera o icon.ico, o overlay.ico e os ícones da extensão (precisa do Pillow)
  build_firefox_xpi.py  gera o .xpi da extensão para LibreWolf/Firefox (rode após mudar a extensão)
```

**Como as partes conversam:** o JS chama o Python por `window.pywebview.api.<função>()` (métodos de `app/api.py`,
devolvem Promise). O Python chama o JS por `gui.js("nomeDaFunção", ...)` (janela principal) e `overlay.js(...)`
(mini-player). Os nomes precisam bater nos dois lados.

## Onde ficam os dados

`C:\Users\<você>\.videodownloader\`: `settings.json`, `history.json`, `pending.json`, `positions.json`,
`archive-video.txt` / `archive-audio.txt` (já baixados), `ipc.port`, `webview/` (perfil do WebView2) e, no .exe distribuído,
`yt-dlp/` (versões novas). Para testar sem mexer neles, defina a
variável de ambiente `VIDEODOWNLOADER_DATA` com outra pasta.

## Decisões não óbvias (leia antes de mudar)

- **Dados fora do AppData.** O Python da Microsoft Store é um app "empacotado": o que ele grava no AppData vai
  para uma pasta privada que o ffmpeg (outro programa) não enxerga, e os downloads quebravam.
- **Pasta de trabalho por download.** Cada download trabalha numa pasta oculta `.vd-<id>` dentro do destino e só
  os arquivos prontos saem dela (`downloads.stage_dir`). Evita `.part` à vista e evita o yt-dlp "reaproveitar" e
  apagar um arquivo seu de mesmo nome (aconteceu: MP3 apagando um M4A).
- **Páginas servidas pelo WebView2** (`https://app.example/`, só a pasta `web/`) e cada unidade de disco mapeada em
  `https://<letra>.media.example/` (`gui.serve`). Pelo servidor `127.0.0.1` do pywebview os vídeos do disco não
  tocam, e mapeamentos feitos depois de a página abrir não valem.
- **ffmpeg do imageio-ffmpeg** exposto como `ffmpeg.exe` no PATH (hardlink). Ele não traz o `ffprobe`, então
  `media.py` troca a medição de duração do yt-dlp por `ffmpeg -i`.
- **deno** é o runtime JavaScript que o yt-dlp usa para o YouTube; sem ele faltam formatos.
- **Ícone na barra de tarefas** definido na própria janela (`win32.set_taskbar_identity`): o Windows ignora o ID
  do processo de apps empacotados. No .exe distribuído ela não é definida: o atalho fixado e a janela precisam ter a
  mesma identidade, senão viram dois ícones na barra.
- **Barra de título própria.** A janela não tem a moldura do Windows (`main.py: frameless`); a barra fica no
  `index.html`. Por isso o app mesmo arrasta, redimensiona (bordas `.rz`) e maximiza (`gui.toggle_maximize`, que
  respeita a barra de tarefas). O encaixe automático do Windows 11 (arrastar para a borda da tela) não existe aqui.
- **Overlay e jogos.** Funciona com jogos em *tela cheia sem bordas* ou em janela; em tela cheia *exclusiva*
  nenhuma janela fica por cima (limite do Windows). "Jogo" = janela em foco que ocupa o monitor inteiro.
- **Pausar = parar guardando.** O download para (o hook levanta `DownloadCancelled`), a pasta `.vd-<id>` fica com os
  `.part` e o job fica em `pending.json` com `"paused": true`; ao continuar, o yt-dlp retoma os `.part`. Só vale
  durante o download em si (depois dele o yt-dlp já gravou no archive e retomar viraria "Já baixado").
- **Linha de texto vira busca.** O JS manda `ytsearch1:<texto>` e o `run_job` troca pelo link do 1º resultado.
- **Salvar trecho sem recodificar** (`media.cut`): é instantâneo, mas o começo cai no quadro-chave anterior (até
  uns segundos antes do marcado). O GIF recodifica, então é exato.
- **Assistido** = parou a menos de 5 s do fim (`library.save_position`); fica no histórico (`watched`, `pos`, `dur`).

## O .exe distribuído

`python tools/build_exe.py <versão>` monta a pasta `Video Downloader` com o .exe, as bibliotecas, o ffmpeg e o deno, roda
`--self-test` nela e gera o zip, o instalador e o `SHA256SUMS.txt`. Quem publica é o GitHub, a cada tag `v*`
(`.github/workflows/release.yml`).

- **Pasta, não arquivo único.** Um .exe único se descompacta numa pasta temporária a cada abertura: demora e deixa dois
  processos do app abertos.
- **Poucos processos** (`main.py: WEBVIEW_ARGS`). O WebView2 abriria um processo para cada função (GPU, rede, áudio,
  uma página por janela). As opções juntam GPU, rede e áudio no processo principal dele e usam um só para as páginas:
  4 processos, com ou sem o mini-player, contra 7 e 9 antes (o quinto, o Crashpad, registra falhas do WebView2, não tem
  opção para desligar e é encerrado em `gui.end_crash_reporter`). São opções do Chromium, que ele pode ignorar no futuro: o
  app continua funcionando, só com mais processos.
- **Nada sobra depois de fechar** (`win32.children_die_with_me`). O app e tudo o que ele abre ficam num job do Windows
  que morre junto, mesmo se o app travar. Por isso pasta e navegador abrem pelo Explorer (`win32.open_outside`): dentro
  do job, fechariam com o app.
- **Abrir sem parecer travado.** O WebView2 leva cerca de meio segundo para ligar: enquanto isso a própria janela desenha
  um esqueleto (`gui.show_skeleton`, com medidas de `app.css`). A página já nasce com os dados (`window.BOOT`, em
  `gui.open_ui`), porque a ponte do pywebview só responde depois de tudo carregar, até as miniaturas da internet.
- **Fechar é imediato** (`main.run`). O perfil do WebView2 é fixo, em vez do temporário do pywebview, e o processo se
  encerra com `win32.end_me`. Sem isso ele vivia uns 5 s depois de a janela sumir, e abrir de novo nesse tempo não fazia
  nada. Quem abre nesse intervalo agora espera (`instance.focus_existing`).
- **yt-dlp sempre novo** (`ytdlp.py`). Ao abrir, baixa do PyPI a versão nova, confere o SHA256 e usa na próxima
  abertura. Se ela não funcionar com este .exe, volta para a que veio nele.

## Manutenção comum

- **Um site parou de baixar:** quase sempre é só atualizar o yt-dlp. O app tenta sozinho ao abrir; para forçar no `.venv`:
  `.venv\Scripts\pip install -U "yt-dlp[default]"`.
- **Nova dependência:** adicione no `requirements.txt`; o lançador instala sozinho na próxima abertura.
- **Trocar a fonte:** `--font` e os `@font-face` em `web/css/theme.css`.
- **Textos e idiomas:** todos em `web/js/i18n.js`. O Python não manda frases, manda chaves (`"msg.copied"` ou `["note.tooLong", {"mb": 10}]`) e a interface traduz; assim trocar o idioma retraduz até o histórico. Texto novo = chave nova nos dois blocos (`pt` e `en`).
- **Botão do navegador:** extensão em `browser-extension/` (instalação em "Carregar sem compactação"; instruções em
  `web/bookmarklet.html`, aberta pelo app) ou favorito `javascript:`. Os dois usam o protocolo `videodownloader://`.
- **Nova versão:** entrada no `CHANGELOG.md`, commit e tag `vX.Y.Z`. O GitHub deixa a release como rascunho.
- **Novo ícone:** `.venv\Scripts\pip install pillow`, `.venv\Scripts\python tools\make_icon.py`, depois a task
  "Gerar .exe".
