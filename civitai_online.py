"""Online part of the UNet gallery: browse/search Civitai (civitai.red or civitai.com) for diffusion models,
download a chosen file into a diffusion_models subfolder with progress/cancel/SHA256 check, and fill the gallery's
preview + Civitai info for it. Patterns follow the Anima Tools LoRA manager (copied, not imported)."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import queue
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import folder_paths

from . import gallery_api as G

USER_AGENT = "ComfyUI-UNet-Gallery-Loader/1.1"
SITES = {"red": "https://civitai.red", "com": "https://civitai.com"}
SITE_LABELS = {"red": "civitai.red（红站，含 NSFW）", "com": "civitai.com（C站 / 绿站）"}
CIVITAI_HOSTS = {"civitai.red", "www.civitai.red", "civitai.com", "www.civitai.com"}
MODEL_TYPES = ("Checkpoint", "UNet")
GROUPS = [
    {"id": "Anima", "label": "Anima", "folder": "Anima", "base_models": ["Anima"]},
    {"id": "Krea2", "label": "Krea 2", "folder": "Krea2", "base_models": ["Krea 2", "Krea 2 Turbo"]},
    {"id": "MOSS", "label": "MOSS Image", "folder": "MOSS", "base_models": ["MOSS Image"]},
    {"id": "Z-Image", "label": "Z-Image", "folder": "Z-Image", "base_models": ["ZImageTurbo", "ZImageBase"]},
]
SORTS = ["Highest Rated", "Most Downloaded", "Newest"]
PERIODS = ["AllTime", "Year", "Month", "Week", "Day"]
DOWNLOADABLE_FILE_TYPES = {"model", "pruned model"}
CIVITAI_IMAGE_HOSTS = {"image.civitai.com", "imagecache.civitai.com", "image-b2.civitai.com"}
CIVITAI_IMAGE_LOCATION = "https://image.civitai.com/xG1nkqKTMzGDvpLrqFT7WA"
CIVITAI_MEDIA_ID_RE = re.compile(r"(?:^|/)([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:/|$)", re.I)
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MODEL_EXTS = {".safetensors", ".sft", ".ckpt", ".pt", ".pth", ".bin"}
DOWNLOAD_WORKERS = 2
FREE_SPACE_MARGIN = 1024 ** 3

_cfg_lock = threading.RLock()
_jobs_lock = threading.RLock()
_jobs: dict[str, dict] = {}
_cancel: dict[str, threading.Event] = {}
_queue: "queue.Queue[str]" = queue.Queue()
_workers_started = False
_jobs_loaded = False


# ---------------------------------------------------------------- config / API key
def _config_path() -> str:
    return os.path.join(G.data_dir(), "config.json")


def _raw_config() -> dict:
    return G._read_json(_config_path())


def _anima_tools_key() -> str:
    user = folder_paths.get_user_directory()
    for path in (os.path.join(user, "anima_tools_lora_manager", "config.json"), os.path.join(user, "anima_lora_config.json")):
        key = str(G._read_json(path).get("civitai_api_key") or "").strip()
        if key:
            return key
    return ""


def api_key() -> tuple[str, str]:
    """(key, source): own config first, then Anima Tools' saved key."""
    own = str(_raw_config().get("civitai_api_key") or "").strip()
    if own:
        return own, "own"
    other = _anima_tools_key()
    return (other, "anima_tools") if other else ("", "")


def load_config() -> dict:
    raw = _raw_config()
    site = raw.get("site") if raw.get("site") in SITES else "red"
    return {"site": site, "allow_nsfw": bool(raw.get("allow_nsfw", False)), "save_preview": raw.get("save_preview", True) is not False}


def site_base() -> str:
    return SITES[load_config()["site"]]


def public_config() -> dict:
    cfg = load_config()
    key, source = api_key()
    from . import ai_recommend
    return {**cfg, "api_key_set": bool(key), "api_key_source": source,
            "sites": [{"id": k, "label": SITE_LABELS[k]} for k in SITES], "groups": GROUPS, "sorts": SORTS, "periods": PERIODS,
            "folders": subfolders(), "config_file": _config_path(), **ai_recommend.public_ai_config()}


