import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// UNet 加载器（图库） — Modern dark-slate UI (canvas mini-card + full-screen gallery) for UNetGalleryLoader.
const NODE_CLASS = "UNetGalleryLoader";
const API = "/unet-gallery/api";
const STYLE_ID = "ugl-styles";
let lastOutputImage = null;
const nodeItemCache = new Map();

api.addEventListener("executed", function (e) {
  const imgs = e && e.detail && e.detail.output && e.detail.output.images;
  if (Array.isArray(imgs) && imgs.length) lastOutputImage = imgs[imgs.length - 1];
});

const SORT_LABELS = { "Highest Rated": "评分最高", "Most Downloaded": "下载最多", "Newest": "最新发布" };
const PERIOD_LABELS = { AllTime: "全部时间", Year: "今年", Month: "本月", Week: "本周", Day: "今天" };
const STATUS_LABELS = { queued: "排队中", downloading: "下载中", verifying: "校验中", completed: "已完成", failed: "失败", cancelled: "已取消" };

// Crisp inline SVG icon set (no broken emoji/tofu glyphs in any font or OS)
const ICONS = {
  grid: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
  layers: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>',
  compass: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
  download: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  dlMini: '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0l-4-4m4 4l4-4M4 19h16"/></svg>',
  likeMini: '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v11M15 5.88L14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88z"/></svg>',
  chatMini: '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  settings: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  folder: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>',
  all: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
  refresh: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',
  close: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
  trash: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>',
  check: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
  image: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>',
  search: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><line x1="20" y1="20" x2="16.2" y2="16.2"/></svg>',
  translate: '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 8l6 6"/><path d="M4 14l6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="M22 22l-5-10-5 10"/><path d="M14 18h6"/></svg>',
  hash: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="4" y1="9" x2="20" y2="9"/><line x1="4" y1="15" x2="20" y2="15"/><line x1="10" y1="3" x2="8" y2="21"/><line x1="16" y1="3" x2="14" y2="21"/></svg>',
  external: '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>'
};

