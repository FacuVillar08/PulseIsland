(() => {
  let previous = "", currentId = "";
  function report() {
    const match = location.pathname.match(/\/c\/([0-9a-f-]{36})(?:\/|$)/i);
    if (!match) return;
    if (currentId !== match[1]) {
      currentId = match[1];
      previous = "";
    }
    const stop = document.querySelector('[data-testid="stop-button"], button[aria-label="Stop generating"], button[aria-label="Detener generaciÃ³n"], button[aria-label="Stop response"], button[aria-label="Stop"], button[aria-label="Detener"]');
    const users = document.querySelectorAll('[data-message-author-role="user"]');
    const prompt = users.length ? users[users.length - 1].innerText.trim().slice(0, 24000) : "";
    const state = stop ? "working" : previous === "working" ? "done" : previous === "done" ? "done" : "ready";
    const session = {id: match[1], state, prompt,
      viewed: document.visibilityState === "visible" && document.hasFocus()};
    chrome.runtime.sendMessage({type: "session", session}).catch(() => {});
    previous = state;
  }
  report();
  window.addEventListener("focus", report);
  document.addEventListener("visibilitychange", report);
  setInterval(report, 5000);
})();
