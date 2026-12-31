// Extensão do Video Downloader (Chrome e Edge). Instalação: README.md da raiz, seção "Botão do navegador".
// Manda o link para o app pelo protocolo videodownloader:// (registrado no Windows pelo app, src-tauri/src/instance.rs).
// Na 1ª vez o navegador pergunta se pode abrir o Video Downloader: marque para sempre permitir.

const PROTOCOL = "videodownloader://add?url=";  // o mesmo de src-tauri/src/instance.rs (PROTOCOL)

// Abre o protocolo a partir da própria aba (mesmo truque do favorito): o navegador entrega o link ao app
// e a página continua onde estava.
function send(tab, url) {
  if (!url || !/^https?:/.test(url)) return;  // páginas internas do navegador (edge://, chrome://) não têm vídeo
  chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: (target) => { location.href = target; },
    args: [PROTOCOL + encodeURIComponent(url)],
  });
}

// botão na barra de ferramentas: o vídeo da aba atual
chrome.action.onClicked.addListener((tab) => send(tab, tab.url));

// clique direito: num link, o link; na página ou num vídeo, a página
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "link", title: "Baixar link com Video Downloader", contexts: ["link"] });
  chrome.contextMenus.create({ id: "page", title: "Baixar com Video Downloader", contexts: ["page", "video", "audio"] });
});
chrome.contextMenus.onClicked.addListener((info, tab) => send(tab, info.menuItemId === "link" ? info.linkUrl : info.pageUrl));
