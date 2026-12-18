const token = document.getElementById("token");
const status = document.getElementById("status");
document.getElementById("save").onclick = async () => {
  if (!token.value.trim()) return;
  await chrome.storage.local.set({token: token.value.trim()});
  token.value = "";
  status.textContent = "CÃ³digo guardado. AbrÃ­ un chat de ChatGPT.";
};
document.getElementById("clear").onclick = async () => {
  await chrome.storage.local.remove("token");
  status.textContent = "Desconectado.";
};
chrome.storage.local.get("token").then(({token}) => {
  if (token) status.textContent = "CÃ³digo guardado.";
});
