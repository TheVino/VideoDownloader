/* Roda antes dos scripts de cada página. api().nome(...) nas páginas vira api::call("nome", [...]) no Rust. */
window.pywebview = {
  api: new Proxy({}, {
    get: (_, name) => (...args) => window.__TAURI_INTERNALS__.invoke("api", { name, args }),
  }),
};
addEventListener("DOMContentLoaded", () => {
  window.pywebview.api.page_ready();
  dispatchEvent(new Event("pywebviewready"));
});
/* É um app, não um site: sem menu de navegador (fora dos campos de texto), recarregar, imprimir ou zoom. */
addEventListener("contextmenu", (e) => { if (!e.target.closest("input, textarea")) e.preventDefault(); });
addEventListener("keydown", (e) => {
  if (e.key === "F5" || ((e.ctrlKey || e.metaKey) && ["r", "p", "+", "-", "=", "0"].includes(e.key.toLowerCase()))) e.preventDefault();
}, true);
