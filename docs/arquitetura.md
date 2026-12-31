# Arquitetura

Notas para quem mexe no código (o [README](../README.md) apresenta o app). São três partes:

- **o app** (`src-tauri/`, Rust com [Tauri](https://tauri.app/)): janelas, fila, histórico, conversões, mini-player;
- **a interface** (`web/`, HTML/CSS/JS), desenhada pelo WebView2, que já vem no Windows;
- **o motor** (`engine/`, Python): só o que precisa do yt-dlp. Liga quando alguém pede algo e desliga depois de 60 s parado.

## Como rodar

- Precisa do [Rust](https://rustup.rs/) e do Python 3.13.
- No VS Code, `Ctrl+Shift+B` prepara o `.venv` e a pasta `bin/` (ffmpeg e deno) na primeira vez e abre o app.
- Na mão: `python -m venv .venv`, `.venv\Scripts\pip install -r engine\requirements.txt pyinstaller`,
  `.venv\Scripts\python tools\build.py --bin` e, dentro de `src-tauri`, `cargo run`.
- Mudanças em `engine/` valem na próxima vez que o motor ligar; em `src-tauri/`, rode de novo.
- Testes: `python test_app.py` (motor e interface; usa o Node) e `cargo test`, dentro de `src-tauri`.

## Estrutura

```
src-tauri/              o app
  Cargo.toml            a versão do app é a daqui
  src/main.rs           monta a janela e abre o app; opções do WebView2
  src/api.rs            funções que a interface chama - só validam e delegam
  src/bridge.js         a ponte do lado da página (window.pywebview.api, nome que ficou da 1.x)
  src/ui.rs             janela principal: chamar o JS, maximizar, progresso na barra de tarefas, notificações
  src/skeleton.rs       os contornos com brilho enquanto o WebView2 liga
  src/queue.rs          fila: três por vez, pausa, retomada, canais acompanhados
  src/store.rs          dados salvos (configurações, histórico, pendentes, posições)
  src/engine.rs         liga, desliga e conversa com o motor
  src/media.rs          ffmpeg: cortar, GIF, foto, reduzir tamanho, legendas, capítulos
  src/overlay.rs        mini-player: fila, modo música, jogos (perfil, modo atravessar), atalhos globais
  src/stream.rs         assistir sem baixar (servidor local + ffmpeg juntando vídeo e áudio)
  src/instance.rs       uma janela só, links de fora, protocolo videodownloader:// (botão do navegador)
  src/win.rs            chamadas diretas ao Windows
engine/                 o motor
  __main__.py           recebe os pedidos
  bridge.py             a conversa com o app (uma linha JSON por mensagem)
  downloads.py          yt-dlp: opções, um download do começo ao fim, prévia, busca, canais, endereços para assistir
  ffmpeg.py             duração e volume uniforme
  ytdlp.py              mantém o yt-dlp atual no programa distribuído, que não tem pip
  selftest.py           --self-test: o motor distribuído confere a si mesmo depois de montado
  requirements.txt
test_app.py             testes do motor e da interface (sem janela nem internet)
web/                    interface
  index.html, js/app.js, css/app.css            janela principal
  overlay.html, js/overlay.js, css/overlay.css  mini-player
  js/i18n.js                                    textos em português e inglês (usado pelas três páginas)
  css/theme.css                                 cores e fonte compartilhadas
  fonts/                                        Chakra Petch (licença OFL em fonts/OFL.txt)
  img/icon.svg                                  ícone (barra de título, abas)
  bookmarklet.html                              aberta no navegador para criar o "botão do navegador"
bin/                    ffmpeg.exe e deno.exe, fora do git (tools/build.py --bin)
assets/icon.ico         ícone do app
browser-extension/      extensão: ícone do app na barra do navegador + clique direito
                        (Chrome/Edge carregam a pasta; LibreWolf/Firefox instalam o video-downloader-firefox.xpi)
licenses/               licença do ffmpeg, copiada para o pacote junto com as das bibliotecas
tools/
  build.py              gera os arquivos da release em dist/ (app, motor, zip, instalador e SHA256)
  installer.iss         instalador (Inno Setup), chamado pelo build.py
  make_icon.py          gera os ícones do app e da extensão (precisa do Pillow)
  build_firefox_xpi.py  gera o .xpi da extensão para LibreWolf/Firefox (rode após mudar a extensão)
```

**Como as partes conversam:** o JS chama o app por `window.pywebview.api.<função>()` (os nomes de `api.rs`, devolvem
Promise). O app chama o JS por `ui::js("nomeDaFunção", ...)` (janela principal) e `overlay::js(...)` (mini-player). O
motor recebe pedidos pela entrada e responde pela saída; também pode chamar o JS, passando pelo app (`bridge.js`). Os
nomes precisam bater nos dois lados.

## Onde ficam os dados

`C:\Users\<você>\.videodownloader\`: `settings.json`, `history.json`, `pending.json`, `positions.json`,
`archive-video.txt` / `archive-audio.txt` (já baixados), `ipc.port`, `webview/` (perfil do WebView2) e, no .exe distribuído,
`yt-dlp/` (versões novas). Para testar sem mexer neles, defina a
variável de ambiente `VIDEODOWNLOADER_DATA` com outra pasta.

## Decisões não óbvias (leia antes de mudar)

- **Dados fora do AppData.** Vem da 1.x: o Python da Microsoft Store grava o AppData numa pasta privada que o ffmpeg não
  enxerga. A 2.0 lê os mesmos arquivos, no mesmo lugar.
- **Pasta de trabalho por download.** Cada download trabalha numa pasta oculta `.vd-<id>` dentro do destino e só
  os arquivos prontos saem dela (`downloads.stage_dir`). Evita `.part` à vista e evita o yt-dlp "reaproveitar" e
  apagar um arquivo seu de mesmo nome (aconteceu: MP3 apagando um M4A).
- **Vídeos do disco** tocam pelo protocolo de arquivos do Tauri (`overlay::media_url`).
- **ffmpeg do imageio-ffmpeg.** Ele não traz o `ffprobe`, então `engine/ffmpeg.py` troca a medição de duração do yt-dlp
  por `ffmpeg -i`.
- **deno** é o runtime JavaScript que o yt-dlp usa para o YouTube; sem ele faltam formatos. A prévia pula essa etapa (uns
  4 s): ela só libera os endereços para baixar, e os tamanhos aparecem sem ela (`downloads.preview`).
- **A entrada e a saída do motor são só da conversa** (`bridge.take_over`). Um ffmpeg que herdava a entrada ficava preso
  para sempre esperando nela.
- **App fechado durante uma conversão.** O yt-dlp já anotou o vídeo como baixado; ao retomar, o arquivo pronto na pasta de
  trabalho é aproveitado (`downloads.interrupted`), senão viraria "Já baixado" e se perderia.
- **Barra de título própria.** A janela não tem a moldura do Windows (`main.rs: decorations`); a barra fica no
  `index.html`. Por isso o app mesmo arrasta, redimensiona (bordas `.rz`) e maximiza (`ui::toggle_maximize`, que
  respeita a barra de tarefas). O encaixe automático do Windows 11 (arrastar para a borda da tela) não existe aqui.
- **Overlay e jogos.** Funciona com jogos em *tela cheia sem bordas* ou em janela; em tela cheia *exclusiva*
  nenhuma janela fica por cima (limite do Windows). "Jogo" = janela em foco que ocupa o monitor inteiro.
- **Pausar = parar guardando.** O download para (o hook levanta `DownloadCancelled`), a pasta `.vd-<id>` fica com os
  `.part` e o job fica em `pending.json` com `"paused": true`; ao continuar, o yt-dlp retoma os `.part`. Só vale
  durante o download em si (depois dele o yt-dlp já gravou no archive e retomar viraria "Já baixado").
- **Linha de texto vira busca.** O JS manda `ytsearch1:<texto>` e o `run_job` troca pelo link do 1º resultado.
- **Salvar trecho sem recodificar** (`media::cut`): é instantâneo, mas o começo cai no quadro-chave anterior (até
  uns segundos antes do marcado). O GIF recodifica, então é exato.
- **Assistido** = parou a menos de 5 s do fim (`store::save_position`); fica no histórico (`watched`, `pos`, `dur`).

## O programa distribuído

`python tools/build.py` compila o app, monta o motor com o PyInstaller, junta ffmpeg e deno, roda o `--self-test` do motor
e gera o zip, o instalador e o `SHA256SUMS.txt`. Quem publica é o GitHub, a cada tag `v*`
(`.github/workflows/release.yml`).

- **Nome e ícone em todos os processos.** O Gerenciador de Tarefas mostra o que está nos recursos de cada .exe: o motor
  recebe os nossos na montagem, e o ffmpeg e o deno depois (`build.brand`; o nome original fica nas propriedades do
  arquivo, e as licenças em `licenses/`). Isso tira a assinatura digital do deno. O WebView2 é da Microsoft e do
  Windows: não dá para trocar o nome dele, que aparece agrupado dentro do app.
- **Poucos processos** (`main.rs: WEBVIEW_ARGS`). O WebView2 abriria um processo para cada função (GPU, rede, áudio, uma
  página por janela). As opções juntam GPU, rede e áudio no processo principal dele e usam um só para as páginas: 4
  processos, com ou sem o mini-player, mais o motor enquanto trabalha. O Crashpad, que registra falhas do WebView2, não
  tem opção para desligar e é encerrado em `win::end_crash_reporter`. São opções do Chromium, que ele pode ignorar no
  futuro: o app continua funcionando, só com mais processos.
- **Nada sobra depois de fechar** (`win::children_die_with_me`). O app e tudo o que ele abre ficam num job do Windows que
  morre junto, mesmo se o app travar. Por isso pasta e navegador abrem pelo Explorer (`win::open_outside`): dentro do
  job, fechariam com o app. (Rodando com `cargo run`, o Python do `.venv` abre outro Python fora do job, e uma conversão
  do motor pode sobrar.)
- **Abrir sem parecer travado.** O WebView2 leva cerca de meio segundo para ligar: enquanto isso `skeleton.rs` desenha os
  contornos da interface. A página já nasce com os dados (`window.BOOT`).
- **Conversões em prioridade baixa:** usam o que sobra do processador.
- **yt-dlp sempre novo** (`ytdlp.py`). Depois do primeiro uso do motor em cada abertura do app, baixa do PyPI a versão nova,
  confere o SHA256 e usa na próxima vez que o motor ligar. Se ela não funcionar com este motor, volta para a que veio nele.
- **Atualização do app:** a janela "Atualizações" pergunta ao GitHub qual é a última release e abre a página dela. O app
  não baixa nem instala nada sozinho, e só pergunta quando você abre a janela.

## Manutenção comum

- **Um site parou de baixar:** quase sempre é só atualizar o yt-dlp. O app tenta sozinho; para forçar no `.venv`:
  `.venv\Scripts\pip install -U "yt-dlp[default]"`.
- **Nova dependência:** do motor, no `engine/requirements.txt`; do app, no `src-tauri/Cargo.toml`.
- **Trocar a fonte:** `--font` e os `@font-face` em `web/css/theme.css`.
- **Textos e idiomas:** todos em `web/js/i18n.js`. O app e o motor não mandam frases, mandam chaves (`"msg.copied"` ou `["note.tooLong", {"mb": 10}]`) e a interface traduz; assim trocar o idioma retraduz até o histórico. Texto novo = chave nova nos dois blocos (`pt` e `en`).
- **Botão do navegador:** extensão em `browser-extension/` (instalação em "Carregar sem compactação"; instruções em
  `web/bookmarklet.html`, aberta pelo app) ou favorito `javascript:`. Os dois usam o protocolo `videodownloader://`.
- **Nova versão:** versão no `src-tauri/Cargo.toml`, entrada no `CHANGELOG.md`, commit e tag `vX.Y.Z` (igual à do Cargo.toml). O GitHub deixa a release como rascunho.
- **Novo ícone:** `.venv\Scripts\pip install pillow` e `.venv\Scripts\python tools\make_icon.py`.