def save_config(body: dict) -> dict:
    with _cfg_lock:
        raw = _raw_config()
        if body.get("clear_api_key"):
            raw.pop("civitai_api_key", None)
        elif isinstance(body.get("civitai_api_key"), str) and body["civitai_api_key"].strip():
            key = body["civitai_api_key"].strip()
            if len(key) > 512 or re.search(r"[\x00-\x20\x7f]", key):
                raise ValueError("API Key 格式不对")
            raw["civitai_api_key"] = key
        if body.get("site") in SITES:
            raw["site"] = body["site"]
        for flag in ("allow_nsfw", "save_preview"):
            if flag in body:
                raw[flag] = bool(body[flag])
        G._write_json(_config_path(), raw)
    from . import ai_recommend
    ai_keys = ("ai_provider", "ai_base_url", "ai_model", "ai_local_model", "ai_api_key", "clear_ai_api_key")
    if any(k in body for k in ai_keys):
        ai_recommend.save_ai_config(body)
    return public_config()


# ---------------------------------------------------------------- HTTP
class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward Civitai credentials to redirected storage hosts (as in Anima Tools)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is None:
            return None
        if (urllib.parse.urlparse(req.full_url).hostname or "").lower() != (urllib.parse.urlparse(newurl).hostname or "").lower():
            new.remove_header("Authorization")
            new.remove_header("Cookie")
        return new


_OPENER = urllib.request.build_opener(_SafeRedirect())


class CivitaiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _headers(key: str = "", accept: str = "application/json") -> dict:
    h = {"User-Agent": USER_AGENT, "Accept": accept}
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


def _error_text(body: bytes, fallback: str) -> str:
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        if isinstance(data, dict):
            return str(data.get("error") or data.get("message") or data.get("detail") or fallback)
    except Exception:
        pass
    return fallback


def http_json(url: str, use_key: bool = True, timeout: int = 30, retries: int = 2):
    key = api_key()[0] if use_key else ""
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={**_headers(key), "Accept-Encoding": "gzip"})
        try:
            with _OPENER.open(req, timeout=timeout) as resp:
                body = resp.read()
                status = getattr(resp, "status", 200)
                ctype = resp.headers.get("Content-Type") or ""
            if body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            try:
                return json.loads(body.decode("utf-8"))
            except ValueError:
                raise CivitaiError(status, f"Civitai 返回的不是 JSON（{ctype or '未知类型'}）")
        except urllib.error.HTTPError as exc:
            last = CivitaiError(exc.code, _error_text(exc.read(4096) or b"", f"HTTP {exc.code}: {exc.reason}"))
            if exc.code not in (429, 500, 502, 503, 504):
                raise last
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = CivitaiError(0, f"网络错误: {getattr(exc, 'reason', '') or exc}")
        time.sleep(0.6 * (attempt + 1))
    raise last


def test_key() -> dict:
    key, source = api_key()
    if not key:
        return {"ok": False, "message": "还没有填写 API Key"}
    try:
        me = http_json(site_base() + "/api/v1/me", retries=0, timeout=20)
        who = me.get("username") or me.get("name") or me.get("id") or ""
        return {"ok": True, "source": source, "message": f"API Key 有效{('（用户：' + str(who) + '）') if who else ''}"}
    except CivitaiError as exc:
        if exc.status in (401, 403):
            return {"ok": False, "source": source, "message": "API Key 无效或已过期"}
        return {"ok": False, "source": source, "message": str(exc)}


# ---------------------------------------------------------------- search
def media_url(url: str, width: int = 450) -> str:
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return url
    if (parsed.hostname or "").lower() not in CIVITAI_IMAGE_HOSTS or re.search(r"\.(mp4|webm|mov|m4v)(?:$|/)", parsed.path, re.I):
        return url
    m = CIVITAI_MEDIA_ID_RE.search(parsed.path)
    if not m:
        return url
    mid = m.group(1).lower()
    return f"{CIVITAI_IMAGE_LOCATION}/{mid}/width={width},optimized=true/{mid}.jpeg"


