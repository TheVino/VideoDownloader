/* Traduções do app (português e inglês). Usado pelas três páginas: index.html, overlay.html, bookmarklet.html.

   - No HTML: data-i18n="chave" (texto), data-i18n-html (texto com marcação), data-i18n-title (dica),
     data-i18n-ph (placeholder), data-i18n-aria (só aria-label). applyI18n() preenche tudo.
   - No JS: t("chave", {variáveis}). Mensagens vindas do app chegam como "chave" ou ["chave", {variáveis}]
     e passam por tr(); um texto que não é chave (ex.: erro do yt-dlp, título de vídeo) aparece como veio.
   - Para adicionar um idioma: um bloco novo em STRINGS com as mesmas chaves (o que faltar cai no português). */

const STRINGS = {
  pt: {
    // janela e cabeçalho
    "tb.min": "Minimizar", "tb.max": "Maximizar", "tb.restore": "Restaurar", "tb.close": "Fechar",
    "app.tagline": "Cole ou arraste links, ou digite para buscar no YouTube.",
    "nav.follows": "Acompanhando", "nav.browser": "Botão do navegador", "nav.update": "Atualizações", "nav.language": "Idioma",
    // entrada e opções
    "clip.copied": "Link copiado", "btn.download": "Baixar", "btn.dismiss": "Dispensar", "btn.paste": "Colar",
    "links.placeholder": "https://...  (um link por linha) ou o nome de um vídeo", "links.aria": "Links ou busca",
    "quality.aria": "Qualidade", "quality.best": "Melhor", "quality.bestH": "Melhor ({h}p)",
    "opt.playlist": "Playlist inteira", "opt.subs": "Legendas (PT/EN)",
    "opt.sponsor": "Pular patrocínio", "opt.sponsorTip": "Corta patrocínio, vinhetas, pedidos de inscrição e trechos sem música (SponsorBlock)",
    "opt.chapters": "Dividir por capítulos", "opt.chaptersTip": "Um arquivo por capítulo, numa pasta com o nome do vídeo",
    "opt.normalize": "Volume uniforme", "opt.normalizeTip": "Todas as músicas no mesmo volume",
    "opt.watch": "Assistir no overlay ao terminar", "opt.watchTip": "Quando o download terminar, abre no mini-player (ou entra na fila dele)",
    "range.tip": "Opcional: baixa só esse pedaço do vídeo", "range.from": "Trecho de", "range.to": "até", "range.end": "fim",
    "range.startAria": "Início do trecho", "range.endAria": "Fim do trecho",
    "layout.label": "Subpasta", "layout.none": "Nenhuma", "layout.channel": "Por canal", "layout.playlist": "Por playlist",
    "dest.label": "Salvar em", "btn.change": "Alterar", "btn.openFolder": "Abrir pasta",
    // fila
    "search.placeholder": "Buscar nos downloads", "btn.clearDone": "Limpar concluídos",
    "empty": "Os downloads aparecem aqui.<br>Cole um link acima e clique em Baixar (ou Ctrl+Enter).",
    "row.play": "Reproduzir", "row.remove": "Remover",
    "verb.queued": "Na fila", "verb.downloading": "Baixando", "verb.fetching": "Buscando informações",
    "verb.finishing": "Finalizando", "verb.checkingNew": "Procurando vídeos novos", "verb.shrinking": "Reduzindo",
    "verb.normalizing": "Normalizando volume", "verb.done": "Concluído", "verb.fail": "Falhou", "verb.skipped": "Já baixado",
    "progress.item": "Vídeo {n} de {of}, ", "progress.at": "{pct} a {speed}",
    "stall": "Conexão parada há {s} s, aguardando…",
    "act.retry": "Tentar de novo", "act.force": "Baixar mesmo assim", "act.overlay": "Overlay", "act.copy": "Copiar",
    "act.reveal": "Mostrar na pasta", "act.shrink": "Reduzir", "act.shrinkTo": "Reduzir para", "act.cancel": "Cancelar",
    "act.pause": "Pausar", "act.resume": "Continuar", "act.first": "Baixar a seguir", "act.trash": "Apagar",
    "act.confirmTrash": "Mandar para a Lixeira", "verb.paused": "Pausado", "verb.cutting": "Cortando", "verb.gif": "Gerando GIF",
    "row.watched": "assistido", "trash.ask": "Mandar o arquivo para a Lixeira? Dá para recuperar de lá.",
    "seen.note": "Vídeos que você já assistiu ocupam {size}.", "seen.trash": "Mandar para a Lixeira",
    "seen.ask": "Mandar {n} vídeo(s) já assistido(s) ({size}) para a Lixeira? Dá para recuperar de lá.",
    "note.noResult": "Nada encontrado no YouTube para \"{query}\".", "note.ffmpegFailed": "O ffmpeg não conseguiu gerar o arquivo.",
    "preview.lines": "{n} buscas: cada linha baixa o primeiro resultado do YouTube. Para músicas, escolha MP3 acima.",
    "msg.snapshot": "Foto salva ao lado do vídeo e copiada: Ctrl+V cola no chat.", "msg.snapshotFailed": "Não deu para salvar a foto.",
    "msg.gifTooLong": "GIF de até 30 s (mais que isso fica pesado demais).",
    "player.snap": "Foto (S)", "player.snapTip": "Salva o quadro atual como imagem e copia",
    "player.markA": "Início (A)", "player.markB": "Fim (B)", "player.markTip": "Marca um trecho para repetir, salvar ou virar GIF",
    "player.loop": "Repetir (L)", "player.saveCut": "Salvar trecho", "player.saveCutTip": "Na hora e sem perder qualidade (o começo pode voltar uns segundos, até o quadro-chave)",
    "player.gif": "GIF", "player.gifTip": "Até 30 s, 480px", "player.clear": "Limpar",
    "player.markedA": "Início: {t}", "player.markedB": "Fim: {t}", "player.badRange": "O fim precisa ser depois do início",
    "player.needMarks": "Marque o início (A) e o fim (B) primeiro", "player.loopOn": "Repetindo o trecho", "player.loopOff": "Repetição desligada",
    "player.cutStarted": "Salvando: acompanhe na lista de downloads",
    // notas e mensagens (muitas vêm do app)
    "note.someSubs": "O YouTube recusou a legenda em alguns idiomas.", "note.noSubs": "Sem legendas: o YouTube recusou o download delas.",
    "note.newVideos": "{n} vídeo(s) novo(s)", "note.files": "{n} arquivo(s)",
    "note.split": "Dividido em {n} partes, na pasta \"{folder}\".",
    "note.alreadyDownloaded": "Você já baixou este vídeo antes.",
    "note.followFailed": "Não deu para verificar vídeos novos: {error}",
    "note.tooLong": "Longo demais para caber em {mb} MB com qualidade aceitável.",
    "note.reencodeFailed": "O ffmpeg não conseguiu recodificar o vídeo.",
    "note.normalizeFailed": "O ffmpeg não conseguiu normalizar o volume.",
    "note.parts": "Dividido em {n} partes.", "note.lowQuality": "Qualidade baixa (240p) para caber em {mb} MB.",
    "shrink.ask": "Não cabe inteiro em {mb} MB sem ficar ilegível. Dá para dividir em {n} vídeos de até {mb} MB cada (uns {min} min cada), na mesma pasta.",
    "act.split": "Dividir",
    "msg.notFound": "Arquivo não encontrado (foi movido ou apagado).",
    "msg.badTime": "Tempo inválido: {value}. Use segundos, 1:20 ou 1:02:03.",
    "msg.rangeOrder": "No trecho, o fim precisa ser depois do início.",
    "msg.copied": "Arquivo copiado. Cole (Ctrl+V) onde quiser enviar.",
    "msg.alreadySmall": "Esse arquivo já tem {size}, cabe em {mb} MB.",
    "msg.openFailed": "Não deu para abrir esse vídeo: {error}",
    "msg.ytdlpUpdated": "yt-dlp atualizado: a versão nova vale a partir do próximo uso.",
    "msg.engineStopped": "O motor de downloads parou. Tente de novo.",
    "msg.pasteFirst": "Cole pelo menos um link para baixar.",
    "msg.looksSearch": "Isso parece uma busca: escolha um resultado abaixo, ou cole um link.",
    "msg.dropLink": "Solte um link (do navegador, por exemplo).",
    "msg.pipUnavailable": "O Picture-in-Picture não está disponível agora. Use o Overlay.",
    // prévia e busca
    "preview.searching": "Buscando no YouTube…", "preview.loading": "Carregando prévia…",
    "preview.searchFailed": "A busca falhou. Tente de novo em instantes.",
    "preview.failed": "Não deu para carregar a prévia desse link (ele ainda pode funcionar ao baixar).",
    "preview.videos": "{n} vídeos", "preview.channelOrPlaylist": "Canal ou playlist",
    "preview.playlistHint": "Marque \"Playlist inteira\" para baixar tudo, ou acompanhe para pegar só os vídeos novos.",
    "preview.chapters": ", {n} capítulos", "results.none": "Nada encontrado.",
    "btn.follow": "Acompanhar", "btn.watchNow": "Assistir sem baixar", "btn.watchNowTip": "Toca no mini-player direto da internet, sem salvar o arquivo",
    "btn.watch": "Assistir", "btn.opening": "Abrindo…",
    "follow.marking": "Marcando os vídeos atuais…", "follow.following": "Acompanhando",
    "follow.already": "Você já acompanha \"{title}\".",
    "follow.ok": "Acompanhando \"{title}\". Os próximos vídeos serão baixados quando você abrir o app.",
    "follow.failed": "Não deu para acompanhar esse link.",
    // diálogos
    "follows.title": "Canais e playlists acompanhados",
    "follows.text": "Sempre que você abre o app, os vídeos novos deles são baixados sozinhos. Para acompanhar um, cole o link do canal ou da playlist e clique em Acompanhar na prévia.",
    "follows.none": "Nenhum por enquanto.", "follows.stop": "Parar de acompanhar",
    "update.title": "Atualizações do app", "update.check": "Verificar atualizações", "update.checking": "Verificando...",
    "update.none": "Versão {v}: é a mais recente.", "update.found": "A versão {new} está disponível. A sua é a {v}.",
    "update.failed": "Não foi possível verificar. Confira a internet e tente de novo.", "update.open": "Abrir página de download",
    "browser.title": "Botão do navegador",
    "browser.text1": "Um botão no navegador que, num vídeo, manda o link direto para o app: um clique e o download começa.",
    "browser.text2": "Dá para usar como extensão (com o ícone do app na barra do navegador e no clique direito) ou como favorito. As instruções abrem no seu navegador.",
    "browser.open": "Abrir instruções no navegador",
    // player
    "player.overlayTip": "Mini-player sempre por cima das outras janelas, inclusive jogos em tela cheia sem bordas",
    "player.pipTip": "Picture-in-Picture do próprio navegador",
    "player.keys": "<kbd>Espaço</kbd> pausa &nbsp; <kbd>←</kbd> <kbd>→</kbd> 5 s &nbsp; <kbd>↑</kbd> <kbd>↓</kbd> volume &nbsp; <kbd>[</kbd> <kbd>]</kbd> velocidade &nbsp; <kbd>F</kbd> tela cheia &nbsp; <kbd>M</kbd> mudo &nbsp; <kbd>S</kbd> foto &nbsp; <kbd>A</kbd> <kbd>B</kbd> trecho &nbsp; <kbd>L</kbd> repetir",
    "player.resume": "Continuando de {t}", "player.volume": "Volume {v}%", "player.muted": "Mudo",
    "player.unmuted": "Som ligado", "player.speed": "Velocidade {v}×",
    // overlay
    "ov.throughTip": "Modo atravessar: os cliques passam para o jogo (Ctrl+Alt+O)", "ov.throughAria": "Modo atravessar",
    "ov.help": "Atalhos e opções", "ov.corner": "Levar para o próximo canto", "ov.back": "Voltar ao app",
    "ov.prev": "Anterior (Ctrl+Alt+B)", "ov.next": "Próximo (Ctrl+Alt+N)", "ov.play": "Tocar ou pausar",
    "ov.position": "Posição", "ov.subs": "Legendas", "ov.sound": "Som", "ov.volume": "Volume",
    "ov.opacity": "Opacidade (Ctrl+Alt+↑ ↓)",
    "ov.auto": "Ligar o modo atravessar sozinho quando um jogo em tela cheia estiver em foco",
    "ov.k1": "pausar / continuar", "ov.k2": "voltar 10 s", "ov.k3": "avançar 10 s", "ov.k4": "mais opaco",
    "ov.k5": "mais transparente", "ov.k6": "modo atravessar (cliques vão para o jogo)", "ov.k7": "esconder / mostrar",
    "ov.k8": "próximo da fila", "ov.k9": "anterior da fila", "key.space": "Espaço",
    "ov.taken": "Atalho em uso por outro programa: {keys}",
    "ov.end": "Fim da fila", "ov.start": "Início da fila",
    "ov.sub": "Legenda: {label}", "ov.subsOff": "Legendas desligadas", "ov.opacityFlash": "Opacidade {p}%",
    "ov.throughOn": "Modo atravessar ligado: os cliques vão para o jogo. Ctrl+Alt+O desliga.",
    "ov.throughOff": "Modo atravessar desligado",
    "ov.queued": "Na fila: {title}", "ov.profile": "Perfil de {game}", "ov.game": "Jogo: {game}",
    "lang.por": "Português", "lang.eng": "Inglês", "lang.spa": "Espanhol", "lang.n": "Legenda {n}",
    // página de instruções do navegador
    "bm.title": "Video Downloader no navegador",
    "bm.lead": "Um clique num vídeo e o download começa no app. Escolha um dos dois jeitos.",
    "bm.ext": "Extensão", "bm.recommended": "recomendado",
    "bm.chrome": "Chrome e Edge", "bm.firefox": "LibreWolf e Firefox",
    "bm.extLead": "Fica com o ícone do app na barra do navegador e aparece no clique direito em links e vídeos.",
    "bm.c1": "Abra a página de extensões: digite <code>edge://extensions</code> (Edge) ou <code>chrome://extensions</code> (Chrome) na barra de endereço.",
    "bm.c2": "Ligue o <b>Modo de desenvolvedor</b>.",
    "bm.c3": "Clique em <b>Carregar sem compactação</b> e escolha esta pasta:",
    "bm.c4": "Fixe o ícone na barra: clique no ícone de quebra-cabeça (Extensões) e no alfinete ao lado de Video Downloader.",
    "bm.c5": "Num vídeo, clique no ícone. Na primeira vez o navegador pergunta se pode abrir o Video Downloader: marque para sempre permitir.",
    "bm.f1": "Digite <code>about:config</code> na <b>barra de endereço</b> (lá em cima, onde ficam os sites) e aceite o aviso. No campo de busca dessa página, procure <code>xpinstall.signatures.required</code> e deixe em <b>false</b> (clique no ícone ⇌ ao lado do valor). <span class=\"muted\">A extensão não passa pela loja da Mozilla, por isso esse passo; o LibreWolf permite.</span>",
    "bm.f2": "Volte à <b>barra de endereço</b> (não ao campo de busca do about:config) e digite <code>about:addons</code>. Na página de extensões, clique na engrenagem e em <b>Instalar extensão de arquivo...</b> e escolha este arquivo:",
    "bm.f3": "Confirme em <b>Adicionar</b>.",
    "bm.f4": "Fixe o ícone na barra: clique no ícone de quebra-cabeça (Extensões), na engrenagem ao lado de Video Downloader e em <b>Fixar na barra de ferramentas</b>.",
    "bm.f5": "Num vídeo, clique no ícone. Na primeira vez escolha abrir com o Video Downloader e marque para lembrar.",
    "bm.fav": "Favorito",
    "bm.favLead": "Não precisa instalar nada, mas o favorito fica com um ícone genérico (os navegadores não deixam favoritos desse tipo terem ícone).",
    "bm.b1": "Mostre a barra de favoritos, se ela estiver escondida: <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd>.",
    "bm.b2": "Arraste o botão abaixo até a barra de favoritos.",
    "bm.b3": "Num vídeo, clique nele (na primeira vez, permita abrir o Video Downloader).",
    "bm.button": "Baixar com Video Downloader", "bm.copyPath": "Copiar caminho", "bm.copyAddress": "Copiar endereço",
    "bm.copied": "Copiado!", "bm.dragHint": "Arraste o botão para a barra de favoritos (clicar aqui não faz nada).",
    "bm.noDrag": "Não conseguiu arrastar? Clique em \"Copiar endereço\", crie um favorito qualquer (<kbd>Ctrl</kbd>+<kbd>D</kbd>), edite-o e cole o endereço copiado no lugar do link.",
  },
  en: {
    "tb.min": "Minimize", "tb.max": "Maximize", "tb.restore": "Restore", "tb.close": "Close",
    "app.tagline": "Paste or drag links, or type to search YouTube.",
    "nav.follows": "Following", "nav.browser": "Browser button", "nav.update": "Updates", "nav.language": "Language",
    "clip.copied": "Copied link", "btn.download": "Download", "btn.dismiss": "Dismiss", "btn.paste": "Paste",
    "links.placeholder": "https://...  (one link per line) or a video name", "links.aria": "Links or search",
    "quality.aria": "Quality", "quality.best": "Best", "quality.bestH": "Best ({h}p)",
    "opt.playlist": "Whole playlist", "opt.subs": "Subtitles (PT/EN)",
    "opt.sponsor": "Skip sponsors", "opt.sponsorTip": "Cuts sponsor segments, intros, subscribe reminders and non-music parts (SponsorBlock)",
    "opt.chapters": "Split by chapters", "opt.chaptersTip": "One file per chapter, in a folder named after the video",
    "opt.normalize": "Even volume", "opt.normalizeTip": "All songs at the same loudness",
    "opt.watch": "Watch in overlay when done", "opt.watchTip": "When the download finishes, it opens in the mini-player (or joins its queue)",
    "range.tip": "Optional: download only this part of the video", "range.from": "Clip from", "range.to": "to", "range.end": "end",
    "range.startAria": "Clip start", "range.endAria": "Clip end",
    "layout.label": "Subfolder", "layout.none": "None", "layout.channel": "By channel", "layout.playlist": "By playlist",
    "dest.label": "Save to", "btn.change": "Change", "btn.openFolder": "Open folder",
    "search.placeholder": "Search downloads", "btn.clearDone": "Clear completed",
    "empty": "Your downloads show up here.<br>Paste a link above and click Download (or Ctrl+Enter).",
    "row.play": "Play", "row.remove": "Remove",
    "verb.queued": "Queued", "verb.downloading": "Downloading", "verb.fetching": "Fetching info",
    "verb.finishing": "Finishing", "verb.checkingNew": "Checking for new videos", "verb.shrinking": "Shrinking",
    "verb.normalizing": "Evening out volume", "verb.done": "Done", "verb.fail": "Failed", "verb.skipped": "Already downloaded",
    "progress.item": "Video {n} of {of}, ", "progress.at": "{pct} at {speed}",
    "stall": "Connection stalled for {s} s, waiting…",
    "act.retry": "Try again", "act.force": "Download anyway", "act.overlay": "Overlay", "act.copy": "Copy",
    "act.reveal": "Show in folder", "act.shrink": "Shrink", "act.shrinkTo": "Shrink to", "act.cancel": "Cancel",
    "act.pause": "Pause", "act.resume": "Resume", "act.first": "Download next", "act.trash": "Delete",
    "act.confirmTrash": "Move to Recycle Bin", "verb.paused": "Paused", "verb.cutting": "Cutting", "verb.gif": "Making GIF",
    "row.watched": "watched", "trash.ask": "Move the file to the Recycle Bin? You can restore it from there.",
    "seen.note": "Videos you've already watched take up {size}.", "seen.trash": "Move to Recycle Bin",
    "seen.ask": "Move {n} watched video(s) ({size}) to the Recycle Bin? You can restore them from there.",
    "note.noResult": "Nothing found on YouTube for \"{query}\".", "note.ffmpegFailed": "ffmpeg couldn't create the file.",
    "preview.lines": "{n} searches: each line downloads the first YouTube result. For songs, pick MP3 above.",
    "msg.snapshot": "Picture saved next to the video and copied: Ctrl+V pastes it in chat.", "msg.snapshotFailed": "Couldn't save the picture.",
    "msg.gifTooLong": "GIFs up to 30 s (longer gets too heavy).",
    "player.snap": "Picture (S)", "player.snapTip": "Saves the current frame as an image and copies it",
    "player.markA": "Start (A)", "player.markB": "End (B)", "player.markTip": "Marks a clip to loop, save or turn into a GIF",
    "player.loop": "Loop (L)", "player.saveCut": "Save clip", "player.saveCutTip": "Instant and lossless (the start may move back a few seconds, to the keyframe)",
    "player.gif": "GIF", "player.gifTip": "Up to 30 s, 480px", "player.clear": "Clear",
    "player.markedA": "Start: {t}", "player.markedB": "End: {t}", "player.badRange": "The end must come after the start",
    "player.needMarks": "Mark the start (A) and end (B) first", "player.loopOn": "Looping the clip", "player.loopOff": "Loop off",
    "player.cutStarted": "Saving: follow it in the downloads list",
    "note.someSubs": "YouTube refused the subtitles in some languages.", "note.noSubs": "No subtitles: YouTube refused to provide them.",
    "note.newVideos": "{n} new video(s)", "note.files": "{n} file(s)",
    "note.split": "Split into {n} parts, in the folder \"{folder}\".",
    "note.alreadyDownloaded": "You've already downloaded this video.",
    "note.followFailed": "Couldn't check for new videos: {error}",
    "note.tooLong": "Too long to fit in {mb} MB at acceptable quality.",
    "note.reencodeFailed": "ffmpeg couldn't re-encode the video.",
    "note.normalizeFailed": "ffmpeg couldn't even out the volume.",
    "note.parts": "Split into {n} parts.", "note.lowQuality": "Low quality (240p) to fit in {mb} MB.",
    "shrink.ask": "It won't fit in {mb} MB in one piece without becoming unwatchable. It can be split into {n} videos of up to {mb} MB each (about {min} min each), in the same folder.",
    "act.split": "Split",
    "msg.notFound": "File not found (it was moved or deleted).",
    "msg.badTime": "Invalid time: {value}. Use seconds, 1:20 or 1:02:03.",
    "msg.rangeOrder": "In the clip, the end must come after the start.",
    "msg.copied": "File copied. Paste it (Ctrl+V) wherever you want to send it.",
    "msg.alreadySmall": "This file is already {size}, it fits in {mb} MB.",
    "msg.openFailed": "Couldn't open this video: {error}",
    "msg.ytdlpUpdated": "yt-dlp updated: the new version is used from the next download on.",
    "msg.engineStopped": "The download engine stopped. Try again.",
    "msg.pasteFirst": "Paste at least one link to download.",
    "msg.looksSearch": "That looks like a search: pick a result below, or paste a link.",
    "msg.dropLink": "Drop a link (from the browser, for example).",
    "msg.pipUnavailable": "Picture-in-Picture isn't available right now. Use the Overlay.",
    "preview.searching": "Searching YouTube…", "preview.loading": "Loading preview…",
    "preview.searchFailed": "The search failed. Try again in a moment.",
    "preview.failed": "Couldn't load a preview of this link (it may still download fine).",
    "preview.videos": "{n} videos", "preview.channelOrPlaylist": "Channel or playlist",
    "preview.playlistHint": "Check \"Whole playlist\" to download everything, or follow it to get only new videos.",
    "preview.chapters": ", {n} chapters", "results.none": "Nothing found.",
    "btn.follow": "Follow", "btn.watchNow": "Watch without downloading", "btn.watchNowTip": "Plays in the mini-player straight from the internet, without saving the file",
    "btn.watch": "Watch", "btn.opening": "Opening…",
    "follow.marking": "Marking current videos…", "follow.following": "Following",
    "follow.already": "You already follow \"{title}\".",
    "follow.ok": "Following \"{title}\". New videos will be downloaded when you open the app.",
    "follow.failed": "Couldn't follow this link.",
    "follows.title": "Followed channels and playlists",
    "follows.text": "Every time you open the app, their new videos are downloaded automatically. To follow one, paste the channel or playlist link and click Follow in the preview.",
    "follows.none": "None yet.", "follows.stop": "Stop following",
    "update.title": "App updates", "update.check": "Check for updates", "update.checking": "Checking...",
    "update.none": "Version {v} is the latest.", "update.found": "Version {new} is available. Yours is {v}.",
    "update.failed": "Could not check. Look at the internet connection and try again.", "update.open": "Open the download page",
    "browser.title": "Browser button",
    "browser.text1": "A button in your browser that sends the video you're watching straight to the app: one click and the download starts.",
    "browser.text2": "Use it as an extension (with the app icon on the browser toolbar and in the right-click menu) or as a bookmark. The instructions open in your browser.",
    "browser.open": "Open instructions in the browser",
    "player.overlayTip": "Mini-player that stays on top of other windows, including borderless fullscreen games",
    "player.pipTip": "The browser's own Picture-in-Picture",
    "player.keys": "<kbd>Space</kbd> pause &nbsp; <kbd>←</kbd> <kbd>→</kbd> 5 s &nbsp; <kbd>↑</kbd> <kbd>↓</kbd> volume &nbsp; <kbd>[</kbd> <kbd>]</kbd> speed &nbsp; <kbd>F</kbd> fullscreen &nbsp; <kbd>M</kbd> mute &nbsp; <kbd>S</kbd> picture &nbsp; <kbd>A</kbd> <kbd>B</kbd> clip &nbsp; <kbd>L</kbd> loop",
    "player.resume": "Resuming from {t}", "player.volume": "Volume {v}%", "player.muted": "Muted",
    "player.unmuted": "Sound on", "player.speed": "Speed {v}×",
    "ov.throughTip": "Click-through mode: clicks go to the game (Ctrl+Alt+O)", "ov.throughAria": "Click-through mode",
    "ov.help": "Shortcuts and options", "ov.corner": "Move to the next corner", "ov.back": "Back to the app",
    "ov.prev": "Previous (Ctrl+Alt+B)", "ov.next": "Next (Ctrl+Alt+N)", "ov.play": "Play or pause",
    "ov.position": "Position", "ov.subs": "Subtitles", "ov.sound": "Sound", "ov.volume": "Volume",
    "ov.opacity": "Opacity (Ctrl+Alt+↑ ↓)",
    "ov.auto": "Turn on click-through automatically when a fullscreen game is focused",
    "ov.k1": "play / pause", "ov.k2": "back 10 s", "ov.k3": "forward 10 s", "ov.k4": "more opaque",
    "ov.k5": "more transparent", "ov.k6": "click-through (clicks go to the game)", "ov.k7": "hide / show",
    "ov.k8": "next in queue", "ov.k9": "previous in queue", "key.space": "Space",
    "ov.taken": "Shortcut used by another program: {keys}",
    "ov.end": "End of queue", "ov.start": "Start of queue",
    "ov.sub": "Subtitle: {label}", "ov.subsOff": "Subtitles off", "ov.opacityFlash": "Opacity {p}%",
    "ov.throughOn": "Click-through on: clicks go to the game. Ctrl+Alt+O turns it off.",
    "ov.throughOff": "Click-through off",
    "ov.queued": "Queued: {title}", "ov.profile": "{game} profile", "ov.game": "Game: {game}",
    "lang.por": "Portuguese", "lang.eng": "English", "lang.spa": "Spanish", "lang.n": "Subtitle {n}",
    "bm.title": "Video Downloader in your browser",
    "bm.lead": "One click on a video and the download starts in the app. Pick one of the two ways.",
    "bm.ext": "Extension", "bm.recommended": "recommended",
    "bm.chrome": "Chrome and Edge", "bm.firefox": "LibreWolf and Firefox",
    "bm.extLead": "Shows the app icon on the browser toolbar and in the right-click menu on links and videos.",
    "bm.c1": "Open the extensions page: type <code>edge://extensions</code> (Edge) or <code>chrome://extensions</code> (Chrome) in the address bar.",
    "bm.c2": "Turn on <b>Developer mode</b>.",
    "bm.c3": "Click <b>Load unpacked</b> and pick this folder:",
    "bm.c4": "Pin the icon to the toolbar: click the puzzle icon (Extensions) and the pin next to Video Downloader.",
    "bm.c5": "On a video, click the icon. The first time, the browser asks to open Video Downloader: allow it permanently.",
    "bm.f1": "Type <code>about:config</code> in the <b>address bar</b> (at the top, where websites go) and accept the warning. In that page's search field, find <code>xpinstall.signatures.required</code> and set it to <b>false</b> (click the ⇌ icon next to the value). <span class=\"muted\">The extension isn't distributed through Mozilla's store, hence this step; LibreWolf allows it.</span>",
    "bm.f2": "Go back to the <b>address bar</b> (not the about:config search field) and type <code>about:addons</code>. On the extensions page, click the gear and <b>Install Add-on From File...</b> and pick this file:",
    "bm.f3": "Confirm with <b>Add</b>.",
    "bm.f4": "Pin the icon to the toolbar: click the puzzle icon (Extensions), the gear next to Video Downloader and <b>Pin to Toolbar</b>.",
    "bm.f5": "On a video, click the icon. The first time, choose to open it with Video Downloader and check remember.",
    "bm.fav": "Bookmark",
    "bm.favLead": "Nothing to install, but the bookmark gets a generic icon (browsers don't let this kind of bookmark have an icon).",
    "bm.b1": "Show the bookmarks bar if it's hidden: <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd>.",
    "bm.b2": "Drag the button below to the bookmarks bar.",
    "bm.b3": "On a video, click it (the first time, allow it to open Video Downloader).",
    "bm.button": "Download with Video Downloader", "bm.copyPath": "Copy path", "bm.copyAddress": "Copy address",
    "bm.copied": "Copied!", "bm.dragHint": "Drag the button to the bookmarks bar (clicking it here does nothing).",
    "bm.noDrag": "Can't drag it? Click \"Copy address\", create any bookmark (<kbd>Ctrl</kbd>+<kbd>D</kbd>), edit it and paste the copied address in place of the link.",
  },
};