function esc(v) {
  return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
  });
}
function normPath(s) { return String(s || "").replace(/\\/g, "/"); }
function fmtSize(b) {
  if (!b) return "-";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0; let n = b;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i >= 3 ? 2 : 1) + " " + u[i];
}
function fmtTime(s) {
  if (!s) return "-";
  const d = new Date(s * 1000);
  const p = function (x) { return String(x).padStart(2, "0"); };
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
}
function fmtDur(s) {
  if (!isFinite(s) || s <= 0) return "-";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0");
}
function fmtCount(n) {
  n = Number(n || 0);
  if (n >= 10000) return (n / 1000).toFixed(0) + "k";
  if (n >= 1000) return (n / 1000).toFixed(1) + "k";
  return String(n);
}
function fmtParams(n) {
  if (!n) return "-";
  if (n >= 1e9) return (n / 1e9).toFixed(2) + " B";
  return (n / 1e6).toFixed(1) + " M";
}
async function getJSON(path) {
  const r = await api.fetchApi(API + path);
  const d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.error || r.statusText);
  return d;
}
async function postJSON(path, body) {
  const r = await api.fetchApi(API + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.error || r.statusText);
  return d;
}
function previewSrc(item) {
  if (!item) return "";
  if (item.preview_url) return api.apiURL(item.preview_url);
  return item.remote_preview || "";
}
function civitaiUrlOf(item) {
  if (!item) return "";
  const u = item.civitai && item.civitai.url;
  if (u && /^https?:\/\//i.test(u)) return u;
  const ids = item.civitai_ids;
  if (ids && ids.model_id) {
    return "https://civitai.com/models/" + encodeURIComponent(ids.model_id) + (ids.version_id ? "?modelVersionId=" + encodeURIComponent(ids.version_id) : "");
  }
  return "";
}
function fileToDataURL(file) {
  return new Promise(function (resolve, reject) {
    const fr = new FileReader();
    fr.onload = function () { resolve(fr.result); };
    fr.onerror = reject;
    fr.readAsDataURL(file);
  });
}

function showToast(msg, kind) {
  injectStyles();
  let wrap = document.getElementById("ugl-toast-wrap");
  if (!wrap) { wrap = document.createElement("div"); wrap.id = "ugl-toast-wrap"; document.body.appendChild(wrap); }
  const el = document.createElement("div");
  el.className = "ugl-toast " + (kind || "info");
  el.textContent = msg;
  wrap.appendChild(el);
  requestAnimationFrame(function () { el.classList.add("show"); });
  setTimeout(function () {
    el.classList.remove("show");
    setTimeout(function () { el.remove(); }, 220);
  }, kind === "error" ? 3800 : 2400);
}

function injectStyles() {
  let s = document.getElementById(STYLE_ID);
  if (!s) { s = document.createElement("style"); s.id = STYLE_ID; document.head.appendChild(s); }
  s.textContent = [
    /* Unified operational UI: solid surfaces, existing blue, readable states */
    ".ugl-overlay,.ugl-confirm,.ugl-node-card,#ugl-toast-wrap{--ugl-bg:#0f1219;--ugl-panel:#151923;--ugl-surface:#1b202d;--ugl-surface-hi:#222838;--ugl-line:rgba(255,255,255,.10);--ugl-line-hi:#4f7cff;--ugl-text:#e8ecf4;--ugl-muted:#9aa6bb;--ugl-accent:#4f7cff;--ugl-accent-fill:#3f6ae8;--ugl-ok:#22c55e;--ugl-warn:#f59e0b;--ugl-err:#f43f5e;font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;box-sizing:border-box;color:var(--ugl-text)}",
    ".ugl-overlay *,.ugl-confirm *,.ugl-node-card *{box-sizing:border-box}",
    ".ugl-overlay button:focus-visible,.ugl-overlay input:focus-visible,.ugl-overlay select:focus-visible,.ugl-overlay a:focus-visible,.ugl-overlay summary:focus-visible,.ugl-confirm button:focus-visible,.ugl-node-card button:focus-visible,.ugl-node-card a:focus-visible{outline:2px solid #8eafff;outline-offset:2px}",

    /* Canvas node card */
    ".ugl-node-card{width:100%;display:flex;align-items:center;gap:10px;padding:8px 9px;border-radius:10px;background:var(--ugl-surface);border:1px solid var(--ugl-line);color:var(--ugl-text);overflow:hidden;min-height:70px;margin:2px 0}",
    ".ugl-node-card:hover{border-color:rgba(79,124,255,.55);background:var(--ugl-surface-hi)}",
    ".ugl-nc-thumb{position:relative;flex:0 0 46px;width:46px;height:54px;border-radius:8px;overflow:hidden;background:#0d1017;border:1px solid var(--ugl-line);display:flex;align-items:center;justify-content:center;color:rgba(154,166,187,.55);cursor:pointer}",
    ".ugl-nc-thumb img{width:100%;height:100%;object-fit:cover;object-position:center top;display:block}",
    ".ugl-nc-info{flex:1;min-width:0;display:flex;flex-direction:column;gap:4px}",
    ".ugl-nc-name{font-size:12px;font-weight:600;color:#eef2fa;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.25}",
    ".ugl-nc-meta{display:flex;align-items:center;gap:8px;flex-wrap:nowrap;overflow:hidden}",
    ".ugl-nc-pill{display:inline-flex;align-items:center;font-size:11px;line-height:1.2;color:var(--ugl-muted);white-space:nowrap;font-variant-numeric:tabular-nums}",
    ".ugl-nc-pill.accent{color:#b7c9ff}",
    ".ugl-nc-btn{flex:0 0 auto;display:inline-flex;align-items:center;gap:5px;padding:7px 11px;border-radius:8px;border:1px solid #3f6ae8;background:var(--ugl-accent-fill);color:#fff;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap}",
    ".ugl-nc-btn:hover{background:#355dcf}",
    ".ugl-nc-btn svg{flex:0 0 auto}",
    ".ugl-nc-civ{flex:0 0 auto;display:inline-flex;align-items:center;gap:3px;padding:6px 8px;border-radius:8px;border:1px solid rgba(79,124,255,.45);background:transparent;color:#b7c9ff;font-size:11px;font-weight:600;text-decoration:none;white-space:nowrap}",
    ".ugl-nc-civ:hover{background:rgba(79,124,255,.16);color:#fff}",

    /* Toast */
    "#ugl-toast-wrap{position:fixed;right:22px;bottom:22px;z-index:10100;display:flex;flex-direction:column;gap:8px;pointer-events:none}",
    ".ugl-toast{padding:10px 14px;border-radius:8px;font-size:13px;color:#edf1f8;background:#181d28;border:1px solid rgba(255,255,255,.14);box-shadow:0 8px 24px rgba(0,0,0,.35);opacity:0;transition:opacity .16s ease;max-width:420px;word-break:break-word}",
    ".ugl-toast.show{opacity:1}",
    ".ugl-toast.error{border-color:rgba(244,63,94,.55);color:#ffb4c0}",
    ".ugl-toast.ok{border-color:rgba(34,197,94,.5);color:#bbf7d0}",

    /* Scrollbars */
    ".ugl-overlay ::-webkit-scrollbar{width:8px;height:8px}",
    ".ugl-overlay ::-webkit-scrollbar-track{background:transparent}",
    ".ugl-overlay ::-webkit-scrollbar-thumb{background:rgba(255,255,255,.18);border-radius:8px}",
    ".ugl-overlay ::-webkit-scrollbar-thumb:hover{background:rgba(255,255,255,.28)}",

    /* Overlay */
    "@keyframes uglFadeIn{from{opacity:0}to{opacity:1}}",
    "@keyframes uglStripe{from{background-position:0 0}to{background-position:28px 0}}",
    ".ugl-overlay{position:fixed;inset:0;z-index:10050;background:rgba(6,8,13,.78);display:flex;align-items:stretch;justify-content:stretch;padding:16px;animation:uglFadeIn .15s ease}",
    ".ugl-panel{flex:1;display:grid;grid-template-rows:auto 1fr;background:var(--ugl-panel);color:var(--ugl-text);border:1px solid rgba(255,255,255,.12);border-radius:12px;overflow:hidden;box-shadow:0 16px 40px rgba(0,0,0,.45)}",

    /* Header */
    ".ugl-head{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:10px 14px;background:var(--ugl-bg);border-bottom:1px solid var(--ugl-line)}",
    ".ugl-brand{display:flex;align-items:center;gap:8px;margin-right:4px;white-space:nowrap}",
    ".ugl-logo{width:28px;height:28px;border-radius:8px;background:var(--ugl-accent-fill);display:flex;align-items:center;justify-content:center;color:#fff}",
    ".ugl-title{font-weight:650;font-size:14px;color:#f3f6fc}",
    ".ugl-tabs{display:flex;gap:2px;background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:8px;padding:3px}",
    ".ugl-tabs button{display:inline-flex;align-items:center;gap:5px;background:none;border:0;color:var(--ugl-muted);padding:5px 10px;border-radius:6px;cursor:pointer;font-size:12.5px;font-weight:500;white-space:nowrap}",
    ".ugl-tabs button:hover{color:#e8ecf4;background:rgba(255,255,255,.05)}",
    ".ugl-tabs button.on{background:var(--ugl-accent-fill);color:#fff;font-weight:600}",
    ".ugl-count{margin-left:2px;color:#fbbf24;font-size:11px;font-weight:700;font-variant-numeric:tabular-nums}",
    ".ugl-search-wrap{position:relative;flex:1;min-width:180px;display:flex;align-items:center}",
    ".ugl-search-wrap svg{position:absolute;left:10px;color:var(--ugl-muted);pointer-events:none}",
    ".ugl-head input,.ugl-head select,.ugl-left select,.ugl-detail select,.ugl-page input,.ugl-page select{background:var(--ugl-surface);color:var(--ugl-text);border:1px solid var(--ugl-line);border-radius:8px;padding:7px 10px;font-size:12.5px;outline:none}",
    ".ugl-head input{width:100%;padding-left:31px}",
    ".ugl-head input:focus,.ugl-head select:focus,.ugl-left select:focus,.ugl-detail select:focus,.ugl-page input:focus,.ugl-page select:focus{border-color:var(--ugl-line-hi);background:var(--ugl-surface-hi)}",
    ".ugl-head input::placeholder,.ugl-page input::placeholder{color:#9aa6bb}",
    ".ugl-btn{display:inline-flex;align-items:center;justify-content:center;gap:5px;background:var(--ugl-surface);color:var(--ugl-text);border:1px solid var(--ugl-line);border-radius:8px;padding:6px 12px;font-size:12.5px;font-weight:500;cursor:pointer;white-space:nowrap}",
    ".ugl-btn:hover{background:var(--ugl-surface-hi);border-color:rgba(255,255,255,.2)}",
    ".ugl-btn.icon{padding:6px 8px}",
    ".ugl-btn.primary{background:var(--ugl-accent-fill);border-color:#3f6ae8;color:#fff;font-weight:600}",
    ".ugl-btn.primary:hover{background:#355dcf;border-color:#355dcf}",
    ".ugl-btn.danger{border-color:rgba(244,63,94,.42);color:#ff94a7;background:rgba(244,63,94,.08)}",
    ".ugl-btn.danger:hover{background:rgba(244,63,94,.16);border-color:rgba(244,63,94,.62)}",
    ".ugl-btn.danger.solid{background:#be123c;border-color:#be123c;color:#fff;font-weight:600}",
    ".ugl-btn:disabled{opacity:.45;cursor:default}",
    ".ugl-close{color:var(--ugl-muted)}",
    ".ugl-close:hover{color:#fff;background:rgba(244,63,94,.18);border-color:rgba(244,63,94,.45)}",

    /* Confirm */
    ".ugl-confirm{position:fixed;inset:0;z-index:10080;background:rgba(6,8,13,.72);display:flex;align-items:center;justify-content:center;color:var(--ugl-text)}",
    ".ugl-confirm-box{background:var(--ugl-panel);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:20px 22px;min-width:380px;max-width:540px;box-shadow:0 16px 40px rgba(0,0,0,.45);display:flex;flex-direction:column;gap:10px}",
    ".ugl-confirm-box h3{margin:0;font-size:15px;color:#f5f7fc}",
    ".ugl-confirm-box .fn{font-weight:600;word-break:break-all;background:rgba(255,255,255,.04);padding:8px 10px;border-radius:8px;border:1px solid var(--ugl-line);font-family:ui-monospace,Consolas,monospace;font-size:12px}",
    ".ugl-confirm-box .note{font-size:12px;color:var(--ugl-muted);line-height:1.5}",
    ".ugl-confirm-box .row{display:flex;justify-content:flex-end;gap:8px;margin-top:8px}",

    /* Layout */
    ".ugl-body{display:grid;grid-template-columns:228px 1fr 420px;min-height:0}",
    ".ugl-body.single{grid-template-columns:1fr}",

    /* Sidebar */
    ".ugl-left{overflow:auto;border-right:1px solid var(--ugl-line);padding:12px 10px;background:var(--ugl-bg)}",
    ".ugl-left select{width:100%;margin:2px 0 8px}",
    ".ugl-folder{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;margin-bottom:2px;border-radius:8px;cursor:pointer;font-size:12.5px;color:#c2cce0;white-space:nowrap;overflow:hidden}",
    ".ugl-folder .ugl-flabel{display:inline-flex;align-items:center;gap:7px;min-width:0;overflow:hidden;text-overflow:ellipsis}",
    ".ugl-folder .ugl-flabel svg{flex:0 0 auto;opacity:.75}",
    ".ugl-folder:hover{background:rgba(255,255,255,.05);color:#f0f4fb}",
    ".ugl-folder.active{background:rgba(79,124,255,.18);color:#fff;font-weight:600}",
    ".ugl-folder.active svg{opacity:1;color:#b7c9ff}",
    ".ugl-folder .n{flex:0 0 auto;color:var(--ugl-muted);font-size:11px;font-variant-numeric:tabular-nums}",
    ".ugl-folder.active .n{color:#dbe6ff}",
    ".ugl-fsec{font-size:12px;font-weight:600;color:var(--ugl-muted);margin:14px 6px 6px}",
    ".ugl-check{display:flex;gap:7px;align-items:center;font-size:12.5px;color:#c2cce0;padding:5px 6px;border-radius:8px;cursor:pointer}",
    ".ugl-check:hover{background:rgba(255,255,255,.04)}",
    ".ugl-check input{accent-color:#4f7cff}",

    /* Grid */
    ".ugl-grid{overflow:auto;padding:16px;display:grid;grid-template-columns:repeat(auto-fill,196px);grid-auto-rows:max-content;gap:12px;align-content:start;justify-content:start;align-items:start;background:var(--ugl-panel)}",
    ".ugl-card{position:relative;border:1px solid var(--ugl-line);border-radius:10px;overflow:hidden;cursor:pointer;background:var(--ugl-surface);display:flex;flex-direction:column;align-self:start;width:196px;min-width:0;min-height:max-content;height:auto;flex-shrink:0}",
    ".ugl-card:hover{border-color:rgba(79,124,255,.55);background:var(--ugl-surface-hi)}",
    ".ugl-card.sel{border-color:#4f7cff;background:#1c2436}",
    ".ugl-thumb{position:relative;box-sizing:border-box;width:100%;aspect-ratio:3/4;flex:0 0 auto;background:#10141c;overflow:hidden;display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr)}",
    ".ugl-thumb::before{content:\"\";grid-area:1/1;display:block;width:100%;padding-top:133.3333%;pointer-events:none}",
    ".ugl-thumb img,.ugl-thumb video{grid-area:1/1;width:100%;height:100%;min-width:0;min-height:0;object-fit:cover;object-position:center top;display:block;align-self:stretch;justify-self:stretch}",
    ".ugl-blur{filter:blur(18px)}",
    ".ugl-ph{grid-area:1/1;display:flex;align-items:center;justify-content:center;font-size:32px;font-weight:700;color:rgba(154,166,187,.28);user-select:none}",
    ".ugl-badges{position:absolute;left:7px;top:7px;right:7px;display:flex;gap:4px;flex-wrap:wrap;z-index:2}",
    ".ugl-badge{background:rgba(10,12,18,.88);color:#eef2fa;border:1px solid rgba(255,255,255,.14);border-radius:6px;padding:2px 6px;font-size:10.5px;font-weight:600}",
    ".ugl-badge.cur{background:var(--ugl-accent-fill);border-color:#3f6ae8;color:#fff}",
    ".ugl-badge.ok{background:#166534;border-color:#166534;color:#fff}",
    ".ugl-badge-link{margin-left:auto;display:inline-flex;align-items:center;gap:3px;background:rgba(10,12,18,.88);color:#c5d6ff;border:1px solid rgba(79,124,255,.45);border-radius:6px;padding:2px 6px;font-size:10px;font-weight:600;text-decoration:none}",
    ".ugl-badge-link:hover{background:var(--ugl-accent-fill);border-color:#3f6ae8;color:#fff}",
    ".ugl-civ-btn{background:transparent;border-color:rgba(79,124,255,.45);color:#c5d6ff;text-decoration:none}",
    ".ugl-civ-btn:hover{background:rgba(79,124,255,.16);border-color:#4f7cff;color:#fff}",
    ".ugl-batch-bar{grid-column:1/-1;display:flex;flex-direction:column;gap:7px;padding:11px 14px;border-radius:10px;background:rgba(79,124,255,.08);border:1px solid rgba(79,124,255,.32);margin-bottom:2px}",
    ".ugl-batch-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:12.5px;color:#e6edfb}",
    ".ugl-batch-top .ugl-batch-stat{color:#b7c4dc;font-size:12px;font-variant-numeric:tabular-nums}",
    ".ugl-card-hint{position:absolute;left:0;right:0;bottom:0;padding:16px 8px 6px;background:rgba(8,10,15,.78);color:#fff;font-size:11px;text-align:center;opacity:0;pointer-events:none;z-index:2}",
    ".ugl-card:hover .ugl-card-hint,.ugl-card:focus-within .ugl-card-hint{opacity:1}",
    ".ugl-cname{padding:8px 10px 2px;font-size:12.5px;font-weight:600;color:#eef2fa;line-height:1.3;height:1.3em;box-sizing:content-box;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;flex:0 0 auto}",
    ".ugl-cmeta{padding:0 10px 9px;font-size:11px;line-height:1.35;min-height:1.35em;color:var(--ugl-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:0 0 auto;margin-top:auto;display:flex;align-items:center;gap:8px;font-variant-numeric:tabular-nums}",
    ".ugl-cmeta span{min-width:0;overflow:hidden;text-overflow:ellipsis}",
    ".ugl-stat{display:inline-flex;align-items:center;gap:2px}",

    /* Detail */
    ".ugl-detail{overflow:auto;border-left:1px solid var(--ugl-line);padding:14px;display:flex;flex-direction:column;gap:12px;background:var(--ugl-bg)}",
    ".ugl-detail select{width:100%}",
    ".ugl-dprev{position:relative;border-radius:10px;overflow:hidden;background:#10141c;min-height:210px;display:flex;align-items:center;justify-content:center;border:1px solid var(--ugl-line)}",
    ".ugl-dprev.drag{border:2px dashed #4f7cff}",
    ".ugl-dprev img{width:100%;max-height:42vh;object-fit:contain;display:block}",
    ".ugl-dprev .hint{position:absolute;bottom:0;left:0;right:0;padding:8px;background:rgba(8,10,15,.78);text-align:center;font-size:11px;color:#d5deee}",
    ".ugl-thumbs{display:flex;gap:6px;overflow-x:auto;padding-bottom:2px}",
    ".ugl-thumbs img{width:50px;height:66px;object-fit:cover;border-radius:6px;cursor:pointer;opacity:.62;border:2px solid transparent}",
    ".ugl-thumbs img:hover{opacity:.9}",
    ".ugl-thumbs img.on{opacity:1;border-color:#4f7cff}",
    ".ugl-dname{font-weight:650;font-size:15px;line-height:1.35;color:#f5f7fc;word-break:break-word}",
    ".ugl-actions{display:flex;flex-wrap:wrap;gap:7px}",
    ".ugl-kv{display:grid;grid-template-columns:88px 1fr;gap:0;font-size:12px;background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:8px;overflow:hidden}",
    ".ugl-kv .k,.ugl-kv .v{padding:7px 10px;border-bottom:1px solid rgba(255,255,255,.06)}",
    ".ugl-kv .k{color:var(--ugl-muted);background:rgba(0,0,0,.18)}",
    ".ugl-kv .v{color:#e2e8f4;word-break:break-word;font-variant-numeric:tabular-nums}",
    ".ugl-kv>:nth-last-child(-n+2){border-bottom:0}",
    ".ugl-sec{font-weight:650;font-size:13px;color:#e7edf8;margin-top:2px;padding-top:10px;border-top:1px solid var(--ugl-line)}",
    ".ugl-status{font-size:12px;color:var(--ugl-muted);line-height:1.5;word-break:break-word}",
    ".ugl-status-ok{display:inline-flex;align-items:center;gap:5px;color:#4ade80;font-size:12px}",
    ".ugl-warn{font-size:12px;color:#fbbf24;background:rgba(245,158,11,.09);border:1px solid rgba(245,158,11,.28);border-radius:8px;padding:7px 10px;line-height:1.45}",
    ".ugl-err{font-size:12px;color:#fda4af;background:rgba(244,63,94,.09);border:1px solid rgba(244,63,94,.28);border-radius:8px;padding:7px 10px;word-break:break-word}",
    ".ugl-bar{height:6px;border-radius:4px;background:rgba(255,255,255,.08);overflow:hidden}",
    ".ugl-bar>div{height:100%;background:#3f6ae8;width:0}",
    ".ugl-bar.anim>div{background:repeating-linear-gradient(-45deg,#3f6ae8 0 10px,#5b82f0 10px 20px);background-size:28px 28px;animation:uglStripe 1s linear infinite}",
    ".ugl-empty{color:var(--ugl-muted);padding:48px 20px;text-align:center;grid-column:1/-1;font-size:13px}",
    ".ugl-more{grid-column:1/-1;display:flex;justify-content:center;padding:8px}",
    ".ugl-words{display:flex;flex-wrap:wrap;gap:5px}",
    ".ugl-words span{background:rgba(79,124,255,.12);border:1px solid rgba(79,124,255,.28);color:#d5e2ff;border-radius:6px;padding:2px 8px;font-size:11.5px;cursor:pointer}",
    ".ugl-words span:hover{background:rgba(79,124,255,.24);color:#fff}",
    ".ugl-file{display:grid;grid-template-columns:auto 1fr;gap:3px 9px;align-items:start;padding:8px 10px;background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:8px;font-size:12px;cursor:pointer}",
    ".ugl-file:hover:not(.off){border-color:rgba(79,124,255,.5);background:var(--ugl-surface-hi)}",
    ".ugl-file input{accent-color:#4f7cff;margin-top:2px}",
    ".ugl-file.off{opacity:.45;cursor:default}",
    ".ugl-file .fn{word-break:break-all;font-weight:600;color:#eef2fa}",
    ".ugl-file .fm{grid-column:2;color:var(--ugl-muted);font-size:11px}",

    /* Pages */
    ".ugl-page{overflow:auto;padding:20px 24px;display:flex;flex-direction:column;gap:12px;background:var(--ugl-panel)}",
    ".ugl-job{background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:10px;padding:14px 16px;display:flex;flex-direction:column;gap:8px}",
    ".ugl-job.failed{border-color:rgba(244,63,94,.45)}",
    ".ugl-job.completed{border-color:rgba(34,197,94,.4)}",
    ".ugl-job-top{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:13px}",
    ".ugl-set{max-width:740px;display:flex;flex-direction:column;gap:14px}",
    ".ugl-set-card{background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:10px;padding:16px 18px;display:flex;flex-direction:column;gap:12px}",
    ".ugl-set h3{margin:0;font-size:14px;color:#f3f6fc}",
    ".ugl-set .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}",
    ".ugl-field{display:flex;flex-direction:column;gap:4px;width:100%}",
    ".ugl-field label{font-size:12px;color:var(--ugl-muted)}",
    ".ugl-set input[type=password],.ugl-set input[type=text]{flex:1;min-width:220px;width:100%}",
    ".ugl-set select{min-width:220px}",
    ".ugl-detail a,.ugl-page a{color:#9bb8ff;text-decoration:none}",
    ".ugl-detail a:hover,.ugl-page a:hover{text-decoration:underline}",
    ".ugl-secrow{display:flex;justify-content:space-between;align-items:center;gap:8px}",
    ".ugl-secrow select{width:auto;min-width:148px;flex:0 0 auto}",
    ".ugl-mini{padding:3px 9px;font-size:11px;border-radius:6px}",
    ".ugl-desc{background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:8px;padding:8px 11px}",
    ".ugl-desc summary{cursor:pointer;font-weight:600;font-size:12.5px;color:#e3e9f5}",
    ".ugl-desc-body{font-size:12.5px;line-height:1.6;margin-top:8px;color:#d0d8e8;word-break:break-word;max-height:420px;overflow:auto}",
    ".ugl-desc-body p{margin:0 0 6px}",
    ".ugl-desc-body h1,.ugl-desc-body h2,.ugl-desc-body h3,.ugl-desc-body h4{font-size:13.5px;margin:8px 0 4px;color:#f2f5fb}",
    ".ugl-desc-body img{max-width:100%;border-radius:8px}",
    ".ugl-desc-body pre{white-space:pre-wrap;background:rgba(0,0,0,.28);padding:8px;border-radius:8px;border:1px solid var(--ugl-line)}",
    ".ugl-desc-body blockquote{border-left:3px solid #4f7cff;margin:4px 0;padding-left:10px;color:#c5d0e4}",
    ".ugl-tags span{display:inline-block;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08);border-radius:6px;padding:1px 7px;margin:2px 4px 2px 0;font-size:11px;color:#d5deee}",
    ".ugl-cnt{opacity:.7}",
    ".ugl-samples{display:grid;grid-template-columns:repeat(auto-fill,minmax(64px,1fr));gap:6px}",
    ".ugl-samples img{width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:6px;cursor:pointer;border:1px solid var(--ugl-line)}",
    ".ugl-samples img:hover{border-color:#4f7cff}",
    ".ugl-sample-detail{background:rgba(79,124,255,.06);border:1px solid rgba(79,124,255,.4);border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:8px}",
    ".ugl-sample-detail>img{width:100%;max-height:50vh;object-fit:contain;border-radius:8px;background:#0d1016}",
    ".ugl-prompt-head{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#d6deee}",
    ".ugl-prompt{white-space:pre-wrap;word-break:break-word;font-size:11.5px;line-height:1.5;background:rgba(0,0,0,.28);border:1px solid var(--ugl-line);padding:8px 10px;border-radius:8px;margin:0;max-height:220px;overflow:auto;font-family:ui-monospace,Consolas,monospace;color:#d8e0f0}",
    ".ugl-trans-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 9px;border-radius:8px;background:rgba(79,124,255,.08);border:1px solid rgba(79,124,255,.24);font-size:12px;color:#c9d8ff}",
    ".ugl-trans-bar .ugl-trans-lbl{display:inline-flex;align-items:center;gap:5px;min-width:0}",
    ".ugl-trans-bar .ugl-trans-acts{display:flex;gap:4px;flex:0 0 auto}",
    ".ugl-btn.mini-on{background:rgba(79,124,255,.28);border-color:#4f7cff;color:#fff}",
    ".ugl-page code{background:rgba(255,255,255,.08);padding:2px 6px;border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:11.5px}",
    ".ugl-rec{display:flex;flex-direction:column;gap:8px;padding:10px;background:var(--ugl-surface);border:1px solid var(--ugl-line);border-radius:8px}",
    ".ugl-rec-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}",
    ".ugl-rec .v{cursor:pointer}",
    "@media (max-width:1100px){.ugl-body{grid-template-columns:200px 1fr 340px}}",
    "@media (max-width:860px){.ugl-overlay{padding:0}.ugl-panel{border-radius:0}.ugl-body{grid-template-columns:1fr;grid-template-rows:minmax(0,140px) minmax(0,1fr) minmax(180px,38vh)}.ugl-left{border-right:0;border-bottom:1px solid var(--ugl-line)}.ugl-detail{border-left:0;border-top:1px solid var(--ugl-line)}}",
    "@media (prefers-reduced-motion:reduce){.ugl-overlay,.ugl-toast,.ugl-bar.anim>div{animation:none;transition:none}}"
  ].join("\n");
}

let thumbObserver = null;
function lockThumbSizes(root) {
  if (!root) return;
  root.querySelectorAll(".ugl-thumb").forEach(function (el) {
    const w = el.getBoundingClientRect().width;
    if (!(w > 0)) return;
    const h = Math.round(w * 4 / 3) + "px";
    el.style.setProperty("height", h, "important");
    el.style.setProperty("min-height", h, "important");
    el.style.setProperty("max-height", h, "important");
  });
}
function watchThumbs(root) {
  if (typeof ResizeObserver === "undefined") return;
  if (thumbObserver) thumbObserver.disconnect();
  thumbObserver = new ResizeObserver(function () { lockThumbSizes(root); });
  thumbObserver.observe(root);
}

function buildTree(items) {
  const root = { name: "", path: "", count: 0, children: {} };
  items.forEach(function (it) {
    root.count++;
    let cur = root;
    (it.folder ? it.folder.split("/") : []).forEach(function (part) {
      const p = cur.path ? cur.path + "/" + part : part;
      if (!cur.children[part]) cur.children[part] = { name: part, path: p, count: 0, children: {} };
      cur = cur.children[part];
      cur.count++;
    });
  });
  return root;
}

function openManager(node, onApplied) {
  injectStyles();
  const widget = (node.widgets || []).find(function (w) { return w.name === "unet_name"; });
  const current = widget ? normPath(widget.value || "") : "";
  const state = {
    tab: "local", items: [], folder: "", query: "", sort: "name", selected: null, header: {}, polling: null, loading: true, error: "",
    cfg: null, jobs: [], jobTimer: null, info: {}, rinfo: {}, trans: {}, showOrig: {}, sampleOpen: {}, tick: 0, settingsMsg: "",
    batch: null, batchTimer: null, batchLastKey: "",
    recommend: {}, recTimer: null, showRecommend: localStorage.getItem("ugl-show-recommend") !== "0",
    aiModels: [], aiModelsMsg: "",
    disc: { query: "", group: "", sort: "Highest Rated", period: "AllTime", items: [], next: "", loading: false, error: "", warn: "",
            loaded: false, selected: null, versionId: null, fileId: null, folder: null, imgIdx: 0, msg: "", msgErr: false, unblur: {} }
  };

  const overlay = document.createElement("div");
  overlay.className = "ugl-overlay";
  overlay.innerHTML =
    '<div class="ugl-panel">' +
    '<div class="ugl-head">' +
    '<div class="ugl-brand"><span class="ugl-logo">' + ICONS.layers + '</span><span class="ugl-title">UNet 模型库</span></div>' +
    '<div class="ugl-tabs">' +
    '<button data-tab="local">' + ICONS.grid + '<span>本地</span></button>' +
    '<button data-tab="discover">' + ICONS.compass + '<span>发现</span></button>' +
    '<button data-tab="downloads">' + ICONS.download + '<span>下载任务</span><span class="ugl-count" style="display:none"></span></button>' +
    '<button data-tab="settings">' + ICONS.settings + '<span>设置</span></button>' +
    '</div>' +
    '<div class="ugl-search-wrap">' + ICONS.search + '<input type="search" class="ugl-q" aria-label="搜索"></div>' +
    '<select class="ugl-sort"><option value="name">按名称</option><option value="mtime">最近修改</option><option value="size">按大小</option><option value="preview">有预览图优先</option></select>' +
    '<button class="ugl-btn ugl-batch-btn" title="为当前筛选目录下未匹配的模型一键计算 SHA256 并匹配 Civitai">' + ICONS.hash + '<span>一键匹配哈希</span></button>' +
    '<button class="ugl-btn ugl-refresh">' + ICONS.refresh + '<span>刷新</span></button>' +
    '<button class="ugl-btn icon ugl-close" title="关闭 (Esc)">' + ICONS.close + '</button></div>' +
    '<div class="ugl-body ugl-three"><div class="ugl-left"></div><div class="ugl-grid"></div><div class="ugl-detail"></div></div>' +
    '<div class="ugl-body single ugl-one" style="display:none"><div class="ugl-page"></div></div>' +
    "</div>";
  document.body.appendChild(overlay);
  const $ = function (sel) { return overlay.querySelector(sel); };
  const leftEl = $(".ugl-left"), gridEl = $(".ugl-grid"), detailEl = $(".ugl-detail"), pageEl = $(".ugl-page");
  const qEl = $(".ugl-q"), sortEl = $(".ugl-sort"), refreshEl = $(".ugl-refresh"), searchWrap = $(".ugl-search-wrap"), batchBtn = $(".ugl-batch-btn");

  function close() {
    if (state.polling) clearInterval(state.polling);
    if (state.jobTimer) clearInterval(state.jobTimer);
    if (state.batchTimer) clearInterval(state.batchTimer);
    if (state.recTimer) clearInterval(state.recTimer);
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("paste", onPaste, true);
    overlay.remove();
  }
  function onKey(e) { if (e.key === "Escape") { e.stopPropagation(); close(); } }
  async function onPaste(e) {
    if (state.tab !== "local" || !state.selected) return;
    if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
    const files = Array.from((e.clipboardData && e.clipboardData.files) || []).filter(function (f) { return f.type.startsWith("image/"); });
    if (!files.length) return;
    e.preventDefault();
    await setPreviewFromFile(files[0]);
  }
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("paste", onPaste, true);
  overlay.addEventListener("mousedown", function (e) { if (e.target === overlay) close(); });
  $(".ugl-close").onclick = close;
  qEl.oninput = function (e) { if (state.tab === "local") { state.query = e.target.value.trim().toLowerCase(); renderGrid(); } };
  qEl.onkeydown = function (e) { if (e.key === "Enter" && state.tab === "discover") { state.disc.query = qEl.value.trim(); discSearch(true); } };
  sortEl.onchange = function (e) { state.sort = e.target.value; renderGrid(); };
  refreshEl.onclick = function () {
    if (state.tab === "local") load(true);
    else if (state.tab === "discover") { state.disc.query = qEl.value.trim(); discSearch(true); }
    else if (state.tab === "downloads") pollJobs(true);
    else loadConfig().then(renderSettings);
  };
  batchBtn.onclick = function () { startBatchHash(); };
  overlay.querySelectorAll(".ugl-tabs button").forEach(function (b) { b.onclick = function () { setTab(b.dataset.tab); }; });

  function alertErr(e) { showToast("UNet 模型库：" + (e && e.message ? e.message : e), "error"); }

  function transKeyOf(scope, d) {
    if (!d) return scope;
    return scope + ":" + (d.model_id || "") + ":" + (d.version_id || "") + ":" + (d.fetched_at || "");
  }
  function hasTranslatableInfo(d) {
    if (!d) return false;
    return !!((d.model_description && /[A-Za-z]/.test(d.model_description)) ||
              (d.version_description && /[A-Za-z]/.test(d.version_description)) ||
              (d.settings && typeof d.settings === "object" && Object.keys(d.settings).length));
  }
  function rerenderForScope(scope) {
    if (scope.startsWith("L:") && state.tab === "local" && state.selected && ("L:" + state.selected.key) === scope) renderDetail();
    else if (scope.startsWith("R:") && state.tab === "discover") {
      const vv = discVersion();
      if (state.disc.selected && vv && ("R:" + state.disc.selected.id + ":" + vv.id) === scope) renderDiscDetail();
    }
  }
  function requestTranslation(scope, d, force) {
    if (!d || !hasTranslatableInfo(d)) return;
    const tk = transKeyOf(scope, d);
    const cur = state.trans[tk];
    if (!force && cur && (cur.loading || cur.data || cur.error)) return;
    state.trans[tk] = { loading: true, data: cur && cur.data };
    if (force) rerenderForScope(scope);
    postJSON("/civitai/translate", {
      model_description: d.model_description || "",
      version_description: d.version_description || "",
      settings: d.settings || null,
      cache_key: tk,
      force: !!force
    })
      .then(function (res) { state.trans[tk] = { data: res }; })
      .catch(function (e) { state.trans[tk] = { error: e.message, data: cur && cur.data }; })
      .finally(function () { rerenderForScope(scope); });
  }
  function infoWithTrans(scope, d) {
    const tk = transKeyOf(scope, d);
    return { tk: tk, tr: state.trans[tk] || null, showOrig: !!state.showOrig[tk] };
  }
  function localInfoHTML(it) {
    const st = state.info[it.key];
    if (!hasCivitai(it)) return civHTML(it);
    if (!st || (st.loading && !st.data)) return civHTML(it) + '<div class="ugl-status">正在获取作者说明…</div>';
    if (st.error && !st.data) return civHTML(it) + '<div class="ugl-err">获取失败：' + esc(st.error) + "</div>";
    const d = st.data;
    if (d && d.available === false) return '<div class="ugl-status">' + esc(d.message || "") + "</div>";
    const scope = "L:" + it.key;
    return (st.loading ? '<div class="ugl-status">正在重新获取…</div>' : "") + infoHTML(d, scope, infoWithTrans(scope, d)) + infoSampleHTML(scope, d);
  }
  function remoteInfoHTML(m, v) {
    const k = m.id + ":" + v.id;
    const scope = "R:" + k;
    const st = state.rinfo[k];
    if (!st || (st.loading && !st.data)) return '<div class="ugl-status">正在获取作者说明…</div>';
    if (st.error && !st.data) return '<div class="ugl-err">获取失败：' + esc(st.error) + "</div>";
    return (st.loading ? '<div class="ugl-status">正在重新获取…</div>' : "") + infoHTML(st.data, scope, infoWithTrans(scope, st.data)) + infoSampleHTML(scope, st.data);
  }
  function infoSampleHTML(scope, d) {
    const i = state.sampleOpen[scope];
    if (i === undefined || i === null || !d || !d.samples || !d.samples[i]) return "";
    return sampleDetailHTML(d.samples[i]);
  }
  function loadRemoteInfo(m, v, refresh) {
    if (!m || !v || !v.id) return;
    const k = m.id + ":" + v.id;
    const cur = state.rinfo[k];
    if (!refresh && cur && (cur.loading || cur.data)) return;
    state.rinfo[k] = { loading: true, data: cur && cur.data };
    if (state.tab === "discover") renderDiscDetail();
    getJSON("/online/info?id=" + encodeURIComponent(m.id) + "&version=" + encodeURIComponent(v.id) + (refresh ? "&refresh=1" : ""))
      .then(function (d) { state.rinfo[k] = { data: d }; })
      .catch(function (e) { state.rinfo[k] = { error: e.message, data: cur && cur.data }; })
      .finally(function () {
        const dd = state.disc, vv = discVersion();
        if (state.tab === "discover" && dd.selected && vv && dd.selected.id + ":" + vv.id === k) renderDiscDetail();
      });
  }
  function bindInfo(root, scope) {
    const st = scope.startsWith("L:") ? state.info[scope.slice(2)] : state.rinfo[scope.slice(2)];
    const d = st && st.data;
    if (d && d.available !== false) requestTranslation(scope, d, false);
    root.querySelectorAll(".ugl-samples img").forEach(function (el) {
      el.onclick = function () {
        const i = Number(el.dataset.si);
        state.sampleOpen[scope] = state.sampleOpen[scope] === i ? null : i;
        renderDetail();
        const det = detailEl.querySelector(".ugl-sample-detail");
        if (det) det.scrollIntoView({ block: "nearest" });
      };
    });
    root.querySelectorAll("[data-copy]").forEach(function (b) {
      b.onclick = function () {
        copyText(b.dataset.copy);
        b.textContent = "已复制";
        showToast("已复制到剪贴板", "ok");
      };
    });
    root.querySelectorAll("[data-tr-toggle]").forEach(function (b) {
      b.onclick = function () {
        const tk = b.dataset.trToggle;
        state.showOrig[tk] = b.dataset.trMode === "orig";
        rerenderForScope(scope);
      };
    });
    root.querySelectorAll("[data-tr-redo]").forEach(function (b) {
      b.onclick = function () {
        if (!d) return;
        state.showOrig[transKeyOf(scope, d)] = false;
        requestTranslation(scope, d, true);
      };
    });
  }

  function setTab(tab) {
    state.tab = tab;
    overlay.querySelectorAll(".ugl-tabs button").forEach(function (b) { b.classList.toggle("on", b.dataset.tab === tab); });
    const three = tab === "local" || tab === "discover";
    $(".ugl-three").style.display = three ? "" : "none";
    $(".ugl-one").style.display = three ? "none" : "";
    searchWrap.style.visibility = three ? "visible" : "hidden";
    sortEl.style.display = tab === "local" ? "" : "none";
    batchBtn.style.display = tab === "local" ? "" : "none";
    refreshEl.innerHTML = ICONS.refresh + "<span>" + (tab === "discover" ? "搜索" : "刷新") + "</span>";
    if (tab === "local") {
      qEl.placeholder = "搜索本地模型名 / 文件夹 / 底模…"; qEl.value = state.query;
      if (state.localDirty) { state.localDirty = false; load(true); } else { renderLocalLeft(); renderGrid(); renderDetail(); }
    } else if (tab === "discover") {
      qEl.placeholder = "在 Civitai 搜索模型（回车搜索）…"; qEl.value = state.disc.query;
      renderDiscLeft(); renderGrid(); renderDetail();
      if (!state.disc.loaded) discSearch(true);
    } else if (tab === "downloads") { renderDownloads(); pollJobs(true); }
    else renderSettings();
  }

  // ------------------------------------------------------------ local
  function filtered() {
    const q = state.query;
    let list = state.items.filter(function (it) {
      if (state.folder && !(it.folder === state.folder || it.folder.startsWith(state.folder + "/"))) return false;
      if (!q) return true;
      const civ = it.civitai || {};
      return [it.key, it.base_model, it.format, civ.model_name, civ.version_name].join(" ").toLowerCase().indexOf(q) >= 0;
    });
    const by = {
      name: function (a, b) { return a.key.localeCompare(b.key, "zh"); },
      mtime: function (a, b) { return b.mtime - a.mtime; },
      size: function (a, b) { return b.size - a.size; },
      preview: function (a, b) { return (b.has_preview || b.remote_preview ? 1 : 0) - (a.has_preview || a.remote_preview ? 1 : 0) || a.key.localeCompare(b.key, "zh"); }
    }[state.sort];
    return list.sort(by);
  }

  function renderLocalLeft() {
    if (state.tab !== "local") return;
    const tree = buildTree(state.items);
    let html = '<div class="ugl-fsec">本地目录</div>' +
      '<div class="ugl-folder' + (state.folder === "" ? " active" : "") + '" data-f=""><span class="ugl-flabel">' + ICONS.all + '<span>全部模型</span></span><span class="n">' + tree.count + "</span></div>";
    const walk = function (nodeT, depth) {
      Object.keys(nodeT.children).sort(function (a, b) { return a.localeCompare(b, "zh"); }).forEach(function (k) {
        const c = nodeT.children[k];
        html += '<div class="ugl-folder' + (state.folder === c.path ? " active" : "") + '" data-f="' + esc(c.path) + '" style="padding-left:' + (8 + depth * 12) + 'px"><span class="ugl-flabel">' + ICONS.folder + '<span>' + esc(c.name) + '</span></span><span class="n">' + c.count + "</span></div>";
        walk(c, depth + 1);
      });
    };
    walk(tree, 1);
    const rootCount = state.items.filter(function (it) { return !it.folder; }).length;
    if (rootCount && Object.keys(tree.children).length) html += '<div class="ugl-status" style="padding:8px 10px">根目录散放：' + rootCount + " 个</div>";
    leftEl.innerHTML = html;
    leftEl.querySelectorAll(".ugl-folder").forEach(function (el) {
      el.onclick = function () { state.folder = el.dataset.f; renderLocalLeft(); renderGrid(); };
    });
  }

  function cardHTML(it) {
    const src = previewSrc(it);
    const isCur = normPath(it.name) === current;
    const cUrl = civitaiUrlOf(it);
    const badges = (isCur ? '<span class="ugl-badge cur">当前</span>' : "") +
      (it.format ? '<span class="ugl-badge">' + esc(it.format) + "</span>" : "") +
      (cUrl ? '<a class="ugl-badge-link" href="' + esc(cUrl) + '" target="_blank" rel="noopener" title="在 Civitai 打开此模型"><span>C站</span>' + ICONS.external + "</a>" : "");
    return '<div class="ugl-card' + (state.selected && state.selected.key === it.key ? " sel" : "") + '" data-k="' + esc(it.key) + '">' +
      '<div class="ugl-thumb">' + (src ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(src) + '">' : '<span class="ugl-ph">' + esc((it.title || "?").slice(0, 2)) + "</span>") +
      '<div class="ugl-badges">' + badges + '</div><div class="ugl-card-hint">双击直接应用</div></div>' +
      '<div class="ugl-cname" title="' + esc(it.key) + '">' + esc(it.title) + "</div>" +
      '<div class="ugl-cmeta"><span>' + esc(it.folder || "根目录") + "</span><span>" + fmtSize(it.size) + "</span>" + (it.base_model ? "<span>" + esc(it.base_model) + "</span>" : "") + "</div></div>";
  }

  function batchBarHTML() {
    const b = state.batch;
    if (!b || (!b.running && !b.summary)) return "";
    const pct = b.total ? Math.min(100, ((b.done + (b.running ? (b.current_progress || 0) : 0)) / b.total) * 100) : 0;
    const title = b.running
      ? "正在批量匹配哈希：" + esc(b.current_name || "") + "（" + esc(b.current_message || "处理中") + "）"
      : esc(b.summary || "匹配完成");
    const stat = b.total ? "进度 " + b.done + "/" + b.total + " · 命中 " + b.matched + " · 未找到 " + b.not_found + " · 失败 " + b.failed + (b.skipped ? " · 跳过 " + b.skipped : "") : "";
    return '<div class="ugl-batch-bar">' +
      '<div class="ugl-batch-top">' + ICONS.hash + '<span style="flex:1;min-width:180px;word-break:break-all"><b>' + title + "</b></span>" +
      (stat ? '<span class="ugl-batch-stat">' + esc(stat) + "</span>" : "") +
      (b.running ? '<button class="ugl-btn danger ugl-mini" data-batch-act="cancel">停止</button>' : '<button class="ugl-btn ugl-mini" data-batch-act="dismiss">收起</button>') +
      "</div>" +
      (b.total ? '<div class="ugl-bar' + (b.running ? " anim" : "") + '"><div style="width:' + pct.toFixed(1) + '%"></div></div>' : "") +
      "</div>";
  }

  function bindBatchBar() {
    const cancel = gridEl.querySelector('[data-batch-act="cancel"]');
    if (cancel) cancel.onclick = function () {
      postJSON("/civitai/batch/cancel", {}).then(function (snap) { state.batch = snap; renderGrid(); }).catch(alertErr);
    };
    const dismiss = gridEl.querySelector('[data-batch-act="dismiss"]');
    if (dismiss) dismiss.onclick = function () { state.batch = null; renderGrid(); };
  }

  async function startBatchHash() {
    if (state.batch && state.batch.running) {
      showToast("正在批量匹配中，请等待或点击停止", "info");
      return;
    }
    const scopeLabel = state.folder ? "「" + state.folder + "」目录" : "全部本地模型";
    const unmatched = state.items.filter(function (it) {
      if (state.folder && !(it.folder === state.folder || it.folder.startsWith(state.folder + "/"))) return false;
      const st = it.civitai_status || "";
      return st !== "cached" && st !== "sidecar" && st !== "not_found";
    });
    if (!unmatched.length) {
      showToast(scopeLabel + " 都已经匹配过了（可点单卡「刷新 Civitai 信息」重查）", "ok");
      return;
    }
    const ok = await confirmDialog("一键匹配哈希值", [
      "<div>将为 " + esc(scopeLabel) + " 中尚未匹配的 <b>" + unmatched.length + "</b> 个模型顺序计算 SHA256 并查询 Civitai。</div>",
      '<div class="note">已有哈希或已匹配过的会自动跳过；每个大文件约需几十秒，途中可随时点「停止」。</div>'
    ], "开始匹配");
    if (!ok) return;
    try {
      const snap = await postJSON("/civitai/batch", { folder: state.folder || "", only_missing: true });
      state.batch = snap;
      state.batchLastKey = "";
      if (state.tab === "local") renderGrid();
      if (snap.running) startBatchPolling();
      else if (snap.summary) showToast(snap.summary, "ok");
    } catch (e) { alertErr(e); }
  }

  function startBatchPolling() {
    if (state.batchTimer) clearInterval(state.batchTimer);
    const tick = async function () {
      try {
        const snap = await getJSON("/civitai/batch/status");
        const prevRunning = state.batch && state.batch.running;
        state.batch = snap;
        batchBtn.disabled = !!snap.running;
        if (snap.last_updated_key && snap.last_updated_key !== state.batchLastKey) {
          state.batchLastKey = snap.last_updated_key;
          try {
            const updated = await getJSON("/item?name=" + encodeURIComponent(snap.last_updated_key));
            if (updated && updated.key) {
              const i = state.items.findIndex(function (x) { return x.key === updated.key; });
              if (i >= 0) state.items[i] = updated;
              if (state.selected && state.selected.key === updated.key) {
                state.selected = updated;
                delete state.info[updated.key];
                loadLocalInfo(updated, false);
              }
              nodeItemCache.set(normPath(updated.key), updated);
            }
          } catch (e) { /* ignore single item refresh error */ }
        }
        if (state.tab === "local") { renderGrid(); renderDetail(); }
        if (!snap.running) {
          clearInterval(state.batchTimer);
          state.batchTimer = null;
          batchBtn.disabled = false;
          if (prevRunning && snap.summary) showToast(snap.summary, snap.failed ? "info" : "ok");
        }
      } catch (e) { /* keep polling */ }
    };
    state.batchTimer = setInterval(tick, 1200);
  }

  function renderGrid() {
    if (state.tab === "discover") return renderDiscGrid();
    if (state.tab !== "local") return;
    if (state.loading) { gridEl.innerHTML = '<div class="ugl-empty">正在扫描本地模型…</div>'; return; }
    if (state.error) { gridEl.innerHTML = '<div class="ugl-empty">出错了：' + esc(state.error) + "</div>"; return; }
    const list = filtered();
    gridEl.innerHTML = batchBarHTML() + (list.length ? list.map(cardHTML).join("") : '<div class="ugl-empty">没有匹配的模型</div>');
    bindBatchBar();
    gridEl.querySelectorAll(".ugl-card").forEach(function (el) {
      const it = state.items.find(function (x) { return x.key === el.dataset.k; });
      el.onclick = function () { select(it); };
      el.ondblclick = function () { applyToNode(it); };
      const img = el.querySelector("img");
      if (img) img.onerror = function () { img.remove(); };
      const clink = el.querySelector(".ugl-badge-link");
      if (clink) {
        clink.onclick = function (e) { e.stopPropagation(); };
        clink.ondblclick = function (e) { e.stopPropagation(); };
      }
    });
    lockThumbSizes(gridEl);
  }

  function recQuery(scope) {
    if (scope.kind === "local") return "name=" + encodeURIComponent(scope.name);
    return "id=" + encodeURIComponent(scope.model) + "&version=" + encodeURIComponent(scope.version || 0);
  }
  function recBody(scope) {
    if (scope.kind === "local") return { name: scope.name };
    return { model_id: scope.model, version_id: scope.version };
  }
  function localRecScope(it) { return { kind: "local", id: "L:" + it.key, name: it.key }; }
  function remoteRecScope(m, v) { return { kind: "remote", id: "R:" + m.id + ":" + v.id, model: m.id, version: v.id }; }
  function recommendHTML(scope) {
    const st = state.recommend[scope.id] || {};
    const rec = st.record;
    const job = st.job || {};
    const busy = job.state === "queued" || job.state === "running";
    const cfg = state.cfg || {};
    const usingName = { local: "本地模型", llama: "llama", ollama: "Ollama", api: "API" }[cfg.ai_using] || "API";
    const usingModel = cfg.ai_using === "local" ? cfg.ai_local_model : cfg.ai_model;
    const using = usingName + (usingModel ? "，" + usingModel : "");
    let html = '<div class="ugl-sec ugl-secrow"><span>推荐参数</span>' +
      '<select data-rec-show="1" aria-label="是否显示推荐参数"><option value="1"' + (state.showRecommend ? " selected" : "") + '>显示推荐参数</option><option value="0"' + (!state.showRecommend ? " selected" : "") + ">不显示推荐参数</option></select></div>" +
      '<div class="ugl-rec"><div class="ugl-rec-bar"><span class="ugl-status">当前来源：' + esc(using) + "</span>" +
      '<button class="ugl-btn ugl-mini" data-rec-run="1"' + (busy ? " disabled" : "") + ">" + (rec ? "重新提取" : "AI 提取推荐参数") + "</button></div>";
    if (busy) html += '<div class="ugl-status">' + esc(job.message || "正在提取…") + '</div><div class="ugl-bar anim"><div style="width:' + Math.round((job.progress || 0) * 100) + '%"></div></div>';
    else if (job.state === "error") html += '<div class="ugl-err">' + esc(job.message || "提取失败") + "</div>";
    else if (st.error) html += '<div class="ugl-err">' + esc(st.error) + "</div>";
    if (state.showRecommend) {
      if (rec && rec.fields) {
        const labels = rec.labels || {};
        const rows = Object.keys(rec.fields).filter(function (k) { return rec.fields[k]; });
        if (rows.length) {
          html += '<div class="ugl-kv">' + rows.map(function (k) {
            return '<span class="k">' + esc(labels[k] || k) + '</span><span class="v" data-copy="' + esc(rec.fields[k]) + '" title="点击复制">' + esc(rec.fields[k]) + "</span>";
          }).join("") + "</div>";
          html += '<div class="ugl-status">已保存' + (rec.extracted_at ? "，" + fmtTime(rec.extracted_at) : "") + (rec.model ? "，" + esc(rec.model) : "") + "。点字段可复制。</div>";
        } else html += '<div class="ugl-status">已保存的记录里没有可显示的字段。</div>';
      } else if (!busy) html += '<div class="ugl-status">还没有推荐参数。点「AI 提取推荐参数」，会按当前模型页面提取并保存。</div>';
    }
    return html + "</div>";
  }
  function bindRecommend(root, scope) {
    const sel = root.querySelector("[data-rec-show]");
    if (sel) sel.onchange = function () {
      state.showRecommend = sel.value === "1";
      localStorage.setItem("ugl-show-recommend", state.showRecommend ? "1" : "0");
      if (state.tab === "discover") renderDiscDetail(); else renderDetail();
    };
    const btn = root.querySelector("[data-rec-run]");
    if (btn) btn.onclick = function () { startRecommend(scope); };
    root.querySelectorAll(".ugl-rec [data-copy]").forEach(function (el) {
      el.onclick = function () { copyText(el.dataset.copy); showToast("已复制：" + el.dataset.copy, "ok"); };
    });
  }
  function loadRecommend(scope) {
    if (!scope) return;
    const cur = state.recommend[scope.id];
    if (cur && (cur.loading || cur.record || cur.job)) return;
    state.recommend[scope.id] = { loading: true };
    getJSON("/ai/recommend?" + recQuery(scope)).then(function (d) {
      state.recommend[scope.id] = { record: d.record || null };
    }).catch(function (e) {
      state.recommend[scope.id] = { error: e.message };
    }).finally(function () {
      if (state.tab === "local" && state.selected && scope.id === "L:" + state.selected.key) renderDetail();
      if (state.tab === "discover") {
        const vv = discVersion();
        if (state.disc.selected && vv && scope.id === "R:" + state.disc.selected.id + ":" + vv.id) renderDiscDetail();
      }
    });
  }
  function startRecommend(scope) {
    state.recommend[scope.id] = Object.assign({}, state.recommend[scope.id], { job: { state: "queued", message: "排队中…", progress: 0 }, error: "" });
    if (state.tab === "discover") renderDiscDetail(); else renderDetail();
    postJSON("/ai/extract", recBody(scope)).then(function (job) {
      state.recommend[scope.id] = Object.assign({}, state.recommend[scope.id], { job: job, record: job.record || (state.recommend[scope.id] && state.recommend[scope.id].record) });
      pollRecommend(scope);
    }).catch(function (e) {
      state.recommend[scope.id] = Object.assign({}, state.recommend[scope.id], { job: { state: "error", message: e.message } });
      if (state.tab === "discover") renderDiscDetail(); else renderDetail();
    });
  }
  function pollRecommend(scope) {
    if (state.recTimer) clearInterval(state.recTimer);
    const tick = function () {
      getJSON("/ai/status?" + recQuery(scope)).then(function (job) {
        const prev = state.recommend[scope.id] || {};
        state.recommend[scope.id] = { record: job.record || prev.record || null, job: job };
        if (job.state === "done" || job.state === "error" || job.state === "idle") {
          clearInterval(state.recTimer); state.recTimer = null;
          if (job.state === "done") {
            state.showRecommend = true;
            localStorage.setItem("ugl-show-recommend", "1");
            showToast("已保存推荐参数", "ok");
          }
        }
        if (state.tab === "local" && state.selected && scope.id === "L:" + state.selected.key) renderDetail();
        if (state.tab === "discover") renderDiscDetail();
      }).catch(function () {});
    };
    tick();
    state.recTimer = setInterval(tick, 1200);
  }

  function select(it) {
    state.selected = it;
    gridEl.querySelectorAll(".ugl-card").forEach(function (el) { el.classList.toggle("sel", el.dataset.k === it.key); });
    renderDetail();
    loadRecommend(localRecScope(it));
    if (!state.header[it.key]) {
      state.header[it.key] = { loading: true };
      getJSON("/header?name=" + encodeURIComponent(it.key))
        .then(function (h) { state.header[it.key] = h; })
        .catch(function (e) { state.header[it.key] = { error: e.message }; })
        .finally(function () { if (state.selected && state.selected.key === it.key) renderDetail(); });
    }
    startPolling(it, true);
    loadLocalInfo(it, false);
  }

  function hasCivitai(it) {
    const c = (it && it.civitai) || {};
    return !!(c.model_name || c.version_name || (it && it.civitai_ids));
  }
  function loadLocalInfo(it, refresh) {
    if (!it || (!refresh && !hasCivitai(it))) return;
    const cur = state.info[it.key];
    if (!refresh && cur && (cur.loading || cur.data)) return;
    state.info[it.key] = { loading: true, data: cur && cur.data };
    if (state.selected && state.selected.key === it.key) renderDetail();
    getJSON("/civitai/info?name=" + encodeURIComponent(it.key) + (refresh ? "&refresh=1" : ""))
      .then(function (d) { state.info[it.key] = { data: d }; })
      .catch(function (e) { state.info[it.key] = { error: e.message, data: cur && cur.data }; })
      .finally(function () { if (state.selected && state.selected.key === it.key && state.tab === "local") renderDetail(); });
  }

  function confirmDialog(title, lines, okLabel) {
    return new Promise(function (resolve) {
      const box = document.createElement("div");
      box.className = "ugl-confirm";
      box.innerHTML = '<div class="ugl-confirm-box"><h3>' + esc(title) + "</h3>" + lines.join("") +
        '<div class="row"><button class="ugl-btn" data-c="no">取消</button><button class="ugl-btn danger solid" data-c="yes">' + esc(okLabel) + "</button></div></div>";
      const done = function (v) { document.removeEventListener("keydown", onKey, true); box.remove(); resolve(v); };
      const onKey = function (e) { if (e.key === "Escape") { e.stopPropagation(); done(false); } else if (e.key === "Enter") { e.stopPropagation(); done(true); } };
      box.querySelector('[data-c="no"]').onclick = function () { done(false); };
      box.querySelector('[data-c="yes"]').onclick = function () { done(true); };
      box.onmousedown = function (e) { if (e.target === box) done(false); };
      document.addEventListener("keydown", onKey, true);
      document.body.appendChild(box);
      box.querySelector('[data-c="no"]').focus();
    });
  }

  async function confirmDeleteModel(it) {
    const ok = await confirmDialog("永久删除模型", [
      "<div>确定要直接永久删除这个模型吗？</div>",
      '<div class="fn">' + esc(it.key) + "</div>",
      '<div class="ugl-status">大小：' + esc(fmtSize(it.size)) + "</div>",
      '<div class="note">模型文件和同名的预览图、.json / .civitai.info 等附属文件会被直接永久删除，不经过回收站，无法恢复。</div>'
    ], "直接删除");
    if (!ok) return;
    try {
      const res = await postJSON("/model/delete", { name: it.key });
      if (state.selected && state.selected.key === it.key) state.selected = null;
      state.items = state.items.filter(function (x) { return x.key !== it.key; });
      delete state.header[it.key];
      nodeItemCache.delete(it.key);
      await load(true);
      const n = (res.sidecars || []).length;
      showToast("已永久删除：" + it.key + (n ? "（另有 " + n + " 个附属文件）" : ""), "ok");
    } catch (e) { alertErr(e); }
  }

  function replaceItem(updated) {
    const i = state.items.findIndex(function (x) { return x.key === updated.key; });
    if (i >= 0) state.items[i] = updated;
    if (state.selected && state.selected.key === updated.key) state.selected = updated;
    nodeItemCache.set(normPath(updated.key), updated);
    if (typeof onApplied === "function" && normPath(updated.name) === current) onApplied(updated);
    renderGrid(); renderLocalLeft(); renderDetail();
  }

  function headerHTML(h) {
    if (!h || h.loading) return '<div class="ugl-status">读取文件头…</div>';
    if (h.error) return '<div class="ugl-status">文件头读取失败：' + esc(h.error) + "</div>";
    if (!h.supported) return '<div class="ugl-status">' + esc(h.message || "不支持") + "</div>";
    const dt = (h.dtypes || []).map(function (d) { return esc(d.dtype) + " " + d.share + "%"; }).join("，");
    let html = '<div class="ugl-kv"><span class="k">张量精度</span><span class="v">' + dt + "</span>" +
      '<span class="k">参数量</span><span class="v">' + fmtParams(h.params) + "（" + h.tensors + " 个张量）</span>";
    if (h.quant_layers) html += '<span class="k">量化层</span><span class="v">ComfyUI 量化层 ' + h.quant_layers + " 个（原生加载器可直接加载，weight_dtype 保持 default）</span>";
    const meta = h.metadata || {};
    Object.keys(meta).slice(0, 10).forEach(function (k) { html += '<span class="k">' + esc(k) + '</span><span class="v">' + esc(meta[k]) + "</span>"; });
    return html + "</div>";
  }

  function civHTML(it) {
    const c = it.civitai || {};
    if (!c.model_name && !c.version_name) {
      if (it.civitai_status === "not_found") return '<div class="ugl-status">Civitai 上没有这个文件（SHA256 查不到）。</div>';
      return '<div class="ugl-status">还没有 Civitai 信息。点「刷新 Civitai 信息」会先计算 SHA256，再按哈希查询。</div>';
    }
    let html = '<div class="ugl-kv"><span class="k">模型</span><span class="v">' + esc(c.model_name) + "</span>" +
      '<span class="k">版本</span><span class="v">' + esc(c.version_name) + "</span>" +
      '<span class="k">底模</span><span class="v">' + esc(c.base_model || "-") + "</span>";
    if (c.url) html += '<span class="k">链接</span><span class="v"><a href="' + esc(c.url) + '" target="_blank" rel="noopener">在 Civitai 打开</a></span>';
    html += "</div>";
    if (c.trained_words && c.trained_words.length) html += wordsHTML(c.trained_words);
    return html;
  }
  function wordsHTML(words) {
    return '<div class="ugl-status">触发词（点击复制）</div><div class="ugl-words">' + words.map(function (w) { return '<span data-w="' + esc(w) + '">' + esc(w) + "</span>"; }).join("") + "</div>";
  }
  function bindWords(root) {
    root.querySelectorAll(".ugl-words span").forEach(function (s) {
      s.onclick = function () {
        if (navigator.clipboard) navigator.clipboard.writeText(s.dataset.w).catch(function () {});
        s.style.background = "#3b66f5";
        s.style.color = "#fff";
        showToast("已复制触发词：" + s.dataset.w, "ok");
      };
    });
  }

  function renderDetail() {
    if (state.tab === "discover") return renderDiscDetail();
    if (state.tab !== "local") return;
    const it = state.selected;
    if (!it) { detailEl.innerHTML = '<div class="ugl-status" style="padding:20px 6px">点选卡片查看详情，双击直接应用到节点。想下新模型去「发现」页。</div>'; return; }
    const src = previewSrc(it);
    const job = state.job && state.job.key === it.key ? state.job : null;
    const busy = job && ["queued", "hashing", "querying"].indexOf(job.state) >= 0;
    const cUrl = civitaiUrlOf(it);
    detailEl.innerHTML =
      '<div class="ugl-dprev">' + (src ? '<img referrerpolicy="no-referrer" src="' + esc(src) + '">' : '<span class="ugl-ph">' + esc((it.title || "?").slice(0, 2)) + "</span>") +
      '<div class="hint">拖入图片 / Ctrl+V 粘贴 可设为预览图</div></div>' +
      '<div class="ugl-dname">' + esc(it.title) + "</div>" +
      '<div class="ugl-actions">' +
      '<button class="ugl-btn primary" data-a="apply">' + ICONS.check + '<span>应用到节点</span></button>' +
      (cUrl ? '<a class="ugl-btn ugl-civ-btn" href="' + esc(cUrl) + '" target="_blank" rel="noopener"><span>打开 C 站</span>' + ICONS.external + "</a>" : "") +
      '<button class="ugl-btn" data-a="upload">上传预览图</button>' +
      '<button class="ugl-btn" data-a="last">用最新生成图</button>' +
      (it.custom_preview ? '<button class="ugl-btn" data-a="delprev">移除预览</button>' : "") +
      '<button class="ugl-btn danger" data-a="delmodel">' + ICONS.trash + '<span>删除</span></button>' +
      "</div>" +
      '<div class="ugl-kv">' +
      '<span class="k">文件名</span><span class="v">' + esc(it.basename) + "</span>" +
      '<span class="k">文件夹</span><span class="v">' + esc(it.folder || "根目录") + "</span>" +
      '<span class="k">大小</span><span class="v">' + fmtSize(it.size) + "</span>" +
      '<span class="k">修改时间</span><span class="v">' + fmtTime(it.mtime) + "</span>" +
      '<span class="k">格式</span><span class="v">' + esc(it.format || "未从文件名识别") + "</span>" +
      '<span class="k">底模</span><span class="v">' + esc(it.base_model || it.folder || "-") + "</span>" +
      (it.sha256 ? '<span class="k">SHA256</span><span class="v" style="font-family:ui-monospace,Consolas,monospace;font-size:11px">' + esc(it.sha256) + "</span>" : "") +
      "</div>" +
      recommendHTML(localRecScope(it)) +
      '<div class="ugl-sec">文件头信息</div>' + headerHTML(state.header[it.key]) +
      '<div class="ugl-sec ugl-secrow"><span>Civitai 信息 / 作者说明</span>' +
      (hasCivitai(it) ? '<button class="ugl-btn ugl-mini" data-a="civinfo">重新获取</button>' : "") + "</div>" + localInfoHTML(it) +
      '<div class="ugl-actions"><button class="ugl-btn" data-a="civ"' + (busy ? " disabled" : "") + ">刷新 Civitai 信息</button></div>" +
      (job ? '<div class="ugl-status">' + esc(job.message || job.state) + "</div>" + (job.state === "hashing" ? '<div class="ugl-bar anim"><div style="width:' + Math.round((job.progress || 0) * 100) + '%"></div></div>' : "") : "") +
      (it.notes ? '<div class="ugl-sec">备注</div><div class="ugl-status">' + esc(it.notes) + "</div>" : "");

    const fileInput = document.createElement("input");
    fileInput.type = "file"; fileInput.accept = "image/*";
    fileInput.onchange = function () { if (fileInput.files[0]) setPreviewFromFile(fileInput.files[0]); };
    detailEl.querySelectorAll("[data-a]").forEach(function (b) {
      b.onclick = function () {
        const a = b.dataset.a;
        if (a === "apply") applyToNode(it);
        else if (a === "upload") fileInput.click();
        else if (a === "last") setPreviewFromLast();
        else if (a === "delprev") postJSON("/preview/delete", { name: it.key }).then(replaceItem).catch(alertErr);
        else if (a === "delmodel") confirmDeleteModel(it);
        else if (a === "civ") refreshCivitai(it);
        else if (a === "civinfo") loadLocalInfo(it, true);
      };
    });
    bindWords(detailEl);
    bindInfo(detailEl, "L:" + it.key);
    bindRecommend(detailEl, localRecScope(it));
    const prev = detailEl.querySelector(".ugl-dprev");
    prev.ondragover = function (e) { e.preventDefault(); prev.classList.add("drag"); };
    prev.ondragleave = function () { prev.classList.remove("drag"); };
    prev.ondrop = function (e) {
      e.preventDefault(); prev.classList.remove("drag");
      const f = Array.from(e.dataTransfer.files || []).find(function (x) { return x.type.startsWith("image/"); });
      if (f) setPreviewFromFile(f);
    };
    const img = prev.querySelector("img");
    if (img) img.onerror = function () { img.remove(); };
  }

  async function setPreviewFromFile(file) {
    const it = state.selected; if (!it) return;
    try { replaceItem(await postJSON("/preview/set", { name: it.key, image: await fileToDataURL(file) })); showToast("已更新预览图", "ok"); } catch (e) { alertErr(e); }
  }
  async function setPreviewFromLast() {
    const it = state.selected; if (!it) return;
    try { replaceItem(await postJSON("/preview/set", { name: it.key, ref: lastOutputImage })); showToast("已设为最新生成图", "ok"); } catch (e) { alertErr(e); }
  }
  async function refreshCivitai(it) {
    try {
      const job = await postJSON("/civitai/refresh", { name: it.key });
      state.job = Object.assign({ key: it.key }, job);
      renderDetail();
      startPolling(it, false);
    } catch (e) { alertErr(e); }
  }
  function startPolling(it, onlyIfRunning) {
    if (state.polling) { clearInterval(state.polling); state.polling = null; }
    const tick = async function () {
      try {
        const job = await getJSON("/civitai/status?name=" + encodeURIComponent(it.key));
        if (job.state === "idle") { if (state.polling) clearInterval(state.polling); state.polling = null; return; }
        state.job = Object.assign({ key: it.key }, job);
        if (job.state === "done" || job.state === "error") {
          clearInterval(state.polling); state.polling = null;
          if (job.state === "done") {
            delete state.info[it.key];
            replaceItem(await getJSON("/item?name=" + encodeURIComponent(it.key)));
            loadLocalInfo(state.items.find(function (x) { return x.key === it.key; }) || it, false);
          } else renderDetail();
        } else if (state.selected && state.selected.key === it.key) renderDetail();
      } catch (e) { /* keep polling */ }
    };
    if (onlyIfRunning) tick();
    state.polling = setInterval(tick, 1000);
  }

  function applyToNode(it) {
    if (!widget) { alertErr("节点上没有 unet_name 控件"); return; }
    if (!widget.options) widget.options = {};
    const values = widget.options.values || (widget.options.values = []);
    let match = values.find(function (v) { return normPath(v) === it.key; });
    if (!match) { match = it.name; values.push(match); }
    widget.value = match;
    if (typeof widget.callback === "function") widget.callback(match, app.canvas, node);
    nodeItemCache.set(normPath(it.key), it);
    if (typeof onApplied === "function") onApplied(it);
    node.setDirtyCanvas && node.setDirtyCanvas(true, true);
    app.graph && app.graph.setDirtyCanvas(true, true);
    showToast("已切换：" + it.title, "ok");
    close();
  }

  async function load(force, selectKey) {
    state.loading = true; state.error = ""; renderGrid();
    try {
      const data = await getJSON("/list" + (force ? "?force=1" : ""));
      state.items = data.items || [];
      state.items.forEach(function (x) { nodeItemCache.set(normPath(x.key), x); });
    } catch (e) { state.error = e.message; }
    state.loading = false;
    renderLocalLeft();
    renderGrid();
    const sel = selectKey || (state.selected ? state.selected.key : current);
    const it = state.items.find(function (x) { return x.key === sel; });
    if (it) {
      if (selectKey || (!state.selected && it.folder)) { state.folder = selectKey ? "" : it.folder; renderLocalLeft(); renderGrid(); }
      select(it);
      const el = gridEl.querySelector(".ugl-card.sel");
      if (el) el.scrollIntoView({ block: "center" });
    } else renderDetail();
  }

  // ------------------------------------------------------------ discover (Civitai)
  async function loadConfig() {
    try { state.cfg = await getJSON("/online/config"); } catch (e) { state.cfg = state.cfg || { error: e.message, groups: [], sites: [], folders: [] }; }
    return state.cfg;
  }

  function renderDiscLeft() {
    if (state.tab !== "discover") return;
    const cfg = state.cfg || { groups: [], sites: [] };
    const d = state.disc;
    const groups = [{ id: "", label: "全部（Anima / Krea 2 / MOSS / Z-Image）" }].concat(cfg.groups || []).concat([{ id: "any", label: "不限底模" }]);
    let html = '<div class="ugl-fsec">站点</div><select data-c="site">' + (cfg.sites || []).map(function (s) { return '<option value="' + s.id + '"' + (cfg.site === s.id ? " selected" : "") + ">" + esc(s.label) + "</option>"; }).join("") + "</select>" +
      '<label class="ugl-check"><input type="checkbox" data-c="nsfw"' + (cfg.allow_nsfw ? " checked" : "") + "> 显示 NSFW 内容</label>" +
      '<div class="ugl-fsec">底模</div>' +
      groups.map(function (g) { return '<div class="ugl-folder' + (d.group === g.id ? " active" : "") + '" data-g="' + esc(g.id) + '"><span class="ugl-flabel">' + esc(g.label) + "</span></div>"; }).join("") +
      '<div class="ugl-fsec">排序</div><select data-d="sort">' + Object.keys(SORT_LABELS).map(function (k) { return '<option value="' + k + '"' + (d.sort === k ? " selected" : "") + ">" + SORT_LABELS[k] + "</option>"; }).join("") + "</select>" +
      '<div class="ugl-fsec">时间范围</div><select data-d="period">' + Object.keys(PERIOD_LABELS).map(function (k) { return '<option value="' + k + '"' + (d.period === k ? " selected" : "") + ">" + PERIOD_LABELS[k] + "</option>"; }).join("") + "</select>" +
      '<div class="ugl-fsec">类型</div><div class="ugl-status" style="padding:0 6px">Checkpoint + UNet（扩散模型）</div>' +
      (cfg.api_key_set ? '<div class="ugl-status-ok" style="padding:12px 6px">' + ICONS.check + '<span>已设置 API Key' + (cfg.api_key_source === "anima_tools" ? "（沿用 Anima Tools）" : "") + "</span></div>"
        : '<div class="ugl-warn" style="margin-top:10px">未设置 API Key：能浏览，但很多模型下载需要登录。<a href="#" data-go="settings">去设置</a></div>');
    leftEl.innerHTML = html;
    leftEl.querySelectorAll("[data-g]").forEach(function (el) { el.onclick = function () { d.group = el.dataset.g; renderDiscLeft(); discSearch(true); }; });
    leftEl.querySelectorAll("select[data-d]").forEach(function (el) { el.onchange = function () { d[el.dataset.d] = el.value; discSearch(true); }; });
    const siteEl = leftEl.querySelector('[data-c="site"]');
    if (siteEl) siteEl.onchange = function () { saveCfg({ site: siteEl.value }).then(function () { discSearch(true); }); };
    const nsfwEl = leftEl.querySelector('[data-c="nsfw"]');
    if (nsfwEl) nsfwEl.onchange = function () { saveCfg({ allow_nsfw: nsfwEl.checked }).then(function () { discSearch(true); }); };
    const go = leftEl.querySelector("[data-go]");
    if (go) go.onclick = function (e) { e.preventDefault(); setTab("settings"); };
  }

  async function saveCfg(patch) {
    try { state.cfg = await postJSON("/online/config", patch); } catch (e) { alertErr(e); }
    if (state.tab === "discover") renderDiscLeft();
    return state.cfg;
  }

  async function discSearch(reset) {
    const d = state.disc;
    if (d.loading) { if (!reset) return; }
    if (reset) { d.items = []; d.next = ""; d.error = ""; d.warn = ""; }
    else if (!d.next) return;
    const token = (d.token = (d.token || 0) + 1);
    d.loading = true; d.loaded = true; renderDiscGrid();
    const qs = "query=" + encodeURIComponent(d.query) + "&group=" + encodeURIComponent(d.group) + "&sort=" + encodeURIComponent(d.sort) +
      "&period=" + encodeURIComponent(d.period) + "&limit=24" + (reset ? "" : "&cursor=" + encodeURIComponent(d.next));
    try {
      const data = await getJSON("/online/search?" + qs);
      if (token !== d.token) return;
      const seen = {};
      d.items.forEach(function (m) { seen[m.id] = 1; });
      (data.items || []).forEach(function (m) { if (!seen[m.id]) d.items.push(m); });
      d.next = data.next_cursor || "";
    } catch (e) { if (token === d.token) d.error = e.message; }
    if (token !== d.token) return;
    d.loading = false;
    renderDiscGrid();
  }

  function discCover(m) {
    for (const v of m.versions || []) { if (v.images && v.images.length) return v.images[0]; }
    return null;
  }
  function discCardHTML(m) {
    const d = state.disc;
    const img = discCover(m);
    const v0 = (m.versions || [])[0] || {};
    const badges = (m.local ? '<span class="ugl-badge ok">已下载</span>' : "") + (v0.base_model ? '<span class="ugl-badge">' + esc(v0.base_model) + "</span>" : "") + (m.type ? '<span class="ugl-badge">' + esc(m.type) + "</span>" : "");
    return '<div class="ugl-card' + (d.selected && d.selected.id === m.id ? " sel" : "") + '" data-id="' + m.id + '">' +
      '<div class="ugl-thumb">' + (img ? '<img loading="lazy" referrerpolicy="no-referrer" class="' + (img.blur && !d.unblur[m.id] ? "ugl-blur" : "") + '" src="' + esc(img.thumb) + '">' : '<span class="ugl-ph">' + esc((m.name || "?").slice(0, 2)) + "</span>") +
      '<div class="ugl-badges">' + badges + "</div></div>" +
      '<div class="ugl-cname" title="' + esc(m.name) + '">' + esc(m.name) + "</div>" +
      '<div class="ugl-cmeta"><span>' + esc(m.creator || "-") + '</span><span class="ugl-stat">' + ICONS.dlMini + fmtCount(m.downloads) + '</span><span class="ugl-stat">' + ICONS.likeMini + fmtCount(m.likes) + "</span></div></div>";
  }
  function renderDiscGrid() {
    if (state.tab !== "discover") return;
    const d = state.disc;
    let html = d.items.map(discCardHTML).join("");
    if (!d.items.length && !d.loading) html = '<div class="ugl-empty">' + (d.error ? "出错了：" + esc(d.error) : "没有找到模型。换个关键词或底模试试。") + "</div>";
    else if (d.error) html += '<div class="ugl-more ugl-err">' + esc(d.error) + "</div>";
    if (d.loading) html += '<div class="ugl-more ugl-status">正在从 Civitai 加载…</div>';
    else if (d.next) html += '<div class="ugl-more"><button class="ugl-btn" data-more="1">加载更多</button></div>';
    gridEl.innerHTML = html;
    gridEl.querySelectorAll(".ugl-card").forEach(function (el) {
      const m = d.items.find(function (x) { return String(x.id) === el.dataset.id; });
      el.onclick = function () { discSelect(m); };
      const img = el.querySelector("img");
      if (img) img.onerror = function () { img.remove(); };
    });
    const more = gridEl.querySelector("[data-more]");
    if (more) more.onclick = function () { discSearch(false); };
    lockThumbSizes(gridEl);
  }
  watchThumbs(gridEl);
  gridEl.addEventListener("scroll", function () {
    if (state.tab !== "discover") return;
    const d = state.disc;
    if (d.next && !d.loading && gridEl.scrollTop + gridEl.clientHeight > gridEl.scrollHeight - 300) discSearch(false);
  });

  function discVersion() {
    const m = state.disc.selected;
    if (!m) return null;
    return (m.versions || []).find(function (v) { return v.id === state.disc.versionId; }) || (m.versions || [])[0] || null;
  }
  function defaultFile(v) {
    const files = (v && v.files) || [];
    const ok = files.filter(function (f) { return f.downloadable; });
    const prim = ok.find(function (f) { return f.primary; });
    return (prim || ok[0] || {}).id || null;
  }
  function pickVersion(v) {
    const d = state.disc;
    d.versionId = v ? v.id : null;
    d.fileId = defaultFile(v);
    const grp = ((state.cfg && state.cfg.groups) || []).find(function (g) { return g.id === d.group; });
    d.folder = (v && v.folder) || (grp && grp.folder) || "";
    d.imgIdx = 0;
  }
  function discSelect(m) {
    const d = state.disc;
    d.selected = m; d.msg = "";
    const grp = ((state.cfg && state.cfg.groups) || []).find(function (g) { return g.id === d.group; });
    const v = (grp && (m.versions || []).find(function (x) { return grp.base_models.indexOf(x.base_model) >= 0; })) || (m.versions || [])[0];
    pickVersion(v);
    gridEl.querySelectorAll(".ugl-card").forEach(function (el) { el.classList.toggle("sel", el.dataset.id === String(m.id)); });
    renderDiscDetail();
    getJSON("/online/model?id=" + encodeURIComponent(m.id)).then(function (full) {
      if (!full || !full.versions) return;
      const i = d.items.findIndex(function (x) { return x.id === m.id; });
      if (i >= 0) d.items[i] = full;
      if (d.selected && d.selected.id === m.id) {
        const keepV = d.versionId, keepF = d.fileId, keepFolder = d.folder, keepImg = d.imgIdx;
        d.selected = full;
        if ((full.versions || []).some(function (x) { return x.id === keepV; })) { d.versionId = keepV; d.fileId = keepF; d.folder = keepFolder; d.imgIdx = keepImg; }
        else pickVersion(full.versions[0]);
        renderDiscDetail();
      }
    }).catch(function () { /* search result is enough */ });
  }

  function renderDiscDetail() {
    if (state.tab !== "discover") return;
    const d = state.disc, cfg = state.cfg || {};
    const m = d.selected;
    if (!m) { detailEl.innerHTML = '<div class="ugl-status" style="padding:20px 6px">点选左侧卡片查看版本和文件，选好保存位置后点「下载」。</div>'; return; }
    const v = discVersion() || { files: [], images: [] };
    const imgs = v.images || [];
    const img = imgs[d.imgIdx] || imgs[0];
    const blurred = img && img.blur && !d.unblur[m.id];
    const file = (v.files || []).find(function (f) { return f.id === d.fileId; });
    const folders = (cfg.folders || []).slice();
    if (d.folder && folders.indexOf(d.folder) < 0) folders.push(d.folder);
    let html =
      '<div class="ugl-dprev">' + (img ? '<img referrerpolicy="no-referrer" class="' + (blurred ? "ugl-blur" : "") + '" src="' + esc(img.large) + '">' : '<span class="ugl-ph">' + esc((m.name || "?").slice(0, 2)) + "</span>") +
      (blurred ? '<div class="hint">NSFW 已模糊，点击图片显示</div>' : "") + "</div>";
    if (imgs.length > 1) html += '<div class="ugl-thumbs">' + imgs.map(function (im, i) { return '<img data-i="' + i + '" class="' + (i === d.imgIdx ? "on " : "") + (im.blur && !d.unblur[m.id] ? "ugl-blur" : "") + '" referrerpolicy="no-referrer" loading="lazy" src="' + esc(im.thumb) + '">'; }).join("") + "</div>";
    html += '<div class="ugl-dname">' + esc(m.name) + "</div>" +
      '<div class="ugl-status" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' + esc(m.creator || "-") + " · " + esc(m.type) + ' · <span class="ugl-stat">' + ICONS.dlMini + fmtCount(m.downloads) + '</span> · <a href="' + esc(m.url) + '" target="_blank" rel="noopener">在 Civitai 打开</a></div>' +
      '<div class="ugl-sec">版本</div><select data-v="1">' + (m.versions || []).map(function (x) { return '<option value="' + x.id + '"' + (x.id === v.id ? " selected" : "") + ">" + esc(x.name) + " · " + esc(x.base_model || "?") + "</option>"; }).join("") + "</select>";
    if (v.early_access) html += '<div class="ugl-warn">这个版本是抢先体验（Early Access），可能需要在 Civitai 上付费解锁才能下载。</div>';
    if (v.base_model && !v.folder) html += '<div class="ugl-warn">底模是「' + esc(v.base_model) + "」，不在 Anima / Krea 2 / MOSS / Z-Image 里，下载前确认一下能不能用。</div>";
    if (v.trained_words && v.trained_words.length) html += wordsHTML(v.trained_words);
    html += '<div class="ugl-sec">文件</div>';
    html += (v.files || []).map(function (f) {
      const meta = [f.type, f.fp, f.format, f.variant, fmtSize(f.size_kb * 1024)].filter(Boolean).map(esc).join(" · ");
      return '<label class="ugl-file' + (f.downloadable ? "" : " off") + '"><input type="radio" name="ugl-file" value="' + f.id + '"' + (f.id === d.fileId ? " checked" : "") + (f.downloadable ? "" : " disabled") + ">" +
        '<span class="fn">' + esc(f.name) + (f.local ? ' <span class="ugl-badge ok">已下载</span>' : "") + "</span>" +
        '<span class="fm">' + meta + (f.downloadable ? "" : "（不是扩散模型，不能放进 diffusion_models）") + "</span></label>";
    }).join("") || '<div class="ugl-status">这个版本没有文件</div>';
    html += '<div class="ugl-sec">保存到</div><select data-folder="1">' +
      folders.map(function (f) { return '<option value="' + esc(f) + '"' + (f === d.folder ? " selected" : "") + ">diffusion_models/" + esc(f) + "</option>"; }).join("") +
      '<option value=""' + (d.folder === "" ? " selected" : "") + ">diffusion_models（根目录）</option>" +
      '<option value="__new__">新建文件夹…</option></select>' +
      (file ? '<div class="ugl-status">→ ' + esc((d.folder ? d.folder + "/" : "") + file.name) + "（" + fmtSize(file.size_kb * 1024) + "）" + (file.sha256 ? "，下载后会做 SHA256 校验" : "") + "</div>" : "") +
      '<div class="ugl-actions"><button class="ugl-btn primary" data-a="dl"' + (!file || file.local ? " disabled" : "") + ">" + ICONS.download + "<span>" + (file && file.local ? "已下载" : "下载") + "</span></button>" +
      '<button class="ugl-btn" data-a="jobs">查看下载任务</button></div>' +
      (d.msg ? '<div class="' + (d.msgErr ? "ugl-err" : "ugl-status") + '">' + esc(d.msg) + "</div>" : "") +
      (cfg.api_key_set ? "" : '<div class="ugl-warn">还没设置 Civitai API Key，很多模型下载会被拒绝。<a href="#" data-go="settings">去设置</a></div>') +
      recommendHTML(remoteRecScope(m, v)) +
      '<div class="ugl-sec ugl-secrow"><span>作者说明 / Civitai 信息</span><button class="ugl-btn ugl-mini" data-ri="1">重新获取</button></div>' + remoteInfoHTML(m, v);
    detailEl.innerHTML = html;
    detailEl.querySelectorAll("[data-ri]").forEach(function (b) { b.onclick = function () { loadRemoteInfo(m, v, true); }; });
    bindInfo(detailEl, "R:" + m.id + ":" + v.id);
    bindRecommend(detailEl, remoteRecScope(m, v));
    loadRecommend(remoteRecScope(m, v));
    loadRemoteInfo(m, v, false);
    detailEl.querySelectorAll(".ugl-thumbs img").forEach(function (el) { el.onclick = function () { d.imgIdx = Number(el.dataset.i); renderDiscDetail(); }; });
    const big = detailEl.querySelector(".ugl-dprev img");
    if (big) { big.onclick = function () { d.unblur[m.id] = true; renderDiscDetail(); renderDiscGrid(); }; big.onerror = function () { big.remove(); }; }
    detailEl.querySelector("[data-v]").onchange = function (e) {
      pickVersion((m.versions || []).find(function (x) { return String(x.id) === e.target.value; }));
      renderDiscDetail();
    };
    detailEl.querySelectorAll('input[name="ugl-file"]').forEach(function (r) { r.onchange = function () { d.fileId = Number(r.value); renderDiscDetail(); }; });
    detailEl.querySelector("[data-folder]").onchange = function (e) {
      if (e.target.value === "__new__") {
        const name = (prompt("新文件夹名（放在 diffusion_models 下）：", "") || "").trim();
        if (name) d.folder = name;
      } else d.folder = e.target.value;
      renderDiscDetail();
    };
    bindWords(detailEl);
    detailEl.querySelector('[data-a="jobs"]').onclick = function () { setTab("downloads"); };
    const go = detailEl.querySelector("[data-go]");
    if (go) go.onclick = function (e) { e.preventDefault(); setTab("settings"); };
    const dl = detailEl.querySelector('[data-a="dl"]');
    dl.onclick = async function () {
      if (!file) return;
      dl.disabled = true;
      try {
        await postJSON("/online/download", { model: m, version_id: v.id, file_id: file.id, folder: d.folder });
        d.msg = "已加入下载任务：" + file.name; d.msgErr = false;
        showToast("已加入下载队列：" + file.name, "ok");
        pollJobs(true);
      } catch (e) { d.msg = e.message; d.msgErr = true; }
      renderDiscDetail();
    };
  }

  // ------------------------------------------------------------ downloads
  async function pollJobs() {
    try {
      const data = await getJSON("/online/downloads");
      const before = {};
      state.jobs.forEach(function (j) { before[j.id] = j.status; });
      state.jobs = data.jobs || [];
      state.jobs.forEach(function (j) { if (j.status === "completed" && before[j.id] && before[j.id] !== "completed") state.localDirty = true; });
    } catch (e) { /* ignore */ }
    const active = state.jobs.filter(function (j) { return ["queued", "downloading", "verifying"].indexOf(j.status) >= 0; }).length;
    const badge = $(".ugl-count");
    badge.style.display = active ? "" : "none";
    badge.textContent = active;
    if (state.tab === "downloads") renderDownloads();
    if (state.localDirty && state.tab === "local") { state.localDirty = false; load(true); }
  }
  state.jobTimer = setInterval(function () {
    state.tick++;
    const active = state.jobs.some(function (j) { return ["queued", "downloading", "verifying"].indexOf(j.status) >= 0; });
    if (active || state.tab === "downloads" || state.tick % 5 === 0) pollJobs();
  }, 1000);

  function renderDownloads() {
    if (state.tab !== "downloads") return;
    const jobs = state.jobs;
    let html = '<div class="ugl-job-top"><b style="font-size:15.5px;color:#f3f6fc">下载任务</b><span class="ugl-status">文件先下载为 .part，完成并校验通过后才改成正式文件名。</span>' +
      '<span style="flex:1"></span><button class="ugl-btn" data-a="clear">清除已结束</button></div>';
    if (!jobs.length) html += '<div class="ugl-empty">还没有下载任务。去「发现」里挑一个模型。</div>';
    jobs.forEach(function (j) {
      const pct = j.total ? Math.min(100, (j.progress || 0) * 100 / j.total) : 0;
      const remain = j.speed ? (j.total - j.progress) / j.speed : 0;
      let line = "";
      if (j.status === "downloading") line = fmtSize(j.progress) + " / " + fmtSize(j.total) + " · " + pct.toFixed(1) + "% · " + fmtSize(j.speed) + "/s · 剩余 " + fmtDur(remain);
      else if (j.status === "verifying") line = "下载完成，正在校验…";
      else if (j.status === "completed") line = fmtSize(j.progress) + (j.verified ? " · SHA256 校验通过" : " · Civitai 没给哈希，未校验") + (j.elapsed ? " · 用时 " + fmtDur(j.elapsed) : "");
      else if (j.status === "queued") line = "等待中（最多同时下载 2 个）";
      const isAct = j.status === "downloading" || j.status === "verifying";
      html += '<div class="ugl-job ' + esc(j.status) + '">' +
        '<div class="ugl-job-top"><b>' + esc(j.model_name) + "</b><span class=\"ugl-status\">" + esc(j.version_name) + "</span>" + (j.base_model ? '<span class="ugl-badge">' + esc(j.base_model) + "</span>" : "") +
        '<span class="ugl-badge' + (j.status === "completed" ? " ok" : (isAct ? " cur" : "")) + '">' + (STATUS_LABELS[j.status] || esc(j.status)) + "</span></div>" +
        '<div class="ugl-status">' + esc(j.file_name) + " → diffusion_models/" + esc(normPath(j.rel_name)) + "</div>" +
        (["downloading", "verifying", "completed"].indexOf(j.status) >= 0 ? '<div class="ugl-bar' + (isAct ? " anim" : "") + '"><div style="width:' + (j.status === "downloading" ? pct : 100) + '%"></div></div>' : "") +
        (line ? '<div class="ugl-status">' + line + "</div>" : "") +
        (j.error ? '<div class="ugl-err">' + esc(j.error) + "</div>" : "") +
        '<div class="ugl-actions">' +
        (["queued", "downloading", "verifying"].indexOf(j.status) >= 0 ? '<button class="ugl-btn danger" data-j="cancel" data-id="' + j.id + '">取消</button>' : "") +
        (["failed", "cancelled"].indexOf(j.status) >= 0 ? '<button class="ugl-btn" data-j="retry" data-id="' + j.id + '">重试</button>' : "") +
        (j.error_reason === "auth" ? '<button class="ugl-btn primary" data-j="settings">去设置 API Key</button>' : "") +
        (j.status === "completed" ? '<button class="ugl-btn primary" data-j="show" data-id="' + j.id + '">在本地库查看</button>' : "") +
        (["completed", "failed", "cancelled"].indexOf(j.status) >= 0 ? '<button class="ugl-btn" data-j="remove" data-id="' + j.id + '">移除记录</button>' : "") +
        (j.model_url ? '<a class="ugl-status" style="align-self:center" href="' + esc(j.model_url) + '" target="_blank" rel="noopener">Civitai 页面</a>' : "") +
        "</div></div>";
    });
    pageEl.innerHTML = html;
    pageEl.querySelector('[data-a="clear"]').onclick = function () { postJSON("/online/download/remove", { finished: true }).then(function (r) { state.jobs = r.jobs || []; renderDownloads(); }).catch(alertErr); };
    pageEl.querySelectorAll("[data-j]").forEach(function (b) {
      b.onclick = function () {
        const a = b.dataset.j, id = b.dataset.id;
        if (a === "settings") return setTab("settings");
        if (a === "show") {
          const j = state.jobs.find(function (x) { return x.id === id; });
          state.localDirty = false; state.query = ""; setTab("local"); load(true, normPath(j.rel_name));
          return;
        }
        postJSON("/online/download/" + a, { id: id }).then(function (r) { state.jobs = r.jobs || []; renderDownloads(); }).catch(alertErr);
      };
    });
  }

  // ------------------------------------------------------------ settings
  function renderSettings() {
    if (state.tab !== "settings") return;
    const cfg = state.cfg || {};
    const keyState = cfg.api_key_set ? (cfg.api_key_source === "anima_tools" ? "已设置（沿用 Anima Tools 里保存的 Key；在这里填一个就改用本插件自己的）" : "已设置（本插件保存的）") : "未设置";
    pageEl.innerHTML =
      '<div class="ugl-set">' +
      '<div class="ugl-set-card"><h3>Civitai API Key</h3>' +
      '<div class="ugl-status">状态：' + esc(keyState) + "</div>" +
      '<div class="ugl-field"><label for="ugl-key">新的 API Key</label><div class="row"><input id="ugl-key" type="password" class="ugl-key" autocomplete="off" placeholder="留空就是不修改">' +
      '<button class="ugl-btn primary" data-s="save">保存</button><button class="ugl-btn" data-s="test">测试</button>' +
      (cfg.api_key_source === "own" ? '<button class="ugl-btn danger" data-s="clear">删除本插件的 Key</button>' : "") + "</div></div>" +
      '<div class="ugl-status">生成方法：登录 <a href="https://civitai.com/user/account" target="_blank" rel="noopener">Civitai 账号设置</a> → API Keys → Add API key。' +
      "Key 只保存在本机 <code>" + esc(cfg.config_file || "user/unet_gallery_loader/config.json") + "</code>，界面不会再显示它。</div></div>" +
      '<div class="ugl-set-card"><h3>站点与内容</h3>' +
      '<div class="ugl-field"><label for="ugl-site">搜索和下载用</label><select id="ugl-site" data-s="site">' + (cfg.sites || []).map(function (s) { return '<option value="' + s.id + '"' + (cfg.site === s.id ? " selected" : "") + ">" + esc(s.label) + "</option>"; }).join("") + "</select></div>" +
      '<label class="ugl-check"><input type="checkbox" data-s="nsfw"' + (cfg.allow_nsfw ? " checked" : "") + "> 显示 NSFW 模型和图片（关掉时搜索只返回 SFW 内容）</label>" +
      '<label class="ugl-check"><input type="checkbox" data-s="preview"' + (cfg.save_preview !== false ? " checked" : "") + "> 下载完成后自动保存一张预览图</label>" +
      '<div class="ugl-status">下载的文件放在 diffusion_models 下你选的子文件夹里。Civitai 信息存在 user/unet_gallery_loader，不写模型文件夹。</div></div>' +
      '<div class="ugl-set-card"><h3>AI 推荐参数</h3>' +
      '<div class="ugl-status">提取时把当前模型页面交给 AI，提示词是：根据页面提取该模型的推荐参数设置。插件接收输出并保存字段。</div>' +
      '<div class="ugl-field"><label for="ugl-ai-provider">来源</label><select id="ugl-ai-provider" data-ai="provider">' +
      '<option value="auto"' + ((cfg.ai_provider || "auto") === "auto" ? " selected" : "") + ">自动：API 可用就用 API，否则用 llama / Ollama / 本地模型</option>" +
      '<option value="api"' + (cfg.ai_provider === "api" ? " selected" : "") + ">只用 API</option>" +
      '<option value="llama"' + (cfg.ai_provider === "llama" ? " selected" : "") + ">只用 llama</option>" +
      '<option value="ollama"' + (cfg.ai_provider === "ollama" ? " selected" : "") + ">只用 Ollama</option>" +
      '<option value="local"' + (cfg.ai_provider === "local" ? " selected" : "") + ">只用本地 GGUF</option></select></div>" +
      '<div class="ugl-status">当前实际使用：' + esc(({ local: "本地模型", llama: "llama", ollama: "Ollama", api: "API" }[cfg.ai_using] || "API") + (cfg.ai_using === "local" ? (cfg.ai_local_model ? "，" + cfg.ai_local_model : "") : (cfg.ai_model ? "，" + cfg.ai_model : ""))) + "</div>" +
      '<div class="ugl-field"><label for="ugl-ai-url">接口地址</label><input id="ugl-ai-url" type="text" class="ugl-ai-url" placeholder="' + esc(cfg.ai_provider === "llama" ? "http://127.0.0.1:9931" : (cfg.ai_provider === "ollama" ? "http://127.0.0.1:11434" : "https://api.deepseek.com/v1 或 http://127.0.0.1:1234/v1")) + '" value="' + esc(cfg.ai_base_url || "") + '"></div>' +
      '<div class="ugl-field"><label for="ugl-ai-model">模型名</label><div class="row"><input id="ugl-ai-model" type="text" class="ugl-ai-model" placeholder="从接口获取后选择，或手动填写" value="' + esc(cfg.ai_model || "") + '">' +
      '<button class="ugl-btn" data-ai="models">获取可用模型</button></div>' +
      ((state.aiModels || []).length ? '<select id="ugl-ai-model-list" data-ai="model-list">' + state.aiModels.map(function (n) { return '<option value="' + esc(n) + '"' + (cfg.ai_model === n ? " selected" : "") + ">" + esc(n) + "</option>"; }).join("") + "</select>" : "") +
      (state.aiModelsMsg ? '<div class="ugl-status">' + esc(state.aiModelsMsg) + "</div>" : "") + "</div>" +
      '<div class="ugl-field"><label for="ugl-ai-key">API Key</label><div class="row"><input id="ugl-ai-key" type="password" class="ugl-ai-key" autocomplete="off" placeholder="' + (cfg.ai_api_key_set ? "已保存，留空就是不修改" : "本机接口可以不填") + '">' +
      '<button class="ugl-btn primary" data-ai="save">保存 AI 设置</button><button class="ugl-btn" data-ai="test">测试</button>' +
      (cfg.ai_api_key_set ? '<button class="ugl-btn danger" data-ai="clear">删除 AI Key</button>' : "") + "</div></div>" +
      '<div class="ugl-field"><label for="ugl-ai-local">本地 GGUF</label><select id="ugl-ai-local" data-ai="local">' +
      ((cfg.ai_local_models || []).length ? (cfg.ai_local_models || []).map(function (n) { return '<option value="' + esc(n) + '"' + (cfg.ai_local_model === n ? " selected" : "") + ">" + esc(n) + "</option>"; }).join("") : '<option value="">models/LLM 里没有 .gguf</option>') +
      "</select></div>" +
      '<div class="ugl-status">llama 默认找 127.0.0.1:9931 和 8080，Ollama 默认找 127.0.0.1:11434。本地 GGUF 仍只读 models/LLM。' + (cfg.ai_llama_available ? "" : " 当前环境没有 llama_cpp，本地 GGUF 不可用。") + " Key 只保存在本机，界面不会再显示。</div></div>" +
      (state.settingsMsg ? '<div class="' + (state.settingsErr ? "ugl-err" : "ugl-status-ok") + '" style="font-size:13px">' + esc(state.settingsMsg) + "</div>" : "") +
      "</div>";
    const keyEl = pageEl.querySelector(".ugl-key");
    const msg = function (t, isErr) { state.settingsMsg = t; state.settingsErr = !!isErr; renderSettings(); };
    pageEl.querySelector('[data-s="save"]').onclick = async function () {
      const k = keyEl.value.trim();
      if (!k) return msg("没有输入新的 Key", true);
      try { state.cfg = await postJSON("/online/config", { civitai_api_key: k }); keyEl.value = ""; msg("已保存。正在测试…"); const t = await getJSON("/online/test-key"); msg(t.message, !t.ok); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-s="test"]').onclick = async function () {
      msg("正在测试…");
      try { const t = await getJSON("/online/test-key"); msg(t.message, !t.ok); } catch (e) { msg(e.message, true); }
    };
    const clr = pageEl.querySelector('[data-s="clear"]');
    if (clr) clr.onclick = async function () {
      const ok = await confirmDialog("删除 API Key", ["<div>确定删除本插件保存的 Civitai API Key 吗？</div>"], "删除");
      if (!ok) return;
      try { state.cfg = await postJSON("/online/config", { clear_api_key: true }); msg("已删除"); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-s="site"]').onchange = async function (e) { await saveCfg({ site: e.target.value }); state.disc.loaded = false; msg("已切换站点"); };
    pageEl.querySelector('[data-s="nsfw"]').onchange = async function (e) { await saveCfg({ allow_nsfw: e.target.checked }); state.disc.loaded = false; msg("已保存"); };
    pageEl.querySelector('[data-s="preview"]').onchange = async function (e) { await saveCfg({ save_preview: e.target.checked }); msg("已保存"); };
    const aiSave = async function (extra) {
      const patch = Object.assign({
        ai_provider: pageEl.querySelector('[data-ai="provider"]').value,
        ai_base_url: pageEl.querySelector(".ugl-ai-url").value.trim(),
        ai_model: pageEl.querySelector(".ugl-ai-model").value.trim(),
        ai_local_model: pageEl.querySelector('[data-ai="local"]').value
      }, extra || {});
      const key = pageEl.querySelector(".ugl-ai-key").value.trim();
      if (key) patch.ai_api_key = key;
      state.cfg = await postJSON("/online/config", patch);
    };
    pageEl.querySelector('[data-ai="save"]').onclick = async function () {
      try { await aiSave(); msg("AI 设置已保存"); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-ai="test"]').onclick = async function () {
      msg("正在测试 AI…");
      try { await aiSave(); const t = await getJSON("/ai/test"); msg(t.message, !t.ok); } catch (e) { msg(e.message, true); }
    };
    const aiClr = pageEl.querySelector('[data-ai="clear"]');
    if (aiClr) aiClr.onclick = async function () {
      try { state.cfg = await postJSON("/online/config", { clear_ai_api_key: true }); msg("已删除 AI Key"); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-ai="provider"]').onchange = async function () {
      const provider = pageEl.querySelector('[data-ai="provider"]').value;
      const urlEl = pageEl.querySelector(".ugl-ai-url");
      const url = urlEl.value.trim();
      if (provider === "llama" && (!url || /^https:\/\//i.test(url) || /11434/.test(url))) urlEl.value = "http://127.0.0.1:9931";
      if (provider === "ollama" && (!url || /^https:\/\//i.test(url) || /9931|8080/.test(url))) urlEl.value = "http://127.0.0.1:11434";
      try { await aiSave(); msg("已切换 AI 来源"); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-ai="models"]').onclick = async function () {
      msg("正在获取可用模型…");
      try {
        const provider = pageEl.querySelector('[data-ai="provider"]').value;
        const body = {
          ai_provider: provider,
          ai_base_url: pageEl.querySelector(".ugl-ai-url").value.trim()
        };
        const key = pageEl.querySelector(".ugl-ai-key").value.trim();
        if (key) body.ai_api_key = key;
        const r = await postJSON("/ai/models", body);
        state.aiModels = r.models || [];
        state.aiModelsMsg = r.message || "";
        if (r.base_url && (provider === "llama" || provider === "ollama")) pageEl.querySelector(".ugl-ai-url").value = r.base_url;
        if (state.aiModels.length && state.aiModels.indexOf(pageEl.querySelector(".ugl-ai-model").value.trim()) < 0) {
          pageEl.querySelector(".ugl-ai-model").value = state.aiModels[0];
        }
        await aiSave();
        msg(r.message || (r.ok ? "已获取模型列表" : "没有拿到模型"), !r.ok);
      } catch (e) { msg(e.message, true); }
    };
    const modelList = pageEl.querySelector('[data-ai="model-list"]');
    if (modelList) modelList.onchange = async function () {
      pageEl.querySelector(".ugl-ai-model").value = modelList.value;
      try { await aiSave(); msg("已选择模型：" + modelList.value); } catch (e) { msg(e.message, true); }
    };
    pageEl.querySelector('[data-ai="local"]').onchange = async function () { try { await aiSave(); msg("已选择本地模型"); } catch (e) { msg(e.message, true); } };
  }

  setTab("local");
  load(false);
  loadConfig().then(function () { if (state.tab === "local") renderDetail(); else if (state.tab === "settings") renderSettings(); });
  pollJobs();
  getJSON("/civitai/batch/status").then(function (snap) {
    if (snap && (snap.running || snap.summary)) {
      state.batch = snap;
      batchBtn.disabled = !!snap.running;
      if (snap.running) startBatchPolling();
      if (state.tab === "local") renderGrid();
    }
  }).catch(function () {});
  setTimeout(function () { qEl.focus(); }, 30);
}

// ---------------------------------------------------------------- uploader info (Civitai descriptions, sample settings)
const DESC_TAGS = new Set(["p", "br", "strong", "b", "em", "i", "u", "s", "a", "ul", "ol", "li", "pre", "code", "blockquote",
  "h1", "h2", "h3", "h4", "h5", "h6", "hr", "table", "thead", "tbody", "tr", "td", "th", "img", "details", "summary", "span", "div"]);
const DESC_DROP = new Set(["script", "style", "iframe", "object", "embed", "form", "input", "button", "textarea", "select", "svg", "math", "link", "meta", "noscript", "template", "video", "audio", "source"]);

function safeUrl(u, allowDataImg) {
  u = String(u || "").trim().replace(/[\u0000-\u001f\u007f\s]+/g, "");
  if (/^https?:\/\//i.test(u)) return u;
  if (/^\/\//.test(u)) return "https:" + u;
  if (allowDataImg && /^data:image\/(png|jpe?g|gif|webp);base64,/i.test(u)) return u;
  return "";
}

function sanitizeHtml(html) {
  const raw = String(html || "").trim();
  if (!raw) return "";
  const doc = new DOMParser().parseFromString(raw, "text/html");
  const walk = function (node) {
    if (node.nodeType === Node.TEXT_NODE) return esc(node.textContent || "");
    if (node.nodeType !== Node.ELEMENT_NODE) return "";
    const tag = node.tagName.toLowerCase();
    if (DESC_DROP.has(tag)) return "";
    const children = Array.from(node.childNodes).map(walk).join("");
    if (!DESC_TAGS.has(tag)) return children;
    if (tag === "br" || tag === "hr") return "<" + tag + ">";
    if (tag === "a") {
      const href = safeUrl(node.getAttribute("href"), false);
      return href ? '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer nofollow">' + (children || esc(href)) + "</a>" : children;
    }
    if (tag === "img") {
      const src = safeUrl(node.getAttribute("src"), true);
      return src ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(src) + '" alt="' + esc(node.getAttribute("alt") || "") + '">' : "";
    }
    return "<" + tag + ">" + children + "</" + tag + ">";
  };
  return Array.from(doc.body.childNodes).map(walk).join("").trim();
}

function copyText(t) { if (navigator.clipboard) navigator.clipboard.writeText(t).catch(function () {}); }

function descBlock(title, html, key) {
  const clean = sanitizeHtml(html);
  return '<details class="ugl-desc" open data-desc="' + esc(key) + '"><summary>' + esc(title) + "</summary>" +
    '<div class="ugl-desc-body">' + (clean || '<span class="ugl-status">作者没有写。</span>') + "</div></details>";
}

function summaryHTML(list) {
  if (!list || !list.length) return "";
  let html = '<div class="ugl-sec">样图常用参数（' + list[0].count + ' 张样图里统计）</div><div class="ugl-kv">';
  list.forEach(function (f) {
    html += '<span class="k">' + esc(f.label) + '</span><span class="v">' + f.values.map(function (x) {
      return esc(x.value) + (f.values.length > 1 || x.count < f.count ? ' <small class="ugl-cnt">×' + x.count + "</small>" : "");
    }).join("，") + "</span>";
  });
  return html + "</div>";
}

function samplesHTML(samples) {
  if (!samples || !samples.length) return "";
  let html = '<div class="ugl-sec">样图（点一张看它的提示词和参数）</div><div class="ugl-samples">';
  samples.forEach(function (s, i) {
    html += '<img data-si="' + i + '" loading="lazy" referrerpolicy="no-referrer" src="' + esc(s.thumb) + '" title="' +
      esc([s.sampler, s.steps ? s.steps + " 步" : "", s.cfg ? "CFG " + s.cfg : "", s.size || ""].filter(Boolean).join(" · ")) + '">';
  });
  html += "</div>";
  return html;
}

function sampleDetailHTML(s) {
  if (!s) return "";
  const kv = [["采样器", s.sampler], ["调度器", s.scheduler], ["步数", s.steps], ["CFG", s.cfg], ["Clip skip", s.clip_skip],
    ["尺寸", s.size], ["种子", s.seed], ["降噪强度", s.denoise], ["Shift", s.shift]].filter(function (x) { return x[1] !== undefined && x[1] !== null && x[1] !== ""; });
  let html = '<div class="ugl-sample-detail"><img loading="lazy" referrerpolicy="no-referrer" src="' + esc(s.large) + '">';
  if (kv.length) html += '<div class="ugl-kv">' + kv.map(function (x) { return '<span class="k">' + x[0] + '</span><span class="v">' + esc(x[1]) + "</span>"; }).join("") + "</div>";
  else if (!s.has_meta) html += '<div class="ugl-status">这张样图没有公开生成参数。</div>';
  if (s.prompt) html += '<div class="ugl-prompt-head"><span>提示词</span><button class="ugl-btn ugl-mini" data-copy="' + esc(s.prompt) + '">复制</button></div><pre class="ugl-prompt">' + esc(s.prompt) + "</pre>";
  if (s.negative) html += '<div class="ugl-prompt-head"><span>负面提示词</span><button class="ugl-btn ugl-mini" data-copy="' + esc(s.negative) + '">复制</button></div><pre class="ugl-prompt">' + esc(s.negative) + "</pre>";
  return html + "</div>";
}

function infoHTML(d, scope, transCtx) {
  if (!d) return "";
  const ctx = transCtx || {};
  const tr = ctx.tr;
  const trData = tr && tr.data ? tr.data : null;
  const useZh = !!(trData && !ctx.showOrig);
  let html = '<div class="ugl-kv">' +
    '<span class="k">模型</span><span class="v">' + esc(d.model_name || "-") + "</span>" +
    '<span class="k">版本</span><span class="v">' + esc(d.version_name || "-") + "</span>" +
    '<span class="k">作者</span><span class="v">' + esc(d.creator || "-") + "</span>" +
    '<span class="k">底模</span><span class="v">' + esc(d.base_model || "-") + (d.base_model_type ? " · " + esc(d.base_model_type) : "") + "</span>" +
    '<span class="k">类型</span><span class="v">' + esc(d.type || "-") + "</span>" +
    '<span class="k">发布</span><span class="v">' + esc(d.published_at || d.created_at || "-") + (d.updated_at && d.updated_at !== d.published_at ? "（更新 " + esc(d.updated_at) + "）" : "") + "</span>" +
    '<span class="k">数据</span><span class="v" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><span class="ugl-stat">' + ICONS.dlMini + fmtCount(d.stats && d.stats.downloads) + '</span><span class="ugl-stat">' + ICONS.likeMini + fmtCount(d.stats && d.stats.likes) + "</span>" + (d.stats && d.stats.comments ? '<span class="ugl-stat">' + ICONS.chatMini + fmtCount(d.stats.comments) + "</span>" : "") + "</span>";
  if (d.tags && d.tags.length) html += '<span class="k">标签</span><span class="v ugl-tags">' + d.tags.map(function (t) { return "<span>" + esc(t) + "</span>"; }).join("") + "</span>";
  if (d.url) html += '<span class="k">链接</span><span class="v"><a href="' + esc(d.url) + '" target="_blank" rel="noopener">在 Civitai 打开</a></span>';
  html += "</div>";
  if (d.trained_words && d.trained_words.length) {
    html += '<div class="ugl-status">触发词（点击复制）</div><div class="ugl-words">' + d.trained_words.map(function (w) { return '<span data-w="' + esc(w) + '">' + esc(w) + "</span>"; }).join("") + "</div>";
  }
  const mine = (d.files || []).find(function (f) { return f.this_file; });
  if (mine) html += '<div class="ugl-status">本机这个文件：' + esc([mine.name, mine.fp, mine.format, fmtSize(mine.size)].filter(Boolean).join(" · ")) + "</div>";
  if (d.files && d.files.length > (mine ? 1 : 0)) {
    html += '<details class="ugl-desc"><summary>这个版本的全部文件（' + d.files.length + '）</summary><div class="ugl-desc-body">' +
      d.files.map(function (f) { return '<div class="ugl-status">' + (f.this_file ? "▸ " : "") + esc([f.name, f.type, f.fp, f.format, fmtSize(f.size)].filter(Boolean).join(" · ")) + "</div>"; }).join("") + "</div></details>";
  }
  const hasTrans = !!((d.model_description && /[A-Za-z]/.test(d.model_description)) ||
                      (d.version_description && /[A-Za-z]/.test(d.version_description)) ||
                      (d.settings && typeof d.settings === "object" && Object.keys(d.settings).length));
  if (hasTrans && ctx.tk) {
    const statusText = tr && tr.loading ? "正在翻译作者说明与推荐设置…" :
                       tr && tr.error && !trData ? "翻译失败：" + tr.error :
                       trData ? (trData.cached ? "已显示中文译文（本地缓存）" : "已翻译为中文") : "准备翻译…";
    html += '<div class="ugl-trans-bar"><span class="ugl-trans-lbl">' + ICONS.translate + "<span>" + esc(useZh ? statusText : (tr && tr.loading ? statusText : "当前显示原文")) + "</span></span>" +
      '<div class="ugl-trans-acts">' +
      '<button class="ugl-btn ugl-mini' + (useZh ? " mini-on" : "") + '" data-tr-toggle="' + esc(ctx.tk) + '" data-tr-mode="zh"' + (!trData ? " disabled" : "") + ">译文</button>" +
      '<button class="ugl-btn ugl-mini' + (!useZh ? " mini-on" : "") + '" data-tr-toggle="' + esc(ctx.tk) + '" data-tr-mode="orig">原文</button>' +
      '<button class="ugl-btn ugl-mini" data-tr-redo="1"' + (tr && tr.loading ? " disabled" : "") + ">重译</button>" +
      "</div></div>";
  }
  const showSettings = useZh && trData.settings_zh ? trData.settings_zh : d.settings;
  if (showSettings && typeof showSettings === "object" && Object.keys(showSettings).length) {
    html += '<div class="ugl-sec">作者推荐设置</div><div class="ugl-kv">' +
      Object.keys(showSettings).map(function (k) {
        const val = showSettings[k];
        return '<span class="k">' + esc(k) + '</span><span class="v">' + esc(typeof val === "object" ? JSON.stringify(val) : val) + "</span>";
      }).join("") + "</div>";
  }
  const modelDesc = useZh && trData.model_description_zh ? trData.model_description_zh : d.model_description;
  const verDesc = useZh && trData.version_description_zh ? trData.version_description_zh : d.version_description;
  html += descBlock(useZh ? "模型介绍（作者 · 中文译文）" : "模型介绍（作者）", modelDesc, "model");
  if (verDesc) html += descBlock(useZh ? "版本说明（About this version · 中文译文）" : "版本说明（About this version）", verDesc, "version");
  html += summaryHTML(d.sample_summary);
  html += samplesHTML(d.samples, scope);
  if (d.errors && d.errors.length) html += '<div class="ugl-warn">' + d.errors.map(esc).join("<br>") + (d.have_model ? "（显示的是之前缓存的内容）" : "") + "</div>";
  if (d.fetched_at) html += '<div class="ugl-status">信息缓存于 ' + fmtTime(d.fetched_at) + "，断网也能看。</div>";
  return html;
}

// ---------------------------------------------------------------- Canvas Node Mini-Card Widget
function mountNodeCard(node) {
  injectStyles();
  const widget = (node.widgets || []).find(function (w) { return w.name === "unet_name"; });

  const el = document.createElement("div");
  el.className = "ugl-node-card";
  el.innerHTML =
    '<div class="ugl-nc-thumb" title="点击打开模型库">' + ICONS.image + "</div>" +
    '<div class="ugl-nc-info">' +
    '<div class="ugl-nc-name">未选择模型</div>' +
    '<div class="ugl-nc-meta"></div>' +
    "</div>" +
    '<a class="ugl-nc-civ" target="_blank" rel="noopener" style="display:none" title="在 Civitai 打开此模型"><span>C站</span>' + ICONS.external + "</a>" +
    '<button type="button" class="ugl-nc-btn">' + ICONS.grid + "<span>模型库</span></button>";

  const thumbEl = el.querySelector(".ugl-nc-thumb");
  const nameEl = el.querySelector(".ugl-nc-name");
  const metaEl = el.querySelector(".ugl-nc-meta");
  const civEl = el.querySelector(".ugl-nc-civ");
  const btnEl = el.querySelector(".ugl-nc-btn");
  civEl.addEventListener("click", function (e) { e.stopPropagation(); });

  let lastKey = "";
  function renderItem(key, item) {
    const cleanKey = normPath(key);
    const parts = cleanKey.split("/");
    const fileName = parts[parts.length - 1] || cleanKey;
    const shortTitle = (item && item.title) ? item.title : fileName.replace(/\.(safetensors|ckpt|pt|gguf|bin)$/i, "");
    const folder = (item && item.folder) ? item.folder : (parts.length > 1 ? parts.slice(0, -1).join("/") : "根目录");
    nameEl.textContent = shortTitle || "未选择模型";
    nameEl.title = cleanKey || "";

    const pills = [];
    if (folder) pills.push('<span class="ugl-nc-pill">' + esc(folder) + "</span>");
    if (item && item.format) pills.push('<span class="ugl-nc-pill accent">' + esc(item.format) + "</span>");
    if (item && item.size) pills.push('<span class="ugl-nc-pill">' + esc(fmtSize(item.size)) + "</span>");
    metaEl.innerHTML = pills.join("");

    const cUrl = civitaiUrlOf(item);
    if (cUrl) {
      civEl.href = cUrl;
      civEl.style.display = "inline-flex";
    } else {
      civEl.removeAttribute("href");
      civEl.style.display = "none";
    }
    const src = previewSrc(item);
    if (src) {
      thumbEl.innerHTML = '<img referrerpolicy="no-referrer" src="' + esc(src) + '">';
      const im = thumbEl.querySelector("img");
      if (im) im.onerror = function () { thumbEl.innerHTML = ICONS.image; };
    } else {
      thumbEl.innerHTML = ICONS.image;
    }
  }

  function refresh(forceItem) {
    const val = widget ? normPath(widget.value || "") : "";
    if (!val) {
      lastKey = "";
      renderItem("", null);
      return;
    }
    if (forceItem && normPath(forceItem.key) === val) {
      lastKey = val;
      renderItem(val, forceItem);
      return;
    }
    const cached = nodeItemCache.get(val);
    if (cached) {
      lastKey = val;
      renderItem(val, cached);
      return;
    }
    renderItem(val, null);
    if (val === lastKey) return;
    lastKey = val;
    getJSON("/item?name=" + encodeURIComponent(val))
      .then(function (item) {
        if (!item) return;
        nodeItemCache.set(val, item);
        if (widget && normPath(widget.value || "") === val) renderItem(val, item);
      })
      .catch(function () { /* keep fallback info */ });
  }

  const open = function (e) {
    if (e) { e.stopPropagation(); e.preventDefault(); }
    openManager(node, function (updated) { refresh(updated); });
  };
  btnEl.addEventListener("click", open);
  thumbEl.addEventListener("click", open);
  el.addEventListener("pointerdown", function (e) { e.stopPropagation(); });

  // Hook unet_name changes so < / > arrow switches update the thumbnail live
  if (widget && !widget.__uglHooked) {
    widget.__uglHooked = true;
    const origCb = widget.callback;
    widget.callback = function () {
      const res = origCb ? origCb.apply(this, arguments) : undefined;
      refresh();
      return res;
    };
  }

  const origConfigure = node.onConfigure;
  node.onConfigure = function () {
    const res = origConfigure ? origConfigure.apply(this, arguments) : undefined;
    setTimeout(function () { refresh(); }, 40);
    return res;
  };

  if (typeof node.addDOMWidget === "function") {
    const domW = node.addDOMWidget("ugl_card", "custom", el, {
      serialize: false,
      hideOnZoom: false,
      getValue: function () { return ""; },
      setValue: function () {}
    });
    if (domW) {
      domW.serialize = false;
      domW.computeSize = function (width) { return [Math.max(width || 320, 300), 80]; };
    }
    setTimeout(function () { refresh(); }, 60);
    return domW;
  }

  // Fallback for older LiteGraph environments without addDOMWidget
  const btn = node.addWidget("button", "打开模型库", null, open, { serialize: false });
  if (btn) btn.serialize = false;
  return btn;
}

app.registerExtension({
  name: "UNetGalleryLoader.Manager",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_CLASS) return;
    const orig = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = orig ? orig.apply(this, arguments) : undefined;
      mountNodeCard(this);
      if (Array.isArray(this.size) && this.size[0] < 380) {
        this.setSize && this.setSize([380, Math.max(this.size[1] || 0, 170)]);
      }
      return r;
    };
  }
});
