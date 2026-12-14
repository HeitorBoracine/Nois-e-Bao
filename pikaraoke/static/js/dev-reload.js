// Development launcher only: Ctrl+F5 restarts the whole server, then reloads this page
// once it answers again. Loaded by base.html only when PALCOLIVRE_DEV=1.
(function () {
  "use strict";

  var POLL_MS = 1000;
  var GIVE_UP_MS = 120000;

  var overlay = null;

  function showOverlay(text) {
    if (overlay) overlay.remove();
    var box = document.createElement("div");
    box.className = "is-flex is-justify-content-center is-align-items-center has-background-black";
    box.style.cssText = "position:fixed;inset:0;z-index:99999;opacity:.92";
    box.innerHTML = '<p class="is-size-4 has-text-white has-text-centered p-5"></p>';
    box.firstChild.textContent = text;
    box.addEventListener("click", function () { box.remove(); });
    document.body.appendChild(box);
    overlay = box;
  }

  // The server goes down first (connection refused), then comes back: reload on the return.
  function waitForServer() {
    var wentDown = false;
    var started = Date.now();
    var timer = setInterval(function () {
      fetch("/", { cache: "no-store" })
        .then(function () {
          if (wentDown) {
            clearInterval(timer);
            location.reload();
          }
        })
        .catch(function () {
          wentDown = true;
        });
      if (Date.now() - started > GIVE_UP_MS) clearInterval(timer);
    }, POLL_MS);
  }

  document.addEventListener("keydown", function (event) {
    if (event.key !== "F5" || !event.ctrlKey) return;
    event.preventDefault();
    showOverlay("Reiniciando o servidor...");
    fetch("/api/dev/restart", { method: "POST" })
      .then(function (response) {
        if (response.ok) return waitForServer();
        showOverlay("O servidor nao aceitou reiniciar (HTTP " + response.status + "). Feche e abra o .bat de novo. Clique para fechar este aviso.");
      })
      .catch(function () {
        showOverlay("Nao consegui falar com o servidor. Clique para fechar este aviso.");
      });
  });
})();