let LANG = "pt";
const LOCALE = { pt: "pt-BR", en: "en-US" };

function t(key, vars = {}) {
  const text = STRINGS[LANG][key] ?? STRINGS.pt[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? "");
}

/** Mensagem do app: "chave", ["chave", {variáveis}] ou um texto qualquer (aparece como veio). */
function tr(message) {
  if (Array.isArray(message)) {
    const vars = message[1] || {};
    return t(message[0], vars.bytes ? { ...vars, size: formatSize(vars.bytes) } : vars);
  }
  if (typeof message === "string" && message in STRINGS.pt) return t(message);
  return message ?? "";
}

/** Vários trechos de mensagem (ex.: as notas de um download) numa frase só. */
function trAll(messages) {
  if (!Array.isArray(messages) || (messages.length === 2 && typeof messages[1] === "object" && !Array.isArray(messages[1]))) {
    return tr(messages);
  }
  return messages.map(tr).filter(Boolean).join(" ");
}

function number(value, digits = 1) {
  return value.toLocaleString(LOCALE[LANG], { maximumFractionDigits: digits });
}

/** 21900000 -> "21,9 MB" (ou "21.9 MB" em inglês); acima de 1 GB em GB. */
function formatSize(bytes) {
  return bytes >= 1e9 ? `${number(bytes / 1e9)} GB` : `${number(bytes / 1e6)} MB`;
}

function applyI18n(root = document) {
  document.documentElement.lang = LOCALE[LANG];
  root.querySelectorAll("[data-i18n]").forEach((node) => (node.textContent = t(node.dataset.i18n)));
  root.querySelectorAll("[data-i18n-html]").forEach((node) => (node.innerHTML = t(node.dataset.i18nHtml)));  // só textos nossos
  root.querySelectorAll("[data-i18n-title]").forEach((node) => (node.title = t(node.dataset.i18nTitle)));
  root.querySelectorAll("[data-i18n-aria]").forEach((node) => (node.ariaLabel = t(node.dataset.i18nAria)));
  root.querySelectorAll("[data-i18n-ph]").forEach((node) => (node.placeholder = t(node.dataset.i18nPh)));
}

function setLanguage(lang) {
  LANG = STRINGS[lang] ? lang : "pt";
  applyI18n();
}
