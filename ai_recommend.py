"""Ask an AI to read the model page and extract recommended generation settings.

The gallery caches the Civitai page (description, version notes, author settings, sample params).
Settings can point at an OpenAI-compatible API. When that is empty, or the user picks the local
model, the same prompt goes to a GGUF in models/LLM. The parsed fields are stored so the UI can
choose whether to show them.
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from html import unescape

from . import gallery_api as G

FIELD_LABELS = (
    ("sampler", "采样器"),
    ("scheduler", "调度器"),
    ("steps", "步数"),
    ("cfg", "CFG"),
    ("clip_skip", "Clip Skip"),
    ("shift", "Shift"),
    ("denoise", "降噪强度"),
    ("resolution", "分辨率"),
    ("width", "宽度"),
    ("height", "高度"),
    ("vae", "VAE"),
    ("clip", "文本编码器"),
    ("lora", "LoRA"),
    ("trigger_words", "触发词"),
    ("negative_prompt", "负面提示词"),
    ("notes", "备注"),
)
FIELD_KEYS = tuple(k for k, _ in FIELD_LABELS)
FIELD_ALIASES = {
    "sampler": ("sampler", "sampler_name", "采样器"),
    "scheduler": ("scheduler", "schedule", "调度器"),
    "steps": ("steps", "step", "步数"),
    "cfg": ("cfg", "cfg_scale", "cfgscale", "guidance", "CFG"),
    "clip_skip": ("clip_skip", "clipskip", "Clip Skip"),
    "shift": ("shift", "Shift"),
    "denoise": ("denoise", "denoising_strength", "降噪强度"),
    "resolution": ("resolution", "size", "分辨率", "尺寸"),
    "width": ("width", "宽度"),
    "height": ("height", "高度"),
    "vae": ("vae", "VAE"),
    "clip": ("clip", "text_encoder", "text encoder", "文本编码器"),
    "lora": ("lora", "loras", "LoRA"),
    "trigger_words": ("trigger_words", "trained_words", "triggers", "触发词"),
    "negative_prompt": ("negative_prompt", "negative", "负面提示词"),
    "notes": ("notes", "note", "备注", "说明"),
}

SYSTEM_PROMPT = (
    "你是模型参数提取助手。任务：根据用户给出的模型页面内容，提取该模型的推荐参数设置。\n"
    "规则：\n"
    "1. 只提取页面里明确写出、或样图参数里反复出现的设置。\n"
    "2. 页面没有写的字段必须填空字符串，禁止猜测或补全常见默认值。\n"
    "3. 数值和名称保持页面原文，例如 steps 写成 8-12，sampler 写成 euler。\n"
    "4. 只输出一个 JSON 对象，不要 Markdown，不要解释，不要思考过程。\n"
    "JSON 字段固定为：\n"
    '{"sampler":"","scheduler":"","steps":"","cfg":"","clip_skip":"","shift":"","denoise":"",'
    '"resolution":"","width":"","height":"","vae":"","clip":"","lora":"","trigger_words":"",'
    '"negative_prompt":"","notes":""}'
)

_lock = threading.RLock()
_jobs: dict[str, dict] = {}
_llm = None
_llm_path = ""
_llm_lock = threading.Lock()


def _dir() -> str:
    d = os.path.join(G.data_dir(), "ai_recommend")
    os.makedirs(d, exist_ok=True)
    return d


def local_key(name: str) -> str:
    return "local:" + hashlib.sha1(G.norm_name(name).encode("utf-8")).hexdigest()


def remote_key(model_id, version_id) -> str:
    return f"remote:{int(model_id)}:{int(version_id or 0)}"


def _record_path(key: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._:-]+", "_", key)[:120]
    return os.path.join(_dir(), safe.replace(":", "_") + ".json")


def _raw_config() -> dict:
    return G._read_json(os.path.join(G.data_dir(), "config.json"))


def llm_dir() -> str:
    import folder_paths
    return os.path.join(folder_paths.models_dir, "LLM")


def list_local_models() -> list[str]:
    root = llm_dir()
    if not os.path.isdir(root):
        return []
    names = []
    for fn in sorted(os.listdir(root)):
        low = fn.lower()
        if low.endswith(".gguf") and "mmproj" not in low:
            names.append(fn)
    return names


def llama_available() -> bool:
    try:
        import llama_cpp  # noqa: F401
        return True
    except Exception:
        return False


def ai_config() -> dict:
    raw = _raw_config()
    models = list_local_models()
    provider = raw.get("ai_provider") if raw.get("ai_provider") in ("auto", "api", "local") else "auto"
    local_model = str(raw.get("ai_local_model") or "").strip()
    if local_model not in models:
        local_model = models[0] if models else ""
    base = str(raw.get("ai_base_url") or "").strip()
    model = str(raw.get("ai_model") or "").strip()
    key_set = bool(str(raw.get("ai_api_key") or "").strip())
    api_ready = bool(base and model and (key_set or "127.0.0.1" in base or "localhost" in base))
    local_ready = bool(local_model and llama_available())
    if provider == "api":
        using = "api"
    elif provider == "local":
        using = "local"
    else:
        using = "api" if api_ready else "local"
    return {
        "ai_provider": provider,
        "ai_using": using,
        "ai_base_url": base,
        "ai_model": model,
        "ai_api_key_set": key_set,
        "ai_api_ready": api_ready,
        "ai_local_model": local_model,
        "ai_local_models": models,
        "ai_local_ready": local_ready,
        "ai_llama_available": llama_available(),
    }


def save_ai_config(body: dict) -> None:
    path = os.path.join(G.data_dir(), "config.json")
    raw = G._read_json(path)
    if body.get("ai_provider") in ("auto", "api", "local"):
        raw["ai_provider"] = body["ai_provider"]
    if isinstance(body.get("ai_base_url"), str):
        url = body["ai_base_url"].strip()
        if url and not re.match(r"^https?://", url, re.I):
            raise ValueError("AI 接口地址需要以 http:// 或 https:// 开头")
        if len(url) > 300:
            raise ValueError("AI 接口地址太长")
        raw["ai_base_url"] = url
    if isinstance(body.get("ai_model"), str):
        model = body["ai_model"].strip()
        if len(model) > 120:
            raise ValueError("AI 模型名太长")
        raw["ai_model"] = model
    if isinstance(body.get("ai_local_model"), str):
        name = os.path.basename(body["ai_local_model"].strip())
        if name and name not in list_local_models():
            raise ValueError("找不到这个本地模型：" + name)
        raw["ai_local_model"] = name
    if body.get("clear_ai_api_key"):
        raw.pop("ai_api_key", None)
    elif isinstance(body.get("ai_api_key"), str) and body["ai_api_key"].strip():
        key = body["ai_api_key"].strip()
        if len(key) > 512 or re.search(r"[\x00-\x20\x7f]", key):
            raise ValueError("AI API Key 格式不对")
        raw["ai_api_key"] = key
    G._write_json(path, raw)


def public_ai_config() -> dict:
    return ai_config()


def html_to_text(html: str) -> str:
    text = str(html or "")
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|h[1-6]|tr)>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clip(text: str, limit: int) -> str:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…（后文已截断）"


def build_page_text(info: dict, extra: dict | None = None) -> str:
    extra = extra or {}
    info = info or {}
    lines = [
        f"模型名：{info.get('model_name') or extra.get('model_name') or ''}",
        f"版本：{info.get('version_name') or extra.get('version_name') or ''}",
        f"底模：{info.get('base_model') or extra.get('base_model') or ''}",
        f"类型：{info.get('type') or extra.get('type') or ''}",
        f"文件：{extra.get('file_name') or ''}",
        f"作者：{info.get('creator') or ''}",
    ]
    words = info.get("trained_words") or extra.get("trained_words") or []
    if words:
        lines.append("触发词：" + "、".join(str(w) for w in words[:30]))
    settings = info.get("settings")
    if settings:
        lines.append("作者推荐设置：")
        lines.append(_clip(json.dumps(settings, ensure_ascii=False), 1500))
    model_desc = html_to_text(info.get("model_description") or "")
    if model_desc:
        lines.append("模型介绍：")
        lines.append(_clip(model_desc, 6000))
    ver_desc = html_to_text(info.get("version_description") or "")
    if ver_desc:
        lines.append("版本说明：")
        lines.append(_clip(ver_desc, 3000))
    summary = info.get("sample_summary") or []
    if summary:
        lines.append("样图常用参数：")
        for item in summary:
            vals = "，".join(f"{v.get('value')}×{v.get('count')}" for v in (item.get("values") or [])[:3])
            lines.append(f"- {item.get('label') or item.get('field')}: {vals}")
    samples = info.get("samples") or []
    shown = 0
    for sample in samples:
        bits = []
        for key, label in (("sampler", "采样器"), ("scheduler", "调度器"), ("steps", "步数"), ("cfg", "CFG"),
                           ("clip_skip", "Clip Skip"), ("size", "尺寸"), ("shift", "Shift"), ("denoise", "降噪")):
            if sample.get(key) not in (None, ""):
                bits.append(f"{label} {sample.get(key)}")
        if bits:
            shown += 1
            lines.append(f"样图{shown}参数：" + "，".join(bits))
        if shown >= 8:
            break
    text = "\n".join(lines).strip()
    if len(text) < 20:
        raise ValueError("这个模型还没有可阅读的页面内容。请先刷新 Civitai 信息。")
    return text


def user_prompt(page_text: str) -> str:
    return "请根据下面这个模型页面，提取该模型的推荐参数设置。\n\n【模型页面】\n" + page_text


def _strip_model_text(text: str) -> str:
    text = str(text or "")
    text = re.sub(r"(?is)<think>.*?</think>", " ", text)
    text = re.sub(r"(?is)```(?:json)?\s*(.*?)```", r"\1", text)
    return text.strip()


def parse_fields(raw_text: str) -> dict:
    text = _strip_model_text(raw_text)
    data = None
    try:
        data = json.loads(text)
    except Exception:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                data = json.loads(text[start:end + 1])
            except Exception:
                data = None
    if not isinstance(data, dict):
        raise ValueError("AI 没有返回可保存的参数字段")
    lowered = {str(k).strip().lower(): v for k, v in data.items()}
    fields = {}
    for key in FIELD_KEYS:
        value = ""
        for alias in FIELD_ALIASES[key]:
            if alias in data and data.get(alias) not in (None, ""):
                value = data.get(alias)
                break
            low = alias.lower()
            if low in lowered and lowered.get(low) not in (None, ""):
                value = lowered.get(low)
                break
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        fields[key] = _clip(str(value).strip(), 500) if value not in (None, "") else ""
    if not any(fields.values()):
        raise ValueError("AI 返回了空的推荐参数")
    return fields


def load_record(key: str) -> dict:
    data = G._read_json(_record_path(key))
    return data if data.get("fields") else {}


def save_record(key: str, fields: dict, raw: str, meta: dict | None = None) -> dict:
    clean = {}
    src = fields if isinstance(fields, dict) else {}
    for name in FIELD_KEYS:
        val = src.get(name, "")
        if isinstance(val, (dict, list)):
            val = json.dumps(val, ensure_ascii=False)
        clean[name] = _clip(str(val).strip(), 500) if val not in (None, "") else ""
    if not any(clean.values()):
        clean = parse_fields(raw or json.dumps(src, ensure_ascii=False))
    rec = {
        "key": key,
        "fields": clean,
        "labels": {k: lab for k, lab in FIELD_LABELS},
        "raw": _clip(raw or "", 8000),
        "provider": (meta or {}).get("provider") or "api",
        "model": (meta or {}).get("model") or "",
        "extracted_at": int(time.time()),
        "page_digest": (meta or {}).get("page_digest") or "",
    }
    G._write_json(_record_path(key), rec)
    return rec


def _set_job(key: str, **kw) -> None:
    with _lock:
        job = _jobs.setdefault(key, {})
        job.update(kw, updated=time.time())


def job_status(key: str) -> dict:
    with _lock:
        job = dict(_jobs.get(key) or {"state": "idle"})
    rec = load_record(key)
    if rec:
        job["record"] = rec
    return job


def _chat_url(base: str) -> str:
    base = (base or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _unload_llm() -> None:
    global _llm, _llm_path
    if _llm is None:
        return
    try:
        close = getattr(_llm, "close", None)
        if callable(close):
            close()
    except Exception:
        pass
    _llm = None
    _llm_path = ""
    gc.collect()


def _load_llm(model_name: str):
    global _llm, _llm_path
    path = os.path.join(llm_dir(), model_name)
    if not os.path.isfile(path):
        raise ValueError("找不到本地模型：" + model_name)
    if _llm is not None and _llm_path == path:
        return _llm
    _unload_llm()
    try:
        from llama_cpp import Llama
    except Exception as exc:
        raise ValueError("当前环境没有 llama_cpp，无法加载本地模型") from exc
    gpu_layers = -1
    try:
        import llama_cpp
        if hasattr(llama_cpp, "llama_supports_gpu_offload") and not llama_cpp.llama_supports_gpu_offload():
            gpu_layers = 0
    except Exception:
        gpu_layers = 0
    _llm = Llama(model_path=path, n_ctx=4096, n_gpu_layers=gpu_layers, verbose=False)
    _llm_path = path
    return _llm


def _call_local(page_text: str) -> tuple[str, dict]:
    cfg = ai_config()
    model_name = cfg["ai_local_model"]
    if not model_name:
        raise ValueError("models/LLM 里没有可用的 .gguf。可以改成填写 API。")
    with _llm_lock:
        llm = _load_llm(model_name)
        try:
            resp = llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt(page_text)},
                ],
                temperature=0.1,
                max_tokens=700,
            )
            text = resp["choices"][0]["message"]["content"]
        finally:
            _unload_llm()
    return str(text or ""), {"provider": "local", "model": model_name}


def call_ai(page_text: str) -> tuple[str, dict]:
    cfg = ai_config()
    if cfg["ai_using"] == "local":
        if not cfg["ai_local_ready"]:
            raise ValueError("本地模型不可用。请在设置里选择 models/LLM 中的模型，或改填 API。")
        return _call_local(page_text)
    if not cfg["ai_api_ready"]:
        raise ValueError("API 还没填完整。请在设置里填写接口地址、模型名和 API Key，或改用本地模型。")
    raw = _raw_config()
    key = str(raw.get("ai_api_key") or "").strip()
    base = cfg["ai_base_url"]
    model = cfg["ai_model"]
    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt(page_text)},
        ],
    }
    headers = {"Content-Type": "application/json", "User-Agent": G.USER_AGENT}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(_chat_url(base), data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise ValueError(f"AI 接口返回 {exc.code}: {body or exc.reason}") from exc
    except Exception as exc:
        raise ValueError(f"AI 接口请求失败：{exc}") from exc
    try:
        text = data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise ValueError("AI 接口返回格式无法识别") from exc
    if isinstance(text, list):
        text = "".join(str(p.get("text") or "") if isinstance(p, dict) else str(p) for p in text)
    return str(text or ""), {"provider": "api", "model": model}


def _page_for_local(name: str) -> tuple[str, dict, str]:
    from . import civitai_notes
    listed, path = G.resolve(name)
    info = civitai_notes.local_info(listed, refresh=False, offline=False)
    item = G.build_item(listed, path)
    extra = {
        "model_name": (item.get("civitai") or {}).get("model_name") or item.get("title"),
        "version_name": (item.get("civitai") or {}).get("version_name") or "",
        "base_model": item.get("base_model") or "",
        "file_name": item.get("basename") or "",
        "trained_words": (item.get("civitai") or {}).get("trained_words") or [],
    }
    if not info.get("available"):
        message = info.get("message") or "还没有页面内容，先刷新 Civitai 信息"
        info = {
            "available": True,
            "model_name": extra["model_name"],
            "version_name": extra["version_name"],
            "base_model": extra["base_model"],
            "trained_words": extra["trained_words"],
            "model_description": item.get("notes") or "",
        }
        if not (info["model_description"] or extra["model_name"]):
            raise ValueError(message)
    return local_key(listed), info, G.norm_name(listed)


def _page_for_remote(model_id, version_id) -> tuple[str, dict]:
    from . import civitai_notes
    info = civitai_notes.remote_info(model_id, version_id, refresh=False)
    if not info.get("available"):
        raise ValueError("还没有这个模型的页面内容")
    return remote_key(model_id, version_id or info.get("version_id") or 0), info


def extract_and_store(key: str, info: dict, extra: dict | None = None) -> dict:
    page = build_page_text(info, extra)
    digest = hashlib.sha1(page.encode("utf-8")).hexdigest()
    _set_job(key, state="running", message="正在把页面交给 AI 提取推荐参数…", progress=0.35)
    raw, meta = call_ai(page)
    _set_job(key, state="running", message="正在保存 AI 输出字段…", progress=0.85)
    fields = parse_fields(raw)
    rec = save_record(key, fields, raw, {**meta, "page_digest": digest})
    _set_job(key, state="done", message="已保存推荐参数", progress=1.0, record=rec)
    return rec


def start_extract(body: dict) -> dict:
    name = str(body.get("name") or "").strip()
    model_id = body.get("model_id") or body.get("id")
    version_id = body.get("version_id") or body.get("version")
    extra = {}
    if name:
        key, info, listed = _page_for_local(name)
        extra = {"file_name": os.path.basename(listed)}
    elif model_id:
        key, info = _page_for_remote(model_id, version_id)
    else:
        raise ValueError("缺少模型")
    with _lock:
        job = _jobs.get(key)
        if job and job.get("state") in ("queued", "running"):
            return dict(job, key=key)
        _jobs[key] = {"state": "queued", "message": "排队中…", "progress": 0.0, "updated": time.time(), "key": key}

    def worker():
        try:
            _set_job(key, state="running", message="正在整理模型页面…", progress=0.1)
            extract_and_store(key, info, extra)
        except Exception as exc:
            _set_job(key, state="error", message=str(exc), progress=1.0)

    threading.Thread(target=worker, daemon=True, name="unet-gallery-ai").start()
    return job_status(key)


def receive_output(body: dict) -> dict:
    """Accept an AI output and store the parsed fields."""
    name = str(body.get("name") or "").strip()
    model_id = body.get("model_id") or body.get("id")
    version_id = body.get("version_id") or body.get("version")
    if name:
        listed, _ = G.resolve(name)
        key = local_key(listed)
    elif model_id:
        key = remote_key(model_id, version_id or 0)
    else:
        key = str(body.get("key") or "").strip()
    if not key:
        raise ValueError("缺少模型")
    raw = body.get("output")
    if isinstance(raw, dict):
        fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else raw
        raw_text = json.dumps(raw, ensure_ascii=False)
    else:
        raw_text = str(raw or body.get("text") or "")
        fields = body.get("fields") if isinstance(body.get("fields"), dict) else parse_fields(raw_text)
    rec = save_record(key, fields, raw_text, {"provider": "received", "model": str(body.get("model") or "")})
    _set_job(key, state="done", message="已接收并保存输出字段", progress=1.0, record=rec)
    return rec


def test_ai() -> dict:
    cfg = ai_config()
    if cfg["ai_using"] == "local":
        if not cfg["ai_llama_available"]:
            return {"ok": False, "message": "当前环境没有 llama_cpp，本地模型不可用"}
        if not cfg["ai_local_model"] or not os.path.isfile(os.path.join(llm_dir(), cfg["ai_local_model"])):
            return {"ok": False, "message": "models/LLM 里没有可用的 .gguf"}
        return {"ok": True, "message": "将使用本地模型：" + cfg["ai_local_model"]}
    if not cfg["ai_api_ready"]:
        return {"ok": False, "message": "API 还没填完整：需要接口地址、模型名，以及 API Key（本机接口可以不填 Key）"}
    try:
        text, meta = call_ai("请只输出 {\"notes\":\"ok\"}")
        return {"ok": True, "message": "API 可用：" + meta.get("model", ""), "sample": _clip(text, 120)}
    except Exception as exc:
        return {"ok": False, "message": str(exc)}


def register_routes(routes, prefix: str) -> None:
    import asyncio
    from aiohttp import web

    def err(exc, status=400):
        return web.json_response({"error": str(exc)}, status=status)

    async def recommend_api(request):
        try:
            name = request.query.get("name", "")
            if name:
                listed, _ = G.resolve(name)
                key = local_key(listed)
            else:
                key = remote_key(request.query.get("id") or 0, request.query.get("version") or 0)
            rec = load_record(key)
            return web.json_response({"key": key, "available": bool(rec), "record": rec or None, "labels": dict(FIELD_LABELS)})
        except Exception as exc:
            return err(exc)

    async def extract_api(request):
        try:
            body = await request.json()
            return web.json_response(await asyncio.to_thread(start_extract, body or {}))
        except Exception as exc:
            return err(exc)

    async def status_api(request):
        try:
            name = request.query.get("name", "")
            if name:
                listed, _ = G.resolve(name)
                key = local_key(listed)
            elif request.query.get("key"):
                key = request.query.get("key")
            else:
                key = remote_key(request.query.get("id") or 0, request.query.get("version") or 0)
            return web.json_response(job_status(key))
        except Exception as exc:
            return err(exc)

    async def save_api(request):
        try:
            body = await request.json()
            return web.json_response(await asyncio.to_thread(receive_output, body or {}))
        except Exception as exc:
            return err(exc)

    async def test_api(_request):
        return web.json_response(await asyncio.to_thread(test_ai))

    routes.get(f"{prefix}/ai/recommend")(recommend_api)
    routes.post(f"{prefix}/ai/extract")(extract_api)
    routes.get(f"{prefix}/ai/status")(status_api)
    routes.post(f"{prefix}/ai/save")(save_api)
    routes.get(f"{prefix}/ai/test")(test_api)