def _is_video(img: dict) -> bool:
    url = str(img.get("url") or "").split("?", 1)[0].lower()
    return "video" in str(img.get("type") or "").lower() or bool(re.search(r"\.(mp4|webm|mov|m4v)$", url))


def group_for_base(base_model: str) -> dict | None:
    for g in GROUPS:
        if base_model in g["base_models"]:
            return g
    return None


def _local_index() -> tuple[set, set]:
    names = {os.path.basename(G.norm_name(n)).lower() for n in G.model_names()}
    shas = set()
    for entry in G._read_json(G._hash_cache_path()).values():
        if isinstance(entry, dict) and entry.get("sha256"):
            shas.add(str(entry["sha256"]).lower())
    return names, shas


def _slim_file(f: dict, names: set, shas: set) -> dict:
    hashes = f.get("hashes") if isinstance(f.get("hashes"), dict) else {}
    sha = str(hashes.get("SHA256") or "").lower()
    meta = f.get("metadata") if isinstance(f.get("metadata"), dict) else {}
    name = str(f.get("name") or "")
    ftype = str(f.get("type") or "Model")
    return {"id": f.get("id"), "name": name, "type": ftype, "primary": bool(f.get("primary")),
            "size_kb": float(f.get("sizeKB") or 0), "fp": meta.get("fp") or "", "format": meta.get("format") or "",
            "variant": meta.get("size") or "", "sha256": sha, "download_url": str(f.get("downloadUrl") or ""),
            "downloadable": ftype.lower() in DOWNLOADABLE_FILE_TYPES and os.path.splitext(name)[1].lower() in MODEL_EXTS,
            "local": (bool(sha) and sha in shas) or name.lower() in names}


def _slim_model(m: dict, names: set, shas: set, allow_nsfw: bool, image_limit: int = 12) -> dict:
    versions = []
    for idx, v in enumerate(m.get("modelVersions") or []):
        if not isinstance(v, dict):
            continue
        imgs = []
        for img in v.get("images") or []:
            if not isinstance(img, dict) or not img.get("url") or _is_video(img):
                continue
            lvl = int(img.get("nsfwLevel") or 0)
            imgs.append({"thumb": media_url(img["url"], 450), "large": media_url(img["url"], 1200), "url": img["url"],
                         "nsfw_level": lvl, "blur": (not allow_nsfw) and lvl > 1, "width": img.get("width"), "height": img.get("height")})
            if len(imgs) >= (image_limit if idx == 0 else 6):
                break
        g = group_for_base(str(v.get("baseModel") or ""))
        versions.append({"id": v.get("id"), "name": v.get("name") or "", "base_model": v.get("baseModel") or "",
                         "folder": g["folder"] if g else "", "published_at": v.get("publishedAt") or "",
                         "trained_words": [w for w in (v.get("trainedWords") or []) if isinstance(w, str)][:30],
                         "early_access": bool(v.get("earlyAccessEndsAt") or v.get("availability") == "EarlyAccess"),
                         "files": [_slim_file(f, names, shas) for f in v.get("files") or [] if isinstance(f, dict)],
                         "images": imgs})
    creator = m.get("creator") if isinstance(m.get("creator"), dict) else {}
    stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
    return {"id": m.get("id"), "name": m.get("name") or "", "type": m.get("type") or "", "nsfw": bool(m.get("nsfw")),
            "creator": creator.get("username") or "", "downloads": stats.get("downloadCount") or 0,
            "likes": stats.get("thumbsUpCount") or 0, "tags": [t for t in (m.get("tags") or []) if isinstance(t, str)][:12],
            "url": f"{site_base()}/models/{m.get('id')}", "versions": versions,
            "local": any(f["local"] for v in versions for f in v["files"])}


def _bases_for(group: str) -> list[str]:
    if group == "any":
        return []
    if group:
        g = next((x for x in GROUPS if x["id"] == group), None)
        if not g:
            raise ValueError("未知底模分组")
        return list(g["base_models"])
    return [b for g in GROUPS for b in g["base_models"]]


