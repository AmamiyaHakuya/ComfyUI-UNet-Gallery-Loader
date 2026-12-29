"""Ask an AI to read the model page and extract recommended generation settings.

The gallery caches the Civitai page (description, version notes, author settings, sample params).
Settings can point at an OpenAI-compatible API, a local Ollama, or a local llama server.
When those are empty, or the user picks the local model, the same prompt goes to a GGUF in
models/LLM. The parsed fields are stored so the UI can choose whether to show them.
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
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
_probe_cache = {"at": 0.0, "llama": "", "ollama": ""}

AI_PROVIDERS = ("auto", "api", "ollama", "llama", "local")
OLLAMA_DEFAULT = "http://127.0.0.1:11434"
LLAMA_DEFAULTS = ("http://127.0.0.1:9931", "http://127.0.0.1:8080")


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


def _is_local_url(url: str) -> bool:
    low = (url or "").lower()
    return "127.0.0.1" in low or "localhost" in low


def _root_url(base: str) -> str:
    base = (base or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    if base.endswith("/v1"):
        base = base[:-3]
    return base.rstrip("/")


def _http_json(url: str, key: str = "", timeout: float = 8):
    headers = {"User-Agent": G.USER_AGENT, "Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_model_list(data) -> list[str]:
    if isinstance(data, dict):
        items = data.get("data") or data.get("models") or []
    elif isinstance(data, list):
        items = data
    else:
        items = []
    names = []
    seen = set()
    for item in items:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = item.get("id") or item.get("name") or item.get("model") or ""
        else:
            name = ""
        name = str(name).strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


def _models_from_base(base: str, key: str = "", timeout: float = 8) -> list[str]:
    root = _root_url(base)
    if not root:
        return []
    last_err = None
    for url in (root + "/v1/models", root + "/models", root + "/api/tags"):
        try:
            models = _parse_model_list(_http_json(url, key, timeout))
            if models:
                return models
        except Exception as exc:
            last_err = exc
    if last_err:
        raise last_err
    return []


def _probe_url(base: str) -> bool:
    root = _root_url(base)
    for url in (root + "/v1/models", root + "/api/tags"):
        try:
            _http_json(url, timeout=0.4)
            return True
        except Exception:
            continue
    return False


def probe_local_servers() -> dict:
    now = time.time()
    if now - _probe_cache["at"] < 8:
        return {"llama": _probe_cache["llama"], "ollama": _probe_cache["ollama"]}
    llama = ""
    for url in LLAMA_DEFAULTS:
        if _probe_url(url):
            llama = url
            break
    ollama = OLLAMA_DEFAULT if _probe_url(OLLAMA_DEFAULT) else ""
    _probe_cache.update(at=now, llama=llama, ollama=ollama)
    return {"llama": llama, "ollama": ollama}


def list_llama_preset_models() -> list[str]:
    path = os.path.join(os.path.expanduser("~"), ".llama", "models.user.ini")
    if not os.path.isfile(path):
        return []
    names = []
    seen = set()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                text = line.strip()
                if text.startswith("[") and text.endswith("]") and len(text) > 2:
                    name = text[1:-1].strip()
                    if name and name not in seen:
                        seen.add(name)
                        names.append(name)
    except Exception:
        return []
    return names


def list_ollama_cli_models() -> list[str]:
    exe = shutil.which("ollama")
    if not exe:
        return []
    try:
        out = subprocess.check_output(
            [exe, "list"], timeout=8, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace"
        )
    except Exception:
        return []
    names = []
    for i, line in enumerate(out.splitlines()):
        if i == 0 and line.lower().startswith("name"):
            continue
        parts = line.split()
        if parts:
            names.append(parts[0])
    return names


def resolve_http_base(provider: str, base: str) -> str:
    base = (base or "").strip()
    if provider == "ollama":
        if base and _is_local_url(base) and "11434" in base:
            return base
        if base and _is_local_url(base) and "9931" not in base and "8080" not in base:
            return base
        return OLLAMA_DEFAULT
    if provider == "llama":
        if base and _is_local_url(base) and "11434" not in base:
            return base
        probed = probe_local_servers().get("llama") or ""
        return probed or LLAMA_DEFAULTS[0]
    return base


def ai_config() -> dict:
    raw = _raw_config()
    models = list_local_models()
    provider = raw.get("ai_provider") if raw.get("ai_provider") in AI_PROVIDERS else "auto"
    local_model = str(raw.get("ai_local_model") or "").strip()
    if local_model not in models:
        local_model = models[0] if models else ""
    base = str(raw.get("ai_base_url") or "").strip()
    model = str(raw.get("ai_model") or "").strip()
    key_set = bool(str(raw.get("ai_api_key") or "").strip())
    api_ready = bool(base and model and (key_set or _is_local_url(base)))
    local_ready = bool(local_model and llama_available())
    llama_base = resolve_http_base("llama", base if provider == "llama" else "")
    ollama_base = resolve_http_base("ollama", base if provider == "ollama" else "")
    llama_ready = bool(model and provider == "llama")
    ollama_ready = bool(model and provider == "ollama")
    if provider == "api":
        using = "api"
    elif provider == "local":
        using = "local"
    elif provider == "llama":
        using = "llama"
    elif provider == "ollama":
        using = "ollama"
    elif api_ready:
        using = "api"
    else:
        probed = probe_local_servers()
        if probed.get("llama"):
            using = "llama"
            llama_ready = True
            if not base:
                base = probed["llama"]
        elif probed.get("ollama"):
            using = "ollama"
            ollama_ready = True
            if not base:
                base = probed["ollama"]
        else:
            using = "local"
    if using == "llama" and not model:
        presets = list_llama_preset_models()
        if presets:
            model = presets[0]
            llama_ready = True
    if using == "ollama" and not model:
        try:
            found = _models_from_base(ollama_base, timeout=1.5)
        except Exception:
            found = list_ollama_cli_models()
        if found:
            model = found[0]
            ollama_ready = True
    http_ready = api_ready if using == "api" else (llama_ready if using == "llama" else (ollama_ready if using == "ollama" else False))
    return {
        "ai_provider": provider,
        "ai_using": using,
        "ai_base_url": base,
        "ai_model": model,
        "ai_api_key_set": key_set,
        "ai_api_ready": api_ready,
        "ai_http_ready": http_ready,
        "ai_local_model": local_model,
        "ai_local_models": models,
        "ai_local_ready": local_ready,
        "ai_llama_available": llama_available(),
        "ai_llama_url": llama_base,
        "ai_ollama_url": ollama_base,
    }


def save_ai_config(body: dict) -> None:
    path = os.path.join(G.data_dir(), "config.json")
    raw = G._read_json(path)
    if body.get("ai_provider") in AI_PROVIDERS:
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
        if len(model) > 240 or re.search(r"[\x00-\x1f\x7f]", model):
            raise ValueError("AI 模型名太长或含有非法字符")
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


def _message_text(data: dict) -> str:
    msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
    text = msg.get("content")
    if isinstance(text, list):
        text = "".join(str(p.get("text") or "") if isinstance(p, dict) else str(p) for p in text)
    text = str(text or "").strip()
    if text:
        return text
    return str(msg.get("reasoning_content") or msg.get("reasoning") or "").strip()


def _chat_messages(page_text: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt(page_text)},
    ]


def _call_http(page_text: str, base: str, model: str, key: str, provider: str, timeout: int = 120) -> tuple[str, dict]:
    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": _chat_messages(page_text),
    }
    headers = {"Content-Type": "application/json", "User-Agent": G.USER_AGENT}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(_chat_url(base), data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = _message_text(data)
        if text:
            return text, {"provider": provider, "model": model}
        raise ValueError("AI 接口返回格式无法识别")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        if provider == "ollama":
            try:
                return _call_ollama_native(page_text, base, model, timeout)
            except Exception:
                pass
        raise ValueError(f"AI 接口返回 {exc.code}: {body or exc.reason}") from exc
    except ValueError:
        raise
    except Exception as exc:
        if provider == "ollama":
            try:
                return _call_ollama_native(page_text, base, model, timeout)
            except Exception:
                pass
        raise ValueError(f"AI 接口请求失败：{exc}") from exc


def _call_ollama_native(page_text: str, base: str, model: str, timeout: int = 120) -> tuple[str, dict]:
    payload = {"model": model, "messages": _chat_messages(page_text), "stream": False, "options": {"temperature": 0.1}}
    headers = {"Content-Type": "application/json", "User-Agent": G.USER_AGENT}
    req = urllib.request.Request(_root_url(base) + "/api/chat", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = str(((data.get("message") or {}).get("content")) or "").strip()
    if not text:
        raise ValueError("Ollama 返回格式无法识别")
    return text, {"provider": "ollama", "model": model}


def _retryable(exc: Exception) -> bool:
    text = str(exc)
    return any(code in text for code in ("返回 502", "返回 503", "返回 504", "timed out", "Timeout"))


def _call_http_retry(page_text: str, base: str, model: str, key: str, provider: str, timeout: int = 120) -> tuple[str, dict]:
    try:
        return _call_http(page_text, base, model, key, provider, timeout)
    except Exception as exc:
        if not _retryable(exc):
            raise
        time.sleep(1.2)
        return _call_http(page_text, base, model, key, provider, timeout)


def _saved_key() -> str:
    return str(_raw_config().get("ai_api_key") or "").strip()


def call_ai(page_text: str) -> tuple[str, dict]:
    cfg = ai_config()
    using = cfg["ai_using"]
    if using == "local":
        if not cfg["ai_local_ready"]:
            raise ValueError("本地模型不可用。请在设置里选择 models/LLM 中的模型，或改填 API。")
        return _call_local(page_text)
    key = _saved_key()
    if using in ("llama", "ollama"):
        base = resolve_http_base(using, cfg["ai_base_url"])
        model = cfg["ai_model"]
        if not model:
            raise ValueError(("llama" if using == "llama" else "Ollama") + " 还没选模型。请先获取可用模型。")
        return _call_http_retry(page_text, base, model, key if using == "llama" else "", using, 300)
    if not cfg["ai_api_ready"]:
        raise ValueError("API 还没填完整。请在设置里填写接口地址、模型名和 API Key，或改用本地模型。")
    base = cfg["ai_base_url"]
    model = cfg["ai_model"]
    errors = []
    try:
        return _call_http_retry(page_text, base, model, key, "api", 120)
    except Exception as exc:
        errors.append(str(exc))
        if cfg["ai_provider"] not in ("auto", "api"):
            raise
    others = []
    try:
        others = [name for name in _models_from_base(base, key) if name != model]
    except Exception:
        others = []
    for other in others:
        try:
            text, meta = _call_http_retry(page_text, base, other, key, "api", 120)
            meta["fallback_from"] = model
            return text, meta
        except Exception as exc:
            errors.append(str(exc))
    if cfg["ai_provider"] == "auto":
        probed = probe_local_servers()
        if probed.get("llama"):
            try:
                llama_models = _models_from_base(probed["llama"])
            except Exception:
                llama_models = list_llama_preset_models()
            if llama_models:
                try:
                    return _call_http_retry(page_text, probed["llama"], llama_models[0], "", "llama", 300)
                except Exception as exc:
                    errors.append(str(exc))
        if probed.get("ollama"):
            try:
                ollama_models = _models_from_base(probed["ollama"])
            except Exception:
                ollama_models = list_ollama_cli_models()
            if ollama_models:
                try:
                    return _call_http_retry(page_text, probed["ollama"], ollama_models[0], "", "ollama", 300)
                except Exception as exc:
                    errors.append(str(exc))
        if cfg["ai_local_ready"]:
            try:
                return _call_local(page_text)
            except Exception as exc:
                errors.append(str(exc))
    hint = ""
    if others:
        hint = " 同一接口还可选：" + "、".join(others[:8]) + "。"
    raise ValueError(errors[0] + hint)


def list_ai_models(body: dict | None = None) -> dict:
    body = body or {}
    raw = _raw_config()
    provider = body.get("ai_provider") if body.get("ai_provider") in AI_PROVIDERS else (raw.get("ai_provider") if raw.get("ai_provider") in AI_PROVIDERS else "auto")
    base = str(body.get("ai_base_url") if isinstance(body.get("ai_base_url"), str) else raw.get("ai_base_url") or "").strip()
    key = str(body.get("ai_api_key") or "").strip() or str(raw.get("ai_api_key") or "").strip()
    if provider == "local":
        models = list_local_models()
        return {"ok": bool(models), "provider": "local", "models": models, "reachable": True, "message": ("找到 " + str(len(models)) + " 个本地 GGUF") if models else "models/LLM 里没有 .gguf"}
    if provider == "auto" and base and not _is_local_url(base):
        provider = "api"
    if provider == "ollama" or (provider == "auto" and (not base or "11434" in base)):
        target = resolve_http_base("ollama", base)
        try:
            models = _models_from_base(target, timeout=4)
            return {"ok": True, "provider": "ollama", "base_url": target, "models": models, "reachable": True, "message": "Ollama 找到 " + str(len(models)) + " 个模型"}
        except Exception as exc:
            models = list_ollama_cli_models()
            if models:
                return {"ok": True, "provider": "ollama", "base_url": target, "models": models, "reachable": False, "message": "Ollama 服务没连上，先列出本机 ollama list 的模型"}
            if provider == "ollama":
                return {"ok": False, "provider": "ollama", "base_url": target, "models": [], "reachable": False, "message": "连不上 Ollama：" + str(exc)}
    if provider == "llama" or provider == "auto":
        targets = []
        if base and _is_local_url(base) and "11434" not in base:
            targets.append(base)
        for url in LLAMA_DEFAULTS:
            if url not in targets:
                targets.append(url)
        last_err = ""
        for target in targets:
            try:
                models = _models_from_base(target, timeout=4)
                return {"ok": True, "provider": "llama", "base_url": target, "models": models, "reachable": True, "message": "llama 找到 " + str(len(models)) + " 个模型"}
            except Exception as exc:
                last_err = str(exc)
        models = list_llama_preset_models()
        if models:
            return {"ok": True, "provider": "llama", "base_url": targets[0], "models": models, "reachable": False, "message": "llama 服务没在运行，先列出本机 llama 配置里的模型。启动 llama 后再获取一次。"}
        if provider == "llama":
            return {"ok": False, "provider": "llama", "base_url": targets[0], "models": [], "reachable": False, "message": "连不上 llama：" + last_err}
    if not base:
        return {"ok": False, "provider": provider, "models": [], "reachable": False, "message": "请先填写 API 接口地址"}
    try:
        models = _models_from_base(base, key)
        return {"ok": True, "provider": "api", "base_url": base, "models": models, "reachable": True, "message": "API 找到 " + str(len(models)) + " 个模型"}
    except Exception as exc:
        return {"ok": False, "provider": "api", "base_url": base, "models": [], "reachable": False, "message": "获取 API 模型失败：" + str(exc)}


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
    using = cfg["ai_using"]
    if using == "local":
        if not cfg["ai_llama_available"]:
            return {"ok": False, "message": "当前环境没有 llama_cpp，本地模型不可用"}
        if not cfg["ai_local_model"] or not os.path.isfile(os.path.join(llm_dir(), cfg["ai_local_model"])):
            return {"ok": False, "message": "models/LLM 里没有可用的 .gguf"}
        return {"ok": True, "message": "将使用本地模型：" + cfg["ai_local_model"]}
    if using == "api" and not cfg["ai_api_ready"]:
        return {"ok": False, "message": "API 还没填完整：需要接口地址、模型名，以及 API Key（本机接口可以不填 Key）"}
    if using in ("llama", "ollama") and not cfg["ai_model"]:
        return {"ok": False, "message": ("llama" if using == "llama" else "Ollama") + " 还没选模型，请先获取可用模型"}
    try:
        text, meta = call_ai("请只输出 {\"notes\":\"ok\"}")
        label = {"api": "API", "llama": "llama", "ollama": "Ollama", "local": "本地模型"}.get(meta.get("provider") or using, "API")
        message = label + " 可用：" + meta.get("model", "")
        if meta.get("fallback_from"):
            message = meta.get("fallback_from") + " 暂时不可用，已改用 " + meta.get("model", "")
        return {"ok": True, "message": message, "sample": _clip(text, 120)}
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

    async def models_api(request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        return web.json_response(await asyncio.to_thread(list_ai_models, body or {}))

    routes.get(f"{prefix}/ai/recommend")(recommend_api)
    routes.post(f"{prefix}/ai/extract")(extract_api)
    routes.get(f"{prefix}/ai/status")(status_api)
    routes.post(f"{prefix}/ai/save")(save_api)
    routes.get(f"{prefix}/ai/test")(test_api)
    routes.post(f"{prefix}/ai/models")(models_api)
