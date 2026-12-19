"use strict";

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const paths = {
  flask:"M8 3h8M9 3v7L3 19q-1 2 2 2h14q3 0 2-2l-6-9V3M7 14h10",
  book:"M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14",
  sliders:"M3 6h4m4 0h10M3 18h10m4 0h4M9 3v6M15 15v6M3 12h12m4 0h2M17 9v6",
  play:"M7 4.7Q7 3 8.6 4L20 11q1.5 1 0 2L8.6 20Q7 21 7 19.3Z",
  reset:"M3 4v6h6M3 10a9 9 0 1 1 .8 6",
  user:"M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2a6 6 0 0 1 6-5h4a6 6 0 0 1 6 5v2",
  unpaid:"M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21v-2a6 6 0 0 1 6-5h3q2 0 3 1m2-4h6",
  buyer:"M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21v-2a6 6 0 0 1 6-5h3q2 0 3 1m1-4 2 2 5-5",
  download:"M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 3v12m-5-5 5 5 5-5",
  export:"M14 3H4v18h16V11M12 12 21 3m-6 0h6v6",
  pulse:"M2 12h5l3-9 4 18 3-9h5",
  layers:"m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5",
  right:"m9 6 6 6-6 6",
  down:"m6 9 6 6 6-6",
  terminal:"M3 4h18v16H3Zm4 5 3 3-3 3m6 0h4",
  check:"m5 12 5 5 9-10",
  x:"M6 6l12 12M6 18 18 6",
  shield:"m12 2 8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5Z",
};
paths.denied = paths.shield + "M9 12h6";
paths.ok = paths.shield + "M8.5 12l2.5 2.5 4.5-5";
paths.error = paths.shield + "M12 7v5m0 3h.01";
function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}
$$("[data-icon]").forEach(el => el.outerHTML = icon(el.dataset.icon));

let assets = [], cases = [], trace = [], report, saved, filter = "all";
const clock = () => new Date().toLocaleTimeString("zh-CN", {hour12:false});
const fmt = size => size == null ? "—" : size < 1024 ? `${size} B` : `${(size/1024).toFixed(1)} KB`;
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function showDialog(title, content) {
  $("#dialogTitle").textContent = title;
  $("#dialogBody").replaceChildren(content);
  $("#dialog").showModal();
}
$("#guide").onclick = () => showDialog("实验指南", $("#instructions").content.cloneNode(true));
$("#examples").onclick = async () => {
  const content = document.createDocumentFragment();
  content.append(element("p", "这三份模拟响应均返回 403。检查器在内存中分析它们，只把判定发给浏览器。演示不改变下载权限或回归测试结果。"));
  try {
    const response = await fetch("/api/lab/examples", {redirect:"error",signal:AbortSignal.timeout(6000)});
    if (!response.ok) throw Error();
    for (const row of (await response.json()).examples) {
      const finding = row.passed ? "未检出" : row.errors.join("，");
      content.append(element("h3", row.name), element("p",row.explanation),
        element("pre", "HTTP " + row.actual + "  ·  " + finding));
    }
  } catch {
    content.append(element("p","无法载入演示，请检查本机服务。","errorText"));
  }
  showDialog("泄露演示",content);
};
$("#close").onclick = () => $("#dialog").close();
$("#trace").onclick = () => {
  const content = document.createDocumentFragment();
  for (const [index, row] of trace.entries()) {
    content.append(element("h3", `0${index + 1}　${row.action}`),
      element("pre", [
        `${row.method} ${row.path}`, `HTTP ${row.status}  ·  ${row.elapsed} ms`,
        `X-Request-Id: ${row.id}`, `Content-Type: ${row.type}`,
        `Cache-Control: ${row.cache}`, `响应体大小　${row.bytes} B`,
      ].join("\n")));
  }
  content.append(element("p", "仅显示本次模拟的请求。已省略 Cookie、签名参数和响应正文。"));
  showDialog("请求详情", content);
};