def search(query: str = "", group: str = "", sort: str = "Highest Rated", period: str = "AllTime", cursor: str = "", limit: int = 24) -> dict:
    cfg = load_config()
    bases = _bases_for(group)
    sort = sort if sort in SORTS else "Highest Rated"
    period = period if period in PERIODS else "AllTime"
    query = query.strip()[:200]

    def page(with_bases: bool, cur: str, lim: int):
        params = [("limit", str(lim)), ("sort", sort), ("period", period), ("nsfw", "true" if cfg["allow_nsfw"] else "false")]
        params += [("types", t) for t in MODEL_TYPES]
        if with_bases:
            params += [("baseModels", b) for b in bases]
        if query:
            params.append(("query", query))
        if cur:
            params.append(("cursor", cur) if not cur.startswith("page:") else ("page", cur[5:]))
        data = http_json(f"{site_base()}/api/v1/models?{urllib.parse.urlencode(params)}")
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        nxt = str(meta.get("nextCursor") or "")
        if not nxt and meta.get("nextPage"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(str(meta["nextPage"])).query)
            nxt = ("page:" + qs["page"][0]) if qs.get("page") else (qs.get("cursor") or [""])[0]
        return [m for m in data.get("items") or [] if isinstance(m, dict)], nxt

    def matches(m: dict) -> bool:
        return not bases or any(str(v.get("baseModel") or "") in bases for v in m.get("modelVersions") or [] if isinstance(v, dict))

    # Like Anima Tools: a text query combined with baseModels can come back empty on Civitai, so fall back to
    # the query alone and filter base models locally, walking a few pages.
    mode, _, cur = cursor.partition("|") if "|" in cursor else ("api", "", cursor)
    items, nxt = [], ""
    if mode == "api":
        raw, nxt = page(True, cur, limit)
        items = [m for m in raw if matches(m)]
        nxt = ("api|" + nxt) if nxt else ""
        if not items and query and bases and not cur:
            mode, cur = "fb", ""
    if mode == "fb":
        pages = 0
        nxt = ""
        while pages < 5 and len(items) < limit:
            raw, n = page(False, cur, 100)
            items += [m for m in raw if matches(m)]
            pages += 1
            if not n:
                break
            cur = n
            nxt = "fb|" + n
    names, shas = _local_index()
    return {"items": [_slim_model(m, names, shas, cfg["allow_nsfw"]) for m in items], "next_cursor": nxt,
            "site": cfg["site"], "allow_nsfw": cfg["allow_nsfw"]}


def model_detail(model_id: int) -> dict:
    cfg = load_config()
    data = http_json(f"{site_base()}/api/v1/models/{int(model_id)}")
    names, shas = _local_index()
    return _slim_model(data, names, shas, cfg["allow_nsfw"], image_limit=20)


# ---------------------------------------------------------------- folders / paths
def _safe_segment(value, fallback: str = "Other", max_len: int = 120) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(value or "").strip())
    text = re.sub(r"\s+", " ", text).strip(" ._")[:max_len].strip(" ._") or fallback
    if os.path.splitext(text)[0].upper() in WINDOWS_RESERVED:
        text = "_" + text
    return text


def download_root() -> str:
    roots = [p for p in folder_paths.get_folder_paths("diffusion_models")]
    for p in roots:
        if os.path.basename(os.path.normpath(p)).lower() == "diffusion_models" and os.path.isdir(p):
            return p
    for p in roots:
        if os.path.isdir(p):
            return p
    return roots[0]


def subfolders() -> list[str]:
    out = {g["folder"] for g in GROUPS}
    for root in folder_paths.get_folder_paths("diffusion_models"):
        try:
            for e in os.scandir(root):
                if e.is_dir() and not e.name.startswith("."):
                    out.add(e.name)
        except OSError:
            pass
    return sorted(out, key=str.lower)


