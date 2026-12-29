"""HTTP API for the UNet gallery: list models, serve previews, set previews, read safetensors headers,
and look a model up on Civitai by SHA256 (hash computed lazily, per model, on request)."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

import folder_paths

API_PREFIX = "/unet-gallery/api"
FOLDER_KEY = "diffusion_models"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
COMPANION_SUFFIXES = (".preview.png", ".preview.jpg", ".preview.jpeg", ".preview.webp",
                      ".png", ".jpg", ".jpeg", ".webp", ".gif")
USER_AGENT = "ComfyUI-UNet-Gallery-Loader/1.0"
PREVIEW_MAX_SIDE = 768
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_HEADER_BYTES = 256 * 1024 * 1024
HASH_CHUNK = 8 * 1024 * 1024

_lock = threading.RLock()
_jobs: dict[str, dict] = {}
_header_cache: dict[tuple, dict] = {}


# ---------------------------------------------------------------- paths / storage
def data_dir() -> str:
    d = os.path.join(folder_paths.get_user_directory(), "unet_gallery_loader")
    for sub in ("previews", "civitai"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    return d


def norm_name(name: str) -> str:
    return str(name or "").replace("\\", "/")


def model_names(force: bool = False) -> list[str]:
    if force:
        cache = getattr(folder_paths, "filename_list_cache", None)
        if isinstance(cache, dict):
            cache.pop(FOLDER_KEY, None)
    return list(folder_paths.get_filename_list(FOLDER_KEY))


def resolve(name: str) -> tuple[str, str]:
    """(listed name, absolute path) for a name that is in the diffusion_models list; ValueError otherwise."""
    wanted = norm_name(name)
    for listed in model_names():
        if norm_name(listed) == wanted:
            path = folder_paths.get_full_path(FOLDER_KEY, listed)
            if path and os.path.isfile(path):
                return listed, path
            break
    raise ValueError(f"找不到模型: {name}")


def custom_preview_path(name: str) -> str:
    key = hashlib.sha1(norm_name(name).encode("utf-8")).hexdigest()
    return os.path.join(data_dir(), "previews", key + ".webp")


def find_preview(name: str, path: str) -> str | None:
    custom = custom_preview_path(name)
    if os.path.isfile(custom):
        return custom
    stem = os.path.splitext(path)[0]
    for suffix in COMPANION_SUFFIXES:
        if os.path.isfile(stem + suffix):
            return stem + suffix
    return None


def _read_json(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read_sidecar(path: str) -> dict:
    """LoRA-Manager style <name>.metadata.json, or A1111 civitai-helper <name>.civitai.info."""
    stem = os.path.splitext(path)[0]
    meta = _read_json(stem + ".metadata.json")
    info = _read_json(stem + ".civitai.info")
    if info and not meta.get("civitai"):
        meta = dict(meta)
        meta["civitai"] = info
    return meta


def _hash_cache_path() -> str:
    return os.path.join(data_dir(), "hashes.json")


def _file_sig(path: str) -> dict:
    st = os.stat(path)
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}


def cached_sha256(path: str, sidecar: dict | None = None) -> str:
    sidecar = sidecar if sidecar is not None else read_sidecar(path)
    sha = str(sidecar.get("sha256") or "").strip().lower()
    if re.fullmatch(r"[0-9a-f]{64}", sha):
        return sha
    with _lock:
        entry = _read_json(_hash_cache_path()).get(os.path.normcase(os.path.abspath(path)))
    if isinstance(entry, dict):
        sig = _file_sig(path)
        if entry.get("size") == sig["size"] and entry.get("mtime_ns") == sig["mtime_ns"]:
            return str(entry.get("sha256") or "")
    return ""


def _store_sha256(path: str, sha: str) -> None:
    with _lock:
        cache = _read_json(_hash_cache_path())
        cache[os.path.normcase(os.path.abspath(path))] = {**_file_sig(path), "sha256": sha, "at": int(time.time())}
        _write_json(_hash_cache_path(), cache)


def _civitai_cache_path(sha: str) -> str:
    return os.path.join(data_dir(), "civitai", sha + ".json")


# ---------------------------------------------------------------- summaries
def guess_format(filename: str) -> str:
    n = filename.lower()
    for pattern, label in ((r"nvfp4", "NVFP4"), (r"w4a8", "W4A8"), (r"int4", "INT4"), (r"int8|in8\b|in8[-_.]", "INT8"),
                           (r"fp8|e4m3|e5m2", "FP8"), (r"bf16", "BF16"), (r"fp16", "FP16"), (r"fp32", "FP32")):
        if re.search(pattern, n):
            return label + (" ConvRot" if "convrot" in n and label in ("INT8", "INT4") else "")
    return ""


def summarize_civitai(version: dict) -> dict:
    if not isinstance(version, dict) or not version or version.get("_not_found"):
        return {}
    model = version.get("model") if isinstance(version.get("model"), dict) else {}
    model_id = version.get("modelId") or model.get("id")
    version_id = version.get("id")
    images = []
    for img in version.get("images") or []:
        if isinstance(img, dict) and img.get("url") and str(img.get("type") or "image") == "image":
            images.append(img["url"])
    url = ""
    if model_id:
        try:
            site = _site_base()
        except Exception:
            site = "https://civitai.com"
        url = f"{site}/models/{model_id}" + (f"?modelVersionId={version_id}" if version_id else "")
    return {
        "model_name": model.get("name") or version.get("model_name") or "",
        "version_name": version.get("name") or "",
        "base_model": version.get("baseModel") or "",
        "type": model.get("type") or "",
        "trained_words": [w for w in (version.get("trainedWords") or []) if isinstance(w, str)][:30],
        "url": url,
        "images": images[:6],
    }


def build_item(name: str, path: str) -> dict:
    st = os.stat(path)
    nn = norm_name(name)
    parts = nn.split("/")
    sidecar = read_sidecar(path)
    sha = cached_sha256(path, sidecar)
    civ_raw = sidecar.get("civitai") if isinstance(sidecar.get("civitai"), dict) and sidecar.get("civitai") else {}
    civ_status = "sidecar" if civ_raw else ""
    if not civ_raw and sha and os.path.isfile(_civitai_cache_path(sha)):
        civ_raw = _read_json(_civitai_cache_path(sha))
        civ_status = "not_found" if civ_raw.get("_not_found") else "cached"
    civ = summarize_civitai(civ_raw)
    base_model = civ.get("base_model") or (sidecar.get("base_model") if sidecar.get("base_model") not in (None, "", "Unknown") else "")
    preview = find_preview(name, path)
    remote = ""
    if not preview:
        pu = str(sidecar.get("preview_url") or "")
        if pu.startswith("http"):
            remote = pu
        elif civ.get("images"):
            from . import civitai_online
            remote = civitai_online.media_url(civ["images"][0], 450)
    version = int(os.path.getmtime(preview)) if preview else 0
    civitai_ids = {"model_id": (civ_raw.get("modelId") or (civ_raw.get("model") or {}).get("id")
                                if isinstance(civ_raw.get("model") or {}, dict) else civ_raw.get("modelId")),
                   "version_id": civ_raw.get("id")} if civ_raw and not civ_raw.get("_not_found") else None
    if civitai_ids and civitai_ids.get("model_id") and not civ.get("url"):
        vid = civitai_ids.get("version_id")
        civ["url"] = f"{_site_base()}/models/{civitai_ids['model_id']}" + (f"?modelVersionId={vid}" if vid else "")
    return {
        "name": name,
        "key": nn,
        "basename": parts[-1],
        "title": os.path.splitext(parts[-1])[0],
        "folder": "/".join(parts[:-1]),
        "size": st.st_size,
        "mtime": int(st.st_mtime),
        "format": guess_format(parts[-1]),
        "has_preview": bool(preview),
        "custom_preview": bool(preview) and preview == custom_preview_path(name),
        "preview_url": f"{API_PREFIX}/preview?name={urllib.parse.quote(nn)}&v={version}" if preview else "",
        "remote_preview": remote,
        "base_model": base_model or "",
        "sha256": sha,
        "civitai": civ,
        "civitai_status": civ_status,
        "civitai_ids": civitai_ids,
        "notes": str(sidecar.get("notes") or "")[:2000],
    }


def list_items(force: bool = False) -> dict:
    items = []
    for name in model_names(force):
        path = folder_paths.get_full_path(FOLDER_KEY, name)
        if not path or not os.path.isfile(path):
            continue
        try:
            items.append(build_item(name, path))
        except Exception as exc:  # one broken file must not hide the rest
            items.append({"name": name, "key": norm_name(name), "basename": os.path.basename(norm_name(name)),
                          "title": name, "folder": "", "size": 0, "mtime": 0, "error": str(exc)})
    return {"items": items, "roots": list(folder_paths.get_folder_paths(FOLDER_KEY))}


def read_header_summary(path: str) -> dict:
    if not path.lower().endswith((".safetensors", ".sft")):
        return {"supported": False, "message": "只能读取 safetensors 文件头"}
    sig = (os.path.normcase(path), *_file_sig(path).values())
    with _lock:
        if sig in _header_cache:
            return _header_cache[sig]
    with open(path, "rb") as f:
        (length,) = struct.unpack("<Q", f.read(8))
        if length <= 0 or length > MAX_HEADER_BYTES:
            raise ValueError("safetensors 文件头大小异常")
        header = json.loads(f.read(length).decode("utf-8"))
    meta = header.pop("__metadata__", None) or {}
    by_count, by_bytes = Counter(), Counter()
    params = 0
    quant_layers = 0
    for key, info in header.items():
        if not isinstance(info, dict):
            continue
        dt = str(info.get("dtype") or "?")
        offs = info.get("data_offsets") or [0, 0]
        by_count[dt] += 1
        by_bytes[dt] += max(0, int(offs[1]) - int(offs[0]))
        if key.endswith(".comfy_quant"):
            quant_layers += 1
        n = 1
        for d in info.get("shape") or []:
            n *= int(d)
        if not key.endswith((".comfy_quant", "scale", "scale_weight", "input_scale")):
            params += n
    total = sum(by_bytes.values()) or 1
    dtypes = [{"dtype": k, "tensors": by_count[k], "share": round(v * 100 / total, 1)} for k, v in by_bytes.most_common()]
    meta_out = {}
    if isinstance(meta, dict):
        for k, v in meta.items():
            if isinstance(v, str) and len(v) <= 400 and len(meta_out) < 24:
                meta_out[k] = v
    result = {"supported": True, "tensors": sum(by_count.values()), "params": params, "dtypes": dtypes,
              "quant_layers": quant_layers, "metadata": meta_out}
    with _lock:
        _header_cache[sig] = result
    return result


# ---------------------------------------------------------------- previews
def _save_preview_image(name: str, raw: bytes) -> str:
    from PIL import Image  # ComfyUI core dependency

    img = Image.open(io.BytesIO(raw))
    img.load()
    if getattr(img, "is_animated", False):
        img.seek(0)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    img.thumbnail((PREVIEW_MAX_SIDE, PREVIEW_MAX_SIDE))
    out = custom_preview_path(name)
    tmp = out + ".tmp"
    img.save(tmp, format="WEBP", quality=90)
    os.replace(tmp, out)
    return out


def _decode_data_url(data: str) -> bytes:
    if "," in data and data.strip().startswith("data:"):
        data = data.split(",", 1)[1]
    raw = base64.b64decode(data)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("图片太大（上限 40 MB）")
    return raw


def _inside(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([os.path.abspath(path), os.path.abspath(root)]) == os.path.abspath(root)
    except ValueError:
        return False


def _latest_output_image() -> str | None:
    root = folder_paths.get_output_directory()
    best, best_m = None, -1.0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            if fn.lower().endswith(IMAGE_EXTS):
                p = os.path.join(dirpath, fn)
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                if m > best_m:
                    best, best_m = p, m
    return best


def _image_from_ref(ref: dict) -> str | None:
    if not isinstance(ref, dict) or not ref.get("filename"):
        return None
    kind = str(ref.get("type") or "output")
    root = folder_paths.get_directory_by_type(kind)
    if not root:
        return None
    p = os.path.join(root, str(ref.get("subfolder") or ""), os.path.basename(str(ref["filename"])))
    return p if _inside(p, root) and os.path.isfile(p) else None


# ---------------------------------------------------------------- civitai
def _config() -> dict:
    return _read_json(os.path.join(data_dir(), "config.json"))


def _site_base() -> str:
    from . import civitai_online
    return civitai_online.site_base()


def _http_get(url: str, timeout: int = 30) -> bytes:
    from . import civitai_online
    headers = {"User-Agent": USER_AGENT}
    key = civitai_online.api_key()[0]
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if key and host in civitai_online.CIVITAI_HOSTS:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, headers=headers)
    from . import civitai_online
    with civitai_online._OPENER.open(req, timeout=timeout) as resp:
        return resp.read()


def _set_job(name: str, **kw) -> None:
    with _lock:
        job = _jobs.setdefault(norm_name(name), {})
        job.update(kw, updated=time.time())


def sha256_file(path: str, on_progress=None) -> str:
    h = hashlib.sha256()
    total = os.path.getsize(path) or 1
    done = 0
    last = 0.0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(HASH_CHUNK)
            if not chunk:
                break
            h.update(chunk)
            done += len(chunk)
            now = time.time()
            if on_progress and now - last > 0.5:
                on_progress(done / total)
                last = now
    return h.hexdigest()


def _civitai_job(name: str, path: str, rehash: bool) -> None:
    try:
        sha = "" if rehash else cached_sha256(path)
        if not sha:
            _set_job(name, state="hashing", progress=0.0, message="正在计算 SHA256…")
            sha = sha256_file(path, lambda p: _set_job(name, progress=round(p, 4)))
            _store_sha256(path, sha)
        _set_job(name, state="querying", progress=1.0, message="正在查询 Civitai…", sha256=sha)
        try:
            data = json.loads(_http_get(f"{_site_base()}/api/v1/model-versions/by-hash/{sha}").decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                _write_json(_civitai_cache_path(sha), {"_not_found": True, "checked_at": int(time.time())})
                _set_job(name, state="done", message="Civitai 上没有这个文件（私有合并、自己量化或改过的文件都会这样）", found=False)
                return
            raise
        data["_checked_at"] = int(time.time())
        _write_json(_civitai_cache_path(sha), data)
        msg = "已获取 Civitai 信息"
        try:  # model description / creator / tags and sample-image settings (cached for offline use)
            from . import civitai_notes
            _set_job(name, message="正在获取模型介绍和样图参数…")
            civitai_notes.ensure_info(data.get("modelId") or (data.get("model") or {}).get("id"), data.get("id"), refresh=True)
            msg += "（含模型介绍）"
        except Exception as exc:
            print(f"[UNet Gallery] fetching model info failed: {exc}")
        listed, _ = resolve(name)
        if not find_preview(listed, path):
            from . import civitai_online
            for url in summarize_civitai(data).get("images", [])[:3]:
                try:
                    _save_preview_image(listed, _http_get(civitai_online.media_url(url, 800), timeout=60))
                    msg += "，并下载了预览图"
                    break
                except Exception:
                    continue
        _set_job(name, state="done", message=msg, found=True)
    except Exception as exc:
        _set_job(name, state="error", message=f"失败: {exc}")


_batch_state: dict = {
    "running": False,
    "cancel_requested": False,
    "total": 0,
    "done": 0,
    "matched": 0,
    "not_found": 0,
    "failed": 0,
    "skipped": 0,
    "current_name": "",
    "current_message": "",
    "current_progress": 0.0,
    "started_at": 0,
    "finished_at": 0,
    "last_updated_key": "",
    "summary": "",
}


def _batch_snapshot() -> dict:
    with _lock:
        snap = dict(_batch_state)
        cur = snap.get("current_name") or ""
        if cur and snap.get("running"):
            j = _jobs.get(norm_name(cur)) or {}
            snap["current_progress"] = float(j.get("progress") or 0.0)
            snap["current_message"] = str(j.get("message") or j.get("state") or "")
        return snap


def _batch_worker(targets: list[tuple[str, str]], rehash: bool, skipped: int) -> None:
    try:
        for name, path in targets:
            with _lock:
                if _batch_state.get("cancel_requested"):
                    break
                _batch_state["current_name"] = norm_name(name)
                _batch_state["current_message"] = "准备计算哈希…"
                _batch_state["current_progress"] = 0.0
                _jobs[norm_name(name)] = {"state": "queued", "progress": 0.0, "message": "排队中…", "updated": time.time()}
            _civitai_job(name, path, rehash)
            with _lock:
                j = _jobs.get(norm_name(name)) or {}
                st = j.get("state")
                if st == "done" and j.get("found"):
                    _batch_state["matched"] += 1
                elif st == "done":
                    _batch_state["not_found"] += 1
                else:
                    _batch_state["failed"] += 1
                _batch_state["done"] += 1
                _batch_state["last_updated_key"] = norm_name(name)
    finally:
        with _lock:
            cancelled = bool(_batch_state.get("cancel_requested"))
            m = _batch_state["matched"]
            nf = _batch_state["not_found"]
            fl = _batch_state["failed"]
            dn = _batch_state["done"]
            tot = _batch_state["total"]
            _batch_state["running"] = False
            _batch_state["cancel_requested"] = False
            _batch_state["current_name"] = ""
            _batch_state["current_progress"] = 1.0 if not cancelled else _batch_state.get("current_progress", 0.0)
            _batch_state["finished_at"] = int(time.time())
            _batch_state["summary"] = (
                f"{'已停止' if cancelled else '匹配完成'}：处理 {dn}/{tot} 个（命中 {m} · 未找到 {nf} · 失败 {fl}"
                + (f" · 跳过已有 {skipped}" if skipped else "")
                + "）"
            )
            _batch_state["current_message"] = _batch_state["summary"]



# ---------------------------------------------------------------- delete (permanent)
SIDECAR_SUFFIXES = (".preview.png", ".preview.jpg", ".preview.jpeg", ".preview.webp", ".preview.gif",
                    ".png", ".jpg", ".jpeg", ".webp", ".gif",
                    ".json", ".metadata.json", ".civitai.info", ".info", ".txt")


def _model_roots() -> list[str]:
    roots = []
    for r in folder_paths.get_folder_paths(FOLDER_KEY):
        try:
            roots.append(os.path.normcase(os.path.realpath(r)))
        except Exception:
            pass
    return roots


def _inside_model_roots(path: str) -> bool:
    real = os.path.normcase(os.path.realpath(path))
    for root in _model_roots():
        try:
            if os.path.commonpath([real, root]) == root and real != root:
                return True
        except ValueError:
            continue
    return False


def _try_release_comfy_model_locks() -> None:
    import gc
    try:
        import comfy.model_management as mm
        mm.unload_all_models()
        if hasattr(mm, "cleanup_models"):
            mm.cleanup_models()
        if hasattr(mm, "cleanup_models_gc"):
            mm.cleanup_models_gc()
        if hasattr(mm, "free_model_pins"):
            try:
                mm.free_model_pins()
            except TypeError:
                pass
        mm.soft_empty_cache()
    except Exception:
        pass
    gc.collect()
    time.sleep(0.25)


def move_to_recycle_bin(paths: list[str]) -> None:
    """Permanently delete files directly (no Recycle Bin)."""
    paths = [os.path.abspath(p) for p in paths if p and os.path.exists(p)]
    if not paths:
        return
    errors = []
    for p in paths:
        try:
            os.remove(p)
        except OSError as exc:
            errors.append(f"{os.path.basename(p)}: {exc}")
    if errors:
        raise RuntimeError("直接删除失败: " + "; ".join(errors))


def _forget_caches(path: str, name: str) -> None:
    key = os.path.normcase(os.path.abspath(path))
    with _lock:
        hp = _hash_cache_path()
        cache = _read_json(hp)
        hit = [k for k in cache if os.path.normcase(k) == key]
        if hit:
            for k in hit:
                cache.pop(k, None)
            _write_json(hp, cache)
        for sig in [k for k in _header_cache if k and k[0] == key]:
            _header_cache.pop(sig, None)
        _jobs.pop(norm_name(name), None)
    custom = custom_preview_path(name)
    if os.path.isfile(custom):
        move_to_recycle_bin([custom])


def delete_model(name: str) -> dict:
    listed, path = resolve(name)
    if not _inside_model_roots(path):
        raise PermissionError("拒绝删除：文件不在 ComfyUI 模型文件夹内: " + path)
    stem = os.path.splitext(path)[0]
    sidecars = []
    for suf in SIDECAR_SUFFIXES:
        p = stem + suf
        if os.path.isfile(p) and os.path.normcase(os.path.realpath(p)) != os.path.normcase(os.path.realpath(path)) \
                and _inside_model_roots(p):
            sidecars.append(p)
    try:
        move_to_recycle_bin([path])
    except RuntimeError:
        # The model may still be loaded / memory-mapped by ComfyUI on Windows.
        _try_release_comfy_model_locks()
        try:
            move_to_recycle_bin([path])
        except RuntimeError as exc:
            raise RuntimeError(
                f"{exc}。提示：该模型可能仍被 ComfyUI 当前会话或其他程序占用（Windows 不允许删除正在打开的文件），请先释放显存/卸载模型或重启 ComfyUI 后再删。"
            ) from exc
    if os.path.exists(path):
        raise RuntimeError("删除失败，文件仍在原处")
    moved, failed = [], []
    for p in sidecars:
        try:
            move_to_recycle_bin([p])
            moved.append(os.path.basename(p))
        except Exception as exc:
            failed.append(os.path.basename(p) + ": " + str(exc))
    warn = ""
    try:
        _forget_caches(path, listed)
    except Exception as exc:
        warn = "清理缓存时出错: " + str(exc)
    model_names(True)
    return {"ok": True, "name": norm_name(listed), "recycled": os.path.basename(path), "sidecars": moved,
            "sidecar_errors": failed, "warning": warn}


# ---------------------------------------------------------------- routes
def register_routes() -> bool:
    try:
        from aiohttp import web
        from server import PromptServer
    except Exception:
        return False
    import asyncio

    routes = PromptServer.instance.routes

    def err(exc, status=400):
        return web.json_response({"error": str(exc)}, status=status)

    async def list_api(request):
        try:
            force = request.query.get("force", "") in ("1", "true")
            return web.json_response(await asyncio.to_thread(list_items, force))
        except Exception as exc:
            return err(exc, 500)

    async def item_api(request):
        try:
            name, path = resolve(request.query.get("name", ""))
            return web.json_response(await asyncio.to_thread(build_item, name, path))
        except Exception as exc:
            return err(exc)

    async def preview_api(request):
        try:
            name, path = resolve(request.query.get("name", ""))
            p = find_preview(name, path)
            if not p:
                return web.Response(status=404)
            return web.FileResponse(p, headers={"Cache-Control": "max-age=86400"})
        except Exception as exc:
            return err(exc, 404)

    async def header_api(request):
        try:
            _, path = resolve(request.query.get("name", ""))
            return web.json_response(await asyncio.to_thread(read_header_summary, path))
        except Exception as exc:
            return err(exc)

    async def set_preview_api(request):
        try:
            body = await request.json()
            name, path = resolve(body.get("name", ""))
            if body.get("image"):
                raw = _decode_data_url(str(body["image"]))
            else:
                src = _image_from_ref(body.get("ref") or {}) or await asyncio.to_thread(_latest_output_image)
                if not src:
                    return err("没有找到生成过的图片")
                with open(src, "rb") as f:
                    raw = f.read()
            await asyncio.to_thread(_save_preview_image, name, raw)
            return web.json_response(await asyncio.to_thread(build_item, name, path))
        except Exception as exc:
            return err(exc)

    async def delete_preview_api(request):
        try:
            body = await request.json()
            name, path = resolve(body.get("name", ""))
            p = custom_preview_path(name)
            if os.path.isfile(p):
                os.remove(p)
            return web.json_response(await asyncio.to_thread(build_item, name, path))
        except Exception as exc:
            return err(exc)

    async def civitai_refresh_api(request):
        try:
            body = await request.json()
            name, path = resolve(body.get("name", ""))
            key = norm_name(name)
            with _lock:
                job = _jobs.get(key)
                if job and job.get("state") in ("hashing", "querying"):
                    return web.json_response(job)
                _jobs[key] = {"state": "queued", "progress": 0.0, "message": "排队中…", "updated": time.time()}
            threading.Thread(target=_civitai_job, args=(name, path, bool(body.get("rehash"))), daemon=True,
                             name="unet-gallery-civitai").start()
            return web.json_response(_jobs[key])
        except Exception as exc:
            return err(exc)

    async def civitai_status_api(request):
        with _lock:
            job = dict(_jobs.get(norm_name(request.query.get("name", ""))) or {"state": "idle"})
        return web.json_response(job)

    async def civitai_batch_start_api(request):
        try:
            body = await request.json() if request.can_read_body else {}
        except Exception:
            body = {}
        try:
            with _lock:
                if _batch_state.get("running"):
                    return web.json_response(_batch_snapshot())
            folder = norm_name(str(body.get("folder") or "")).strip("/")
            only_missing = body.get("only_missing", True)
            include_not_found = bool(body.get("include_not_found", False))
            rehash = bool(body.get("rehash", False))
            req_names = body.get("names") or []
            items = (await asyncio.to_thread(list_items, False)).get("items") or []
            targets: list[tuple[str, str]] = []
            skipped = 0
            for it in items:
                key = it["key"]
                if req_names and key not in req_names and it["name"] not in req_names:
                    continue
                if folder and not (it["folder"] == folder or it["folder"].startswith(folder + "/")):
                    continue
                cst = it.get("civitai_status") or ""
                if only_missing and (cst in ("cached", "sidecar") or (cst == "not_found" and not include_not_found)):
                    skipped += 1
                    continue
                full_path = folder_paths.get_full_path(FOLDER_KEY, it["name"])
                if full_path and os.path.isfile(full_path):
                    targets.append((it["name"], full_path))
            with _lock:
                if _batch_state.get("running"):
                    return web.json_response(_batch_snapshot())
                _batch_state.update({
                    "running": bool(targets),
                    "cancel_requested": False,
                    "total": len(targets),
                    "done": 0,
                    "matched": 0,
                    "not_found": 0,
                    "failed": 0,
                    "skipped": skipped,
                    "current_name": norm_name(targets[0][0]) if targets else "",
                    "current_message": "正在启动批量哈希匹配…" if targets else f"没有需要匹配的模型（跳过已有 {skipped} 个）",
                    "current_progress": 0.0,
                    "started_at": int(time.time()),
                    "finished_at": 0 if targets else int(time.time()),
                    "last_updated_key": "",
                    "summary": "" if targets else f"没有需要匹配的模型（跳过已有 {skipped} 个）",
                })
            if targets:
                threading.Thread(target=_batch_worker, args=(targets, rehash, skipped), daemon=True,
                                 name="unet-gallery-civitai-batch").start()
            return web.json_response(_batch_snapshot())
        except Exception as exc:
            return err(exc)

    async def civitai_batch_status_api(request):
        return web.json_response(_batch_snapshot())

    async def civitai_batch_cancel_api(request):
        with _lock:
            if _batch_state.get("running"):
                _batch_state["cancel_requested"] = True
                _batch_state["current_message"] = "正在停止（当前文件结束后停下）…"
        return web.json_response(_batch_snapshot())

    async def model_delete_api(request):
        try:
            body = await request.json()
            return web.json_response(await asyncio.to_thread(delete_model, str(body.get("name", ""))))
        except PermissionError as exc:
            return err(exc, 403)
        except Exception as exc:
            return err(exc)

    routes.get(f"{API_PREFIX}/list")(list_api)
    routes.get(f"{API_PREFIX}/item")(item_api)
    routes.get(f"{API_PREFIX}/preview")(preview_api)
    routes.get(f"{API_PREFIX}/header")(header_api)
    routes.post(f"{API_PREFIX}/preview/set")(set_preview_api)
    routes.post(f"{API_PREFIX}/preview/delete")(delete_preview_api)
    routes.post(f"{API_PREFIX}/model/delete")(model_delete_api)
    routes.post(f"{API_PREFIX}/civitai/refresh")(civitai_refresh_api)
    routes.get(f"{API_PREFIX}/civitai/status")(civitai_status_api)
    routes.post(f"{API_PREFIX}/civitai/batch")(civitai_batch_start_api)
    routes.get(f"{API_PREFIX}/civitai/batch/status")(civitai_batch_status_api)
    routes.post(f"{API_PREFIX}/civitai/batch/cancel")(civitai_batch_cancel_api)
    from . import civitai_online
    civitai_online.register_routes(routes, API_PREFIX)
    from . import civitai_notes
    civitai_notes.register_routes(routes, API_PREFIX)
    from . import ai_recommend
    ai_recommend.register_routes(routes, API_PREFIX)
    return True
