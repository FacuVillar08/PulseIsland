chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !sender.url) return;
  const host = new URL(sender.url).hostname;
  const provider = host === "chatgpt.com" ? "chatgpt" : null;
  if (!provider) return;
  if (message.type !== "session") return;
  chrome.storage.local.get(["token"]).then(async (stored) => {
    const token = stored.token;
    if (!token) return reply({ok: false});
    try {
      const response = await fetch("http://127.0.0.1:47631/event", {
        method: "POST",
        headers: {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        body: JSON.stringify(message.session)
      });
      reply({ok: response.ok});
    } catch { reply({ok: false}); }
  });
  return true;
});