def target_for(folder: str, filename: str) -> tuple[str, str]:
    seg = _safe_segment(folder, "") if folder else ""
    name = _safe_segment(filename, "civitai_model", 180)
    if os.path.splitext(name)[1].lower() not in MODEL_EXTS:
        name += ".safetensors"
    root = None
    if seg:
        for r in folder_paths.get_folder_paths("diffusion_models"):
            if os.path.isdir(os.path.join(r, seg)):
                root = r
                break
    root = root or download_root()
    path = os.path.join(root, seg, name) if seg else os.path.join(root, name)
    return path, os.path.relpath(path, root)


def _download_url(raw: str, version_id) -> str:
    base = site_base()
    if raw:
        p = urllib.parse.urlparse(raw)
        if (p.hostname or "").lower() in CIVITAI_HOSTS and p.path.startswith("/api/download/"):
            b = urllib.parse.urlparse(base)
            return urllib.parse.urlunparse(p._replace(scheme="https", netloc=b.netloc))
    return f"{base}/api/download/models/{int(version_id)}"


# ---------------------------------------------------------------- download jobs
def _jobs_path() -> str:
    return os.path.join(G.data_dir(), "downloads.json")


def _persist() -> None:
    with _jobs_lock:
        data = [{k: v for k, v in j.items() if not k.startswith("_")} | {"payload": j.get("_payload")} for j in _jobs.values()]
    try:
        G._write_json(_jobs_path(), data[-100:])
    except Exception:
        pass


