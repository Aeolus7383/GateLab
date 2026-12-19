"use strict";

const byId = id => document.getElementById(id);
const address = byId("address");
const defaultHelp = byId("help").textContent;
let direct = false;
let pending = null;

function notice(message = "", problem = false) {
  const node = byId("notice");
  node.hidden = !message;
  node.textContent = message;
  node.classList.toggle("problem", problem);
}

function reset() {
  pending?.abort();
  pending = null;
  notice();
  byId("files").replaceChildren();
  byId("results").hidden = true;
  byId("clear").hidden = !address.value;
  byId("submit").disabled = false;
  byId("submit").textContent = direct ? "打开下载链接" : "读取文件清单";
}

function mode(isDirect) {
  direct = isDirect;
  byId("catalog").setAttribute("aria-pressed", String(!direct));
  byId("direct").setAttribute("aria-pressed", String(direct));
  byId("help").textContent = direct
    ? "请粘贴原网站提供的 HTTPS 文件链接。浏览器将按网站的响应下载文件或打开登录、预览页面。"
    : defaultHelp;
  address.placeholder = direct ? "https://example.com/files/example.zip" : "https://example.com";
  reset();
  address.focus();
}

function parseAddress(value) {
  let raw = value.trim();
  if (!raw || /[\s\\]/.test(raw)) throw Error();
  if (!/^[a-z][a-z\d+.-]*:/i.test(raw)) raw = "https://" + raw;
  if (!/^https?:\/\/[^/]/i.test(raw)) throw Error();
  const url = new URL(raw);
  if (url.username || url.password || (url.protocol !== "https:" && url.origin !== location.origin)) {
    throw Error();
  }
  return url;
}

// The browser sends a single credential-free request for a site-published public index.
async function readIndex(origin, signal) {
  const response = await fetch(new URL("/gatelab-downloads.json", origin), {
    method:"GET", mode:"cors", credentials:"omit", referrerPolicy:"no-referrer",
    redirect:"error", cache:"no-store", signal,
  });
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      throw new Error("站点拒绝访问清单。请在原网站确认权限或使用站点提供的下载链接。");
    }
    throw new Error(`清单不可用（HTTP ${response.status}）。请检查站点配置，或切换到“文件直链”。`);
  }
  const maxBytes = 256 * 1024;
  const reader = response.body?.getReader();
  if (!reader) throw new Error("清单为空。");
  let length = 0;
  const chunks = [];
  for (;;) {
    const {value, done} = await reader.read();
    if (done) break;
    length += value.length;
    if (length > maxBytes) {
      await reader.cancel();
      throw new Error("清单超过 256 KB，请精简后重试。");
    }
    chunks.push(value);
  }
  try {
    const {files} = JSON.parse(await new Blob(chunks).text());
    if (!Array.isArray(files) || files.length > 500) throw Error();
    return files.map(({name, url}) => {
      if (typeof name !== "string" || !name.trim() || name.length > 150 ||
          typeof url !== "string" || !url || url.length > 2048 || /[\s\\]/.test(url)) throw Error();
      const target = new URL(url, origin);
      if (!/^https?:$/.test(target.protocol) || target.origin !== origin ||
          target.username || target.password || target.search || target.hash) throw Error();
      return {name:name.trim(), target};
    });
  } catch {
    throw new Error("清单格式有误。最多 500 项，每项需含名称和同站文件路径，不能附带凭证、查询参数或片段。");
  }
}

function downloadLink(url) {
  const link = document.createElement("a");
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = "下载";
  link.onclick = () => notice("已将请求交给原网站，请查看浏览器下载记录或新页面。");
  return link;
}

function render(origin, files) {
  byId("site").textContent = new URL(origin).host;
  byId("count").textContent = files.length;
  for (const {name, target} of files) {
    const row = document.createElement("li");
    row.className = "file";
    const text = document.createElement("span");
    const title = document.createElement("b");
    title.textContent = name;
    const path = document.createElement("small");
    path.textContent = target.pathname;
    text.append(title, path);
    row.append(text, downloadLink(target));
    byId("files").append(row);
  }
  byId("results").hidden = false;
  if (!files.length) notice("站点发布的清单中还没有文件。");
}

byId("entry").onsubmit = async event => {
  event.preventDefault();
  reset();
  let url;
  try {
    url = parseAddress(address.value);
  } catch {
    notice("请输入有效的 HTTPS 网址，网址中不能包含用户名或密码。", true);
    return;
  }
  if (direct) {
    downloadLink(url).click();
    address.value = "";
    byId("clear").hidden = true;
    return;
  }
  if (url.search || url.hash || !["/", "/gatelab-downloads.json"].includes(url.pathname)) {
    notice("请输入网站首页地址。如果粘贴的是文件下载地址，请切换到“文件直链”。", true);
    return;
  }
  const controller = new AbortController();
  pending = controller;
  const timer = setTimeout(() => controller.abort(), 10000);
  byId("submit").disabled = true;
  byId("submit").textContent = "读取中…";
  try {
    const files = await readIndex(url.origin, controller.signal);
    if (pending === controller) render(url.origin, files);
  } catch (error) {
    if (pending !== controller) return;
    const message = controller.signal.aborted ? "读取超时，请检查站点后重试。" :
      error instanceof TypeError ? "无法读取清单。请检查网址、跨域设置或改用“文件直链”。" : error.message;
    notice(message, true);
  } finally {
    clearTimeout(timer);
    if (pending === controller) {
      pending = null;
      byId("submit").disabled = false;
      byId("submit").textContent = "读取文件清单";
    }
  }
};

byId("direct").onclick = () => mode(true);
byId("catalog").onclick = () => mode(false);
byId("clear").onclick = () => { address.value = ""; reset(); address.focus(); };
byId("demo").onclick = () => {
  mode(false);
  address.value = location.origin;
  byId("entry").requestSubmit();
};
address.oninput = reset;
window.addEventListener("pagehide", () => { address.value = ""; reset(); });