function download(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
$("#save").onclick = () => { if (saved) download(saved.blob, saved.name); };
$("#export").onclick = () => {
  if (report) download(new Blob([JSON.stringify(report, null, 2)], {type:"application/json"}), "gatelab-report.json");
};

function renderResources() {
  for (const [index, item] of assets.entries()) {
    const label = element("label");
    const input = element("input");
    Object.assign(input, {type:"radio", name:"asset", value:item.id, checked:index === 0});
    const card = element("span", null, "asset");
    const cover = element("img");
    cover.alt = "";
    cover.src = `/ui/${item.id}.svg`;
    const caption = element("span");
    caption.append(element("b",item.title), element("small",`${item.filename.split(".").pop().toUpperCase()}　·　${fmt(item.size)}`));
    card.append(cover, caption);
    label.append(input, card);
    $("#resources").append(label);
  }
}

const stepNames = ["身份认证", "购买权限", "签发链接", "文件交付"];
const labels = {ok:"通过", denied:"拦截", skip:"未执行", error:"异常", wait:"等待中",sample:"已发送"};
function verdict(kind, title, why, status, bytes, steps) {
  $("#verdict").dataset.kind = kind;
  $("#seal").innerHTML = icon(kind === "idle" ? "shield" : kind);
  $("#outcome").textContent = title;
  $("#why").textContent = why;
  $("#status").textContent = status ? `HTTP ${status}` : "";
  $("#size").textContent = fmt(bytes);
  $("#timestamp").textContent = kind === "idle" ? "" : clock();
  $("#steps").replaceChildren();
  stepNames.forEach((name, i) => {
    const [state, detail] = steps[i] ?? [kind === "idle" ? "wait" : "skip",
      ["JWT / Session","订单核验","Signed URL","私有存储"][i]];
    const li = element("li", null, state);
    const dot = element("span", null, "node");
    if (state === "skip" || state === "wait") dot.textContent = i + 1;
    else dot.innerHTML = icon(state === "sample" ? "download" : state === "ok" ? "check" : "x");
    li.append(dot, element("span",name,"stepLabel"), element("span",detail,"stepInfo"),
      element("span",labels[state],"stepStatus"));
    $("#steps").append(li);
  });
}

async function request(action, path, body, kind="json") {
  const url = new URL(path, location.origin);
  if (url.origin !== location.origin) throw Error("Origin");
  const method = kind === "file" ? "GET" : "POST";
  const start = performance.now();
  const response = await fetch(url, {
    method, redirect:"error", mode:"same-origin", signal:AbortSignal.timeout(6000),
    headers:method === "GET" ? {} : {"X-GateLab":"1","Content-Type":"application/json"},
    body:JSON.stringify(body),
  });
  const data = await response.blob();
  const h = key => response.headers.get(key);
  const record = {
    action, method, path:url.pathname, status:response.status, bytes:data.size,
    elapsed:Math.round(performance.now()-start), id:h("X-Request-Id"),
    type:h("Content-Type"), cache:h("Cache-Control"),
  };
  trace.push(record);
  if (record.cache !== "private, no-store") throw Error("Cache");
  if (kind === "sample" && h("X-GateLab-Source") !== "synthetic-sample") throw Error("Sample");
  if (kind !== "json" && response.ok) return {status:record.status, data};
  if (record.type !== "application/json" || h("Content-Disposition") || h("Location") || h("Content-Range")) throw Error("Body");
  const text = await data.text();
  const parsed = JSON.parse(text);
  if (!response.ok && text !== JSON.stringify({code:parsed.code}) + "\n") throw Error("Unexpected body");
  return {status:record.status, data:parsed};
}

function clearRequest() {
  saved = null;
  trace = [];
  const unpaid = $('[name="role"]:checked').value === "unpaid";
  $("#sample").hidden = $("#sampleHint").hidden = !unpaid;
  $("#simulate").className = unpaid ? "outline" : "primary";
  $("#save").hidden = true;
  $("#trace").disabled = true;
  verdict("idle","等待模拟","点击“发起下载请求”开始验证",null,null,[]);
}

async function simulate(sample=false) {
  clearRequest();
  const role = $('input[name="role"]:checked').value;
  const asset = assets.find(item => item.id === $('input[name="asset"]:checked').value);
  const controls = $$(".configuration button, .configuration fieldset");
  controls.forEach(el => el.disabled = true);
  const action = sample ? $("#sample span") : $("#simulate span");
  const label = action.textContent;
  action.textContent = "请求中…";
  const steps = [];
  try {
    const identity = await request("切换测试身份","/api/lab/identity",{role});
    if (identity.status !== 200 || identity.data.role !== role) throw Error("Session");
    const ticket = await request("申请下载链接",`/api/resources/${asset.id}/ticket`,{});
    const buyer = role === "buyer" && asset.id === "ridge";
    const expected = role === "guest" ? 401 : buyer ? 200 : 403;
    if (ticket.status !== expected) throw Error("Policy");
    if (ticket.status !== 200) {
      const guest = ticket.status === 401;
      const reason = guest ? "login_required" : "purchase_required";
      if (ticket.data.code !== reason || Object.keys(ticket.data).length !== 1) throw Error("Response");
      if (!guest) steps.push(["ok",role === "buyer" ? "已购买账号" : "未付费账号"]);
      steps.push(["denied", guest ? "未登录" : "无有效订单"]);
      if (sample && role === "unpaid") {
        steps.push(["skip","未签发链接"]);
        const demo = await request("生成公开合成样本", `/api/lab/samples/${asset.id}`, undefined, "sample");
        const mime = {ridge:"application/zip",tide:"text/csv"}[asset.id];
        if (demo.status !== 200 || demo.data.size !== asset.size || demo.data.type !== mime) throw Error("File");
        download(demo.data, asset.filename);
        steps.push(["sample","公开合成样本"]);
        verdict("ok","已发起样本下载","模拟泄露 · 普通签发仍返回 403",demo.status,demo.data.size,steps);
        return;
      }
      verdict("denied","下载已拦截",guest ? "请先登录再申请下载" : "当前账号尚未购买此资源",ticket.status,0,steps);
      return;
    }
    steps.push(["ok","已购买账号"],["ok","订单有效"]);
    if (!ticket.data.url.startsWith(`/delivery/${asset.id}?`)) throw Error("Link");
    steps.push(["ok","一次性链接 · 60 秒"]);
    const file = await request("领取文件",ticket.data.url,undefined,"file");
    if (file.status !== 200 || file.data.size !== asset.size || file.data.type !== "application/zip") throw Error("File");
    steps.push(["ok","完整接收"]);
    saved = {blob:file.data, name:asset.filename};
    $("#save").hidden = false;
    verdict("ok","下载已允许","文件已接收，可保存到本机",file.status,file.data.size,steps);
  } catch {
    steps.push(["error","未通过验证"]);
    verdict("error","请求异常","检查本地服务与请求详情",trace.at(-1)?.status,null,steps);
  } finally {
    controls.forEach(el => el.disabled = false);
    action.textContent = label;
    $("#trace").disabled = !trace.length;
  }
}
$(".configuration").onchange = clearRequest;
async function runManual(sample) {
  await simulate(sample);
  if (innerWidth <= 780) $(".decision").scrollIntoView({behavior:"smooth", block:"nearest"});
}
$("#simulate").onclick = () => runManual(false);
$("#sample").onclick = () => runManual(true);
$("#reset").onclick = () => {
  $('[value="unpaid"]').checked = true;
  $('[value="ridge"]').checked = true;
  simulate();
};

function renderCases() {
  const body = $("#cases");
  body.replaceChildren();
  $("#count").textContent = cases.length;
  for (const [idx,row] of cases.entries()) {
    const state = row.passed == null ? "pending" : row.passed ? "pass" : "fail";
    if (filter !== "all" && state !== filter) continue;
    const tr = element("tr", null, "case");
    const first = element("td");
    const button = element("button");
    button.setAttribute("aria-expanded","false");
    button.append(element("code", String(idx+1).padStart(2,"0")),row.name);
    first.append(button);
    const result = element("td");
    result.append(element("span", {pending:"待运行", pass:"通过", fail:"失败"}[state], `badge ${state}`));
    const caret = element("td");
    caret.innerHTML = icon("down");
    tr.append(first, element("td",row.category), element("td",row.expected),
      element("td",row.actual ?? "—"), element("td",fmt(row.fileBytes)), result, caret);
    const more = element("tr", null, "more");
    const detail = element("td",row.explanation);
    detail.colSpan = 7;
    const info = `${row.category}　·　预期 HTTP ${row.expected}　·　文件内容 ${fmt(row.fileBytes)}`;
    detail.append(element("div",info));
    if (row.errors?.length) detail.append(element("div",row.errors.join("，"),"errorText"));
    more.append(detail);
    more.hidden = true;
    tr.onclick = () => {
      more.hidden = !more.hidden;
      button.setAttribute("aria-expanded",String(!more.hidden));
      tr.classList.toggle("expanded",!more.hidden);
    };
    body.append(tr,more);
  }
  if (!body.children.length) {
    const empty = element("tr", null, "empty");
    const msg = element("td",report ? "没有符合筛选条件的测试" : "请先运行全部测试");
    msg.colSpan = 7;
    empty.append(msg);
    body.append(empty);
  }
}
function selectFilter(value) {
  filter = value;
  $$("[data-filter]").forEach(btn => btn.setAttribute("aria-pressed",String(value === btn.dataset.filter)));
  renderCases();
}
$$("[data-filter]").forEach(btn => btn.onclick = () => selectFilter(btn.dataset.filter));

$("#run").onclick = async () => {
  $("#run").disabled = $("#export").disabled = true;
  $("#run span").textContent = "测试中…";
  const summary = $("#summary");
  summary.hidden = false;
  summary.className = "";
  summary.textContent = "正在运行独立测试…";
  try {
    const response = await fetch("/api/lab/checks", {method:"POST", headers:{"X-GateLab":"1"}, redirect:"error",signal:AbortSignal.timeout(15000)});
    if (!response.ok) throw Error();
    report = await response.json();
    cases = report.cases;
    selectFilter("all");
    const failed = cases.length - report.passed;
    summary.classList.toggle("bad",failed > 0);
    summary.textContent = `${report.passed} / ${cases.length} 项通过　·　${failed} 项失败　·　用时 ${report.durationMs} ms　·　${clock()}`;
    $("#export").disabled = false;
  } catch {
    report = null;
    cases = cases.map(({name,expected,category,explanation}) => ({name,expected,category,explanation}));
    selectFilter("all");
    summary.className = "bad";
    summary.textContent = "测试未完成，请检查本地服务后重试。";
  } finally {
    $("#run").disabled = false;
    $("#run span").textContent = "运行全部测试";
    $("#tests").scrollIntoView({behavior:"smooth",block:"start"});
  }
};

async function init() {
  $("#origin").textContent = location.host;
  $("#reset").disabled = true;
  try {
    const [catalog, suite] = await Promise.all(["/api/catalog","/api/lab/checks"].map(async path => {
      const res = await fetch(path, {redirect:"error"});
      if (!res.ok) throw Error();
      return res.json();
    }));
    assets = catalog.items;
    cases = suite.cases;
    renderResources();
    renderCases();
    $("#run").disabled = false;
    await simulate();
  } catch {
    verdict("error","加载失败","请检查本地服务并刷新页面",null,null,[]);
  }
}
init();