def _load_jobs() -> None:
    global _jobs_loaded
    if _jobs_loaded:
        return
    _jobs_loaded = True
    try:
        with open(_jobs_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return
    for j in data if isinstance(data, list) else []:
        if not isinstance(j, dict) or not j.get("id"):
            continue
        payload = j.pop("payload", None)
        if j.get("status") in ("queued", "downloading", "verifying"):
            j.update(status="failed", error="ComfyUI 重启了，下载被中断，可以点「重试」", error_reason="interrupted", speed=0)
        j["_payload"] = payload
        _jobs[j["id"]] = j


def _update(job_id: str, persist: bool = True, **kw) -> None:
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(kw, updated_at=time.time())
    if persist:
        _persist()


def _ensure_workers() -> None:
    global _workers_started
    with _jobs_lock:
        if _workers_started:
            return
        _workers_started = True
    for i in range(DOWNLOAD_WORKERS):
        threading.Thread(target=_worker_loop, name=f"unet-gallery-download-{i + 1}", daemon=True).start()


def _worker_loop() -> None:
    while True:
        job_id = _queue.get()
        try:
            _run_job(job_id)
        except Exception as exc:  # never let a worker die
            _update(job_id, status="failed", error=str(exc), error_reason="unknown")
        finally:
            _queue.task_done()


def public_jobs() -> list[dict]:
    _load_jobs()
    with _jobs_lock:
        jobs = [{k: v for k, v in j.items() if not k.startswith("_")} for j in _jobs.values()]
    return sorted(jobs, key=lambda j: j.get("created_at", 0), reverse=True)


def enqueue(body: dict) -> dict:
    _load_jobs()
    model = body.get("model") if isinstance(body.get("model"), dict) else {}
    version_id, file_id = body.get("version_id"), body.get("file_id")
    version = next((v for v in model.get("versions") or [] if v.get("id") == version_id), None)
    if not version:
        raise ValueError("找不到这个版本")
    file = next((f for f in version.get("files") or [] if f.get("id") == file_id), None)
    if not file:
        raise ValueError("找不到这个文件")
    if not file.get("downloadable"):
        raise ValueError("这个文件不是扩散模型（可能是 VAE / 文本编码器 / 训练数据），不能放进 diffusion_models")
    target, rel = target_for(str(body.get("folder") or version.get("folder") or ""), str(body.get("filename") or file.get("name") or ""))
    if os.path.exists(target):
        raise ValueError(f"目标文件已存在：{rel}")
    with _jobs_lock:
        for j in _jobs.values():
            if j.get("target_path") == target and j.get("status") in ("queued", "downloading", "verifying"):
                raise ValueError("这个文件已经在下载队列里了")
        job_id = uuid.uuid4().hex[:12]
        _jobs[job_id] = {
            "id": job_id, "status": "queued", "model_id": model.get("id"), "model_name": model.get("name") or "",
            "version_id": version_id, "version_name": version.get("name") or "", "base_model": version.get("base_model") or "",
            "file_name": file.get("name") or "", "fp": file.get("fp") or "", "target_path": target, "rel_name": rel,
            "folder": os.path.dirname(rel), "total": int(float(file.get("size_kb") or 0) * 1024), "progress": 0, "speed": 0,
            "sha256_expected": str(file.get("sha256") or "").lower(), "error": "", "error_reason": "",
            "created_at": time.time(), "updated_at": time.time(), "site": load_config()["site"], "model_url": model.get("url") or "",
            "_payload": {"model": model, "version_id": version_id, "file_id": file_id, "folder": body.get("folder"), "filename": body.get("filename")},
        }
        _cancel[job_id] = threading.Event()
    _persist()
    _ensure_workers()
    _queue.put(job_id)
    return public_jobs()[0] if public_jobs() else {}


def cancel(job_id: str) -> None:
    ev = _cancel.get(job_id)
    if ev:
        ev.set()
    with _jobs_lock:
        if _jobs.get(job_id, {}).get("status") == "queued":
            _jobs[job_id].update(status="cancelled")
    _persist()


def retry(job_id: str) -> dict:
    with _jobs_lock:
        job = _jobs.get(job_id)
        payload = job.get("_payload") if job else None
        if not job or job.get("status") not in ("failed", "cancelled") or not payload:
            raise ValueError("这个任务不能重试")
        _jobs.pop(job_id, None)
    try:
        return enqueue(payload)
    except Exception:
        with _jobs_lock:
            _jobs[job_id] = job
        raise


def remove(job_id: str = "", finished: bool = False) -> None:
    with _jobs_lock:
        for jid in list(_jobs):
            if (finished or jid == job_id) and _jobs[jid].get("status") in ("completed", "failed", "cancelled"):
                _jobs.pop(jid, None)
    _persist()


class _Cancelled(Exception):
    pass


class _JobError(Exception):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def _failure(exc: Exception, has_key: bool) -> tuple[str, str]:
    if isinstance(exc, _JobError):
        return exc.reason, str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        detail = _error_text(exc.read(4096) or b"", "")
        if exc.code == 401 or (exc.code == 403 and not detail):
            if has_key:
                return "auth", "Civitai 拒绝下载：API Key 无效、过期或没有权限。请在 ⚙ 设置 里换一个 Key。"
            return "auth", "这个模型需要登录 Civitai 才能下载。请在 ⚙ 设置 里填写 Civitai API Key 后点「重试」。"
        if exc.code == 403:
            if "early access" in detail.lower():
                return "early_access", f"抢先体验（Early Access）模型，需要在 Civitai 上付费解锁：{detail}"
            return "forbidden", f"Civitai 拒绝下载：{detail}"
        if exc.code == 404:
            return "not_found", "Civitai 上找不到这个文件（可能被作者删除）"
        if exc.code == 429:
            return "rate_limited", "请求太频繁，被 Civitai 限流了，稍后点「重试」"
        return "http", f"HTTP {exc.code}: {detail or exc.reason}"
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "network", f"网络错误：{getattr(exc, 'reason', '') or exc}"
    if isinstance(exc, OSError):
        return "disk", f"写入失败：{exc}"
    return "unknown", str(exc)


def _save_civitai_info(job: dict, sha: str, final_path: str) -> None:
    payload = job.get("_payload") or {}
    model = payload.get("model") or {}
    version = next((v for v in model.get("versions") or [] if v.get("id") == job.get("version_id")), {}) or {}
    info = {  # the shape of Civitai's by-hash answer, which gallery_api.summarize_civitai reads
        "id": version.get("id"), "modelId": model.get("id"), "name": version.get("name"), "baseModel": version.get("base_model"),
        "trainedWords": version.get("trained_words") or [], "model": {"name": model.get("name"), "type": model.get("type"), "nsfw": model.get("nsfw")},
        "images": [{"url": i.get("url"), "type": "image", "nsfwLevel": i.get("nsfw_level")} for i in version.get("images") or []],
        "creator": model.get("creator"), "_checked_at": int(time.time()), "_source": "unet_gallery_download",
    }
    G._write_json(G._civitai_cache_path(sha), info)
    try:  # model description / creator / tags / sample settings, cached for offline use
        from . import civitai_notes
        civitai_notes.ensure_info_async(model.get("id"), version.get("id"))
    except Exception as exc:
        print(f"[UNet Gallery] fetching model info failed: {exc}")
    if load_config()["save_preview"]:
        listed = job["rel_name"]  # relative to the diffusion_models root, the form get_filename_list uses
        for img in (version.get("images") or [])[:3]:
            try:
                req = urllib.request.Request(media_url(img.get("url") or "", 800), headers=_headers(accept="*/*"))
                with urllib.request.urlopen(req, timeout=60) as resp:
                    G._save_preview_image(listed, resp.read())
                break
            except Exception:
                continue


def _run_job(job_id: str) -> None:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job or job.get("status") != "queued":
            return
        payload = dict(job.get("_payload") or {})
        ev = _cancel.setdefault(job_id, threading.Event())
    target = job["target_path"]
    part = target + ".part"
    key, _ = api_key()
    try:
        model = payload.get("model") or {}
        version = next((v for v in model.get("versions") or [] if v.get("id") == job["version_id"]), {}) or {}
        file = next((f for f in version.get("files") or [] if f.get("id") == payload.get("file_id")), {}) or {}
        url = _download_url(str(file.get("download_url") or ""), job["version_id"])
        os.makedirs(os.path.dirname(target), exist_ok=True)
        free = shutil.disk_usage(os.path.dirname(target)).free
        if job.get("total") and free < job["total"] + FREE_SPACE_MARGIN:
            raise _JobError("disk", f"磁盘剩余 {free / 1024 ** 3:.1f} GB，不够放这个 {job['total'] / 1024 ** 3:.1f} GB 的文件")
        _update(job_id, status="downloading", error="", error_reason="", started_at=time.time())
        req = urllib.request.Request(url, headers=_headers(key, accept="*/*"))
        h = hashlib.sha256()
        done = 0
        with _OPENER.open(req, timeout=60) as resp, open(part, "wb") as out:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype or "application/json" in ctype:
                snippet = resp.read(4096)
                if key:
                    raise _JobError("auth", "Civitai 返回的是网页/错误信息而不是模型文件：" + _error_text(snippet, "API Key 可能无效或没有权限"))
                raise _JobError("auth", "Civitai 返回的是登录页而不是模型文件：这个模型需要登录，请在 ⚙ 设置 里填写 API Key 后重试")
            total = int(resp.headers.get("Content-Length") or 0) or job.get("total") or 0
            _update(job_id, total=total)
            t0, last_t, last_b, speed = time.time(), time.time(), 0, 0.0
            while True:
                if ev.is_set():
                    raise _Cancelled()
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                done += len(chunk)
                now = time.time()
                if now - last_t >= 0.5:
                    inst = (done - last_b) / (now - last_t)
                    speed = inst if speed == 0 else speed * 0.7 + inst * 0.3
                    last_t, last_b = now, done
                    _update(job_id, persist=False, progress=done, speed=speed)
        if ev.is_set():
            raise _Cancelled()
        if job.get("total") and done < 1024 * 1024 and done < job["total"] / 2:
            raise _JobError("auth", "下载到的文件太小，不像模型文件（可能需要登录，请检查 API Key）")
        sha = h.hexdigest()
        _update(job_id, status="verifying", progress=done, speed=0, sha256=sha)
        expected = job.get("sha256_expected") or ""
        if expected and sha != expected:
            raise _JobError("verify", f"SHA256 校验失败（文件损坏或下载不完整），已删除临时文件。期望 {expected[:12]}…，实际 {sha[:12]}…")
        if os.path.exists(target):
            raise ValueError("下载期间目标位置出现了同名文件，没有覆盖")
        os.replace(part, target)
        G._store_sha256(target, sha)
        cache = getattr(folder_paths, "filename_list_cache", None)
        if isinstance(cache, dict):
            cache.pop("diffusion_models", None)
        try:
            _save_civitai_info(job, sha, target)
        except Exception as exc:
            print(f"[UNet Gallery] saving Civitai info failed: {exc}")
        _update(job_id, status="completed", progress=done, speed=0, completed_at=time.time(),
                verified=bool(expected), elapsed=round(time.time() - t0, 1))
    except _Cancelled:
        _update(job_id, status="cancelled", speed=0)
    except Exception as exc:
        if ev.is_set():
            _update(job_id, status="cancelled", speed=0)
        else:
            reason, msg = _failure(exc, bool(key))
            _update(job_id, status="failed", error=msg, error_reason=reason, speed=0)
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


# ---------------------------------------------------------------- routes
def register_routes(routes, prefix: str) -> None:
    import asyncio
    from aiohttp import web

    def err(exc, status=400):
        if isinstance(exc, CivitaiError):
            msg = str(exc)
            if exc.status in (401, 403):
                msg = "Civitai 拒绝访问（" + msg + "），请检查 ⚙ 设置 里的 API Key"
            return web.json_response({"error": msg}, status=502 if exc.status >= 500 or exc.status == 0 else 400)
        return web.json_response({"error": str(exc)}, status=status)

    async def get_config(_r):
        return web.json_response(await asyncio.to_thread(public_config))

    async def set_config(r):
        try:
            return web.json_response(await asyncio.to_thread(save_config, await r.json()))
        except Exception as exc:
            return err(exc)

    async def key_test(_r):
        return web.json_response(await asyncio.to_thread(test_key))

    async def search_api(r):
        q = r.query
        try:
            data = await asyncio.to_thread(search, q.get("query", ""), q.get("group", ""), q.get("sort", "Highest Rated"),
                                           q.get("period", "AllTime"), q.get("cursor", ""), max(1, min(int(q.get("limit", "24")), 60)))
            return web.json_response(data)
        except Exception as exc:
            return err(exc)

    async def model_api(r):
        try:
            return web.json_response(await asyncio.to_thread(model_detail, int(r.query.get("id", "0"))))
        except Exception as exc:
            return err(exc)

    async def download_api(r):
        try:
            return web.json_response(await asyncio.to_thread(enqueue, await r.json()))
        except Exception as exc:
            return err(exc)

    async def jobs_api(_r):
        return web.json_response({"jobs": await asyncio.to_thread(public_jobs)})

    async def cancel_api(r):
        body = await r.json()
        await asyncio.to_thread(cancel, str(body.get("id") or ""))
        return web.json_response({"jobs": public_jobs()})

    async def retry_api(r):
        try:
            body = await r.json()
            await asyncio.to_thread(retry, str(body.get("id") or ""))
            return web.json_response({"jobs": public_jobs()})
        except Exception as exc:
            return err(exc)

    async def remove_api(r):
        body = await r.json()
        await asyncio.to_thread(remove, str(body.get("id") or ""), bool(body.get("finished")))
        return web.json_response({"jobs": public_jobs()})

    routes.get(f"{prefix}/online/config")(get_config)
    routes.post(f"{prefix}/online/config")(set_config)
    routes.get(f"{prefix}/online/test-key")(key_test)
    routes.get(f"{prefix}/online/search")(search_api)
    routes.get(f"{prefix}/online/model")(model_api)
    routes.post(f"{prefix}/online/download")(download_api)
    routes.get(f"{prefix}/online/downloads")(jobs_api)
    routes.post(f"{prefix}/online/download/cancel")(cancel_api)
    routes.post(f"{prefix}/online/download/retry")(retry_api)
    routes.post(f"{prefix}/online/download/remove")(remove_api)
