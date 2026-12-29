"""Lightweight, HTML-preserving Chinese translator with persistent disk caching for Civitai model info."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from html import escape, unescape
from html.parser import HTMLParser

from . import gallery_api as G

_CACHE_LOCK = threading.Lock()
_KEY_LOCKS: dict[str, threading.Lock] = {}
_SEP = "\n<<<UGL>>>\n"
_SEP_RE = re.compile(r"\s*<{2,3}\s*UGL\s*>{2,3}\s*", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_SKIP_TAGS = {"code", "pre", "script", "style"}
_URL_ONLY_RE = re.compile(r"^(https?://\S+|www\.\S+|[\d\s\.,:/×x\-+~%<>|=()]+)$", re.IGNORECASE)

SETTINGS_KEY_LABELS = {
    "sampler": "采样器",
    "sampler_name": "采样器",
    "scheduler": "调度器",
    "steps": "步数",
    "cfg": "CFG",
    "cfgscale": "CFG",
    "cfg_scale": "CFG",
    "guidance": "引导系数 (Guidance)",
    "clip_skip": "Clip Skip",
    "clipskip": "Clip Skip",
    "shift": "Shift",
    "denoise": "降噪强度",
    "denoising_strength": "降噪强度",
    "hires_fix": "高清修复",
    "hires_steps": "高清修复步数",
    "hires_upscale": "放大倍率",
    "upscaler": "放大器",
    "vae": "VAE",
    "resolution": "分辨率",
    "width": "宽度",
    "height": "高度",
    "size": "尺寸",
    "seed": "种子",
    "lora_weight": "LoRA 权重",
    "weight": "权重",
    "strength": "强度",
    "fps": "帧率",
    "frames": "帧数",
    "duration": "时长",
    "notes": "备注",
    "note": "备注",
    "tips": "提示",
    "recommended": "推荐设置",
}


def _cache_dir() -> str:
    d = os.path.join(G.data_dir(), "civitai_info", "trans_cache")
    os.makedirs(d, exist_ok=True)
    return d


def _key_lock(k: str) -> threading.Lock:
    with _CACHE_LOCK:
        return _KEY_LOCKS.setdefault(k, threading.Lock())


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()[:24]


def _is_mostly_chinese(text: str) -> bool:
    cjk = len(_CJK_RE.findall(text))
    lat = len(_LATIN_RE.findall(text))
    if cjk == 0:
        return False
    return cjk >= lat * 0.6 or (cjk >= 8 and lat == 0)


def _needs_translation(text: str) -> bool:
    s = text.strip()
    if not s or len(s) < 2:
        return False
    if _URL_ONLY_RE.match(s):
        return False
    if not _LATIN_RE.search(s):
        return False
    if _is_mostly_chinese(s):
        return False
    return True


def _polish_zh(text: str) -> str:
    # Fix awkward literal translations of diffusion parameters
    text = re.sub(r"(\d\s*[-–~～至到]\s*\d+|\d+)\s*步骤", r"\1 步", text)
    text = re.sub(r"步骤数?", "步数", text)
    text = re.sub(r"负面提示词?", "负面提示词", text)
    text = re.sub(r"剪辑跳过", "Clip Skip", text)
    text = re.sub(r"采样器类型", "采样器", text)
    return text


def _gt_translate(text: str, timeout: float = 10.0) -> str:
    url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode({
        "client": "gtx",
        "sl": "auto",
        "tl": "zh-CN",
        "dt": "t",
        "q": text,
    })
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return "".join(part[0] for part in (data[0] or []) if part and part[0])


def _translate_segments(segments: list[str]) -> list[str]:
    """Batch-translate a list of plain text segments preserving order."""
    if not segments:
        return []
    results = list(segments)
    todo_idx = [i for i, s in enumerate(segments) if _needs_translation(s)]
    if not todo_idx:
        return results

    # Pack into batches <= 1600 chars
    batches: list[list[int]] = []
    cur: list[int] = []
    cur_len = 0
    for idx in todo_idx:
        piece_len = len(segments[idx]) + len(_SEP)
        if cur and cur_len + piece_len > 1600:
            batches.append(cur)
            cur = [idx]
            cur_len = piece_len
        else:
            cur.append(idx)
            cur_len += piece_len
    if cur:
        batches.append(cur)

    for batch in batches:
        joined = _SEP.join(segments[i].strip() for i in batch)
        try:
            translated = _gt_translate(joined)
            parts = _SEP_RE.split(translated)
            if len(parts) == len(batch):
                for i, p in zip(batch, parts):
                    orig = segments[i]
                    lead = orig[:len(orig) - len(orig.lstrip())]
                    trail = orig[len(orig.rstrip()):]
                    results[i] = lead + _polish_zh(p.strip()) + trail
                continue
        except Exception:
            pass
        # Fallback: translate individually (bounded)
        for i in batch:
            try:
                orig = segments[i]
                lead = orig[:len(orig) - len(orig.lstrip())]
                trail = orig[len(orig.rstrip()):]
                t = _gt_translate(orig.strip())
                results[i] = lead + _polish_zh(t.strip()) + trail
            except Exception:
                results[i] = segments[i]
    return results


class _HtmlCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tokens: list[tuple[str, str]] = []  # ("tag", raw) | ("text", text) | ("raw", text)
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in _SKIP_TAGS:
            self.skip_depth += 1
        self.tokens.append(("tag", self.get_starttag_text() or f"<{tag}>"))

    def handle_startendtag(self, tag, attrs):
        self.tokens.append(("tag", self.get_starttag_text() or f"<{tag}/>"))

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in _SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
        self.tokens.append(("tag", f"</{tag}>"))

    def handle_data(self, data):
        if self.skip_depth > 0:
            self.tokens.append(("raw", data))
        else:
            self.tokens.append(("text", data))

    def handle_entityref(self, name):
        self.tokens.append(("text" if self.skip_depth == 0 else "raw", f"&{name};"))

    def handle_charref(self, name):
        self.tokens.append(("text" if self.skip_depth == 0 else "raw", f"&#{name};"))


def translate_html(html: str) -> str:
    raw = str(html or "").strip()
    if not raw:
        return ""
    if not _LATIN_RE.search(re.sub(r"<[^>]+>", "", raw)):
        return raw
    parser = _HtmlCollector()
    parser.feed(raw)
    parser.close()

    # Merge adjacent text tokens so entities like &amp; / &#39; stay inside sentences
    merged: list[tuple[str, str]] = []
    for kind, val in parser.tokens:
        if kind == "text" and merged and merged[-1][0] == "text":
            merged[-1] = ("text", merged[-1][1] + val)
        else:
            merged.append((kind, val))

    text_indices = []
    text_values = []
    for i, (kind, val) in enumerate(merged):
        if kind == "text":
            decoded = unescape(val)
            if _needs_translation(decoded):
                text_indices.append(i)
                text_values.append(decoded)

    if not text_values:
        return raw

    translated = _translate_segments(text_values)
    for idx, tval in zip(text_indices, translated):
        merged[idx] = ("text", escape(tval, quote=False))

    return "".join(val for _, val in merged)


def translate_settings(settings):
    if not isinstance(settings, dict) or not settings:
        return settings
    out = {}
    for k, v in settings.items():
        lk = str(k).lower().strip()
        label = SETTINGS_KEY_LABELS.get(lk, k)
        if isinstance(v, str) and _needs_translation(v) and len(v) > 12:
            v = _translate_segments([v])[0]
        elif isinstance(v, dict):
            v = translate_settings(v)
        out[label] = v
    return out


def translate_info_payload(payload: dict) -> dict:
    model_desc = str(payload.get("model_description") or "")
    version_desc = str(payload.get("version_description") or "")
    settings = payload.get("settings")
    force = bool(payload.get("force"))
    cache_hint = str(payload.get("cache_key") or "")

    sig_src = json.dumps({"m": model_desc, "v": version_desc, "s": settings, "k": cache_hint}, ensure_ascii=False, sort_keys=True)
    hkey = _hash_key(sig_src)
    cpath = os.path.join(_cache_dir(), f"{hkey}.json")

    with _key_lock(hkey):
        if not force and os.path.isfile(cpath):
            cached = G._read_json(cpath)
            if cached and isinstance(cached, dict):
                cached["cached"] = True
                return cached

        if not (model_desc.strip() or version_desc.strip() or settings):
            return {"model_description_zh": "", "version_description_zh": "", "settings_zh": settings, "cached": False, "skipped": True}

        t0 = time.time()
        m_zh = translate_html(model_desc) if model_desc else ""
        v_zh = translate_html(version_desc) if version_desc else ""
        s_zh = translate_settings(settings) if isinstance(settings, dict) else settings

        result = {
            "model_description_zh": m_zh,
            "version_description_zh": v_zh,
            "settings_zh": s_zh,
            "translated_at": int(time.time()),
            "elapsed": round(time.time() - t0, 2),
            "cached": False,
        }
        G._write_json(cpath, result)
        return result


def register_routes(routes, prefix: str) -> None:
    import asyncio
    from aiohttp import web

    async def translate_api(request):
        try:
            body = await request.json()
            res = await asyncio.to_thread(translate_info_payload, body or {})
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    routes.post(f"{prefix}/civitai/translate")(translate_api)
