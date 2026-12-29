"""Uploader info from Civitai for the UNet gallery: model description, version notes, trigger words, creator,
tags, stats, dates, file formats and generation settings taken from the sample images.

The by-hash answer only carries version data, so the model-level info comes from /api/v1/models/{id} and the
sample-image generation data from /api/v1/model-versions/{id}. Everything is cached (slimmed) under
user/unet_gallery_loader/civitai_info/ so it shows offline after one fetch."""
from __future__ import annotations

import ast
import json
import os
import re
import threading
import time
from collections import Counter

from . import gallery_api as G

_locks_guard = threading.Lock()
_locks: dict[int, threading.Lock] = {}
_inflight: set[str] = set()
_inflight_guard = threading.Lock()

META_FIELDS = {
    "sampler": ("sampler", "Sampler"),
    "scheduler": ("scheduler", "Schedule type", "Schedule"),
    "steps": ("steps", "Steps"),
    "cfg": ("cfgScale", "CFG scale", "cfg", "guidance"),
    "clip_skip": ("clipSkip", "Clip skip"),
    "seed": ("seed", "Seed"),
    "denoise": ("denoise", "Denoising strength"),
    "shift": ("Shift", "shift"),
}
SUMMARY_FIELDS = (("sampler", "采样器"), ("scheduler", "调度器"), ("steps", "步数"), ("cfg", "CFG"),
                  ("clip_skip", "Clip skip"), ("size", "尺寸"), ("denoise", "降噪强度"), ("shift", "Shift"))


def _dir() -> str:
    d = os.path.join(G.data_dir(), "civitai_info")
    os.makedirs(d, exist_ok=True)
    return d


def _model_path(model_id) -> str:
    return os.path.join(_dir(), f"model_{int(model_id)}.json")


def _version_path(version_id) -> str:
    return os.path.join(_dir(), f"version_{int(version_id)}.json")


def _lock_for(model_id) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(int(model_id), threading.Lock())


def _to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- fetching / caching
def _slim_model(m: dict) -> dict:
    creator = m.get("creator") if isinstance(m.get("creator"), dict) else {}
    stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
    versions = []
    for v in m.get("modelVersions") or []:
        if isinstance(v, dict) and v.get("id"):
            versions.append({"id": v.get("id"), "name": v.get("name") or "", "baseModel": v.get("baseModel") or "",
                             "description": v.get("description") or "", "createdAt": v.get("createdAt") or "",
                             "publishedAt": v.get("publishedAt") or "", "trainedWords": v.get("trainedWords") or [],
                             "stats": v.get("stats") if isinstance(v.get("stats"), dict) else {}})
    return {"id": m.get("id"), "name": m.get("name") or "", "type": m.get("type") or "", "nsfw": bool(m.get("nsfw")),
            "description": m.get("description") or "", "creator": creator.get("username") or "",
            "tags": [t if isinstance(t, str) else str((t or {}).get("name") or "") for t in (m.get("tags") or [])][:30],
            "stats": stats, "baseModels": m.get("baseModels") or [], "modelVersions": versions, "_fetched_at": int(time.time())}


def _slim_image(img: dict) -> dict:
    meta = img.get("meta")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            try:
                meta = ast.literal_eval(meta)
            except Exception:
                meta = None
    if isinstance(meta, dict):
        keep = {}
        for names in META_FIELDS.values():
            for n in names:
                if meta.get(n) not in (None, ""):
                    keep[n] = meta[n]
                    break
        for n in ("width", "height", "prompt", "negativePrompt", "Size", "size"):
            if meta.get(n) not in (None, ""):
                keep[n] = meta[n]
        meta = keep
    else:
        meta = None
    return {"url": img.get("url"), "type": img.get("type") or "image", "nsfwLevel": _to_int(img.get("nsfwLevel")) or 0,
            "width": _to_int(img.get("width")), "height": _to_int(img.get("height")), "meta": meta}


def _slim_version(v: dict) -> dict:
    files = []
    for f in v.get("files") or []:
        if isinstance(f, dict):
            meta = f.get("metadata") if isinstance(f.get("metadata"), dict) else {}
            files.append({"name": f.get("name") or "", "type": f.get("type") or "", "sizeKB": f.get("sizeKB") or 0,
                          "fp": meta.get("fp") or "", "format": meta.get("format") or "", "size": meta.get("size") or "",
                          "primary": bool(f.get("primary"))})
    return {"id": v.get("id"), "modelId": v.get("modelId"), "name": v.get("name") or "", "baseModel": v.get("baseModel") or "",
            "baseModelType": v.get("baseModelType") or "", "description": v.get("description") or "",
            "trainedWords": [w for w in (v.get("trainedWords") or []) if isinstance(w, str)],
            "createdAt": v.get("createdAt") or "", "publishedAt": v.get("publishedAt") or "", "updatedAt": v.get("updatedAt") or "",
            "stats": v.get("stats") if isinstance(v.get("stats"), dict) else {},
            "settings": v.get("settings") if isinstance(v.get("settings"), (dict, list)) else None,
            "files": files, "images": [_slim_image(i) for i in v.get("images") or [] if isinstance(i, dict) and i.get("url")][:30],
            "_fetched_at": int(time.time())}


def fetch_model(model_id, refresh: bool = False) -> tuple[dict | None, str]:
    path = _model_path(model_id)
    if not refresh and os.path.isfile(path):
        data = G._read_json(path)
        if data:
            return data, ""
    from . import civitai_online as O
    try:
        data = _slim_model(O.http_json(f"{O.site_base()}/api/v1/models/{int(model_id)}"))
        G._write_json(path, data)
        return data, ""
    except Exception as exc:
        cached = G._read_json(path) if os.path.isfile(path) else None
        return cached, f"模型介绍获取失败：{exc}"


def fetch_version(version_id, refresh: bool = False) -> tuple[dict | None, str]:
    path = _version_path(version_id)
    if not refresh and os.path.isfile(path):
        data = G._read_json(path)
        if data:
            return data, ""
    from . import civitai_online as O
    try:
        data = _slim_version(O.http_json(f"{O.site_base()}/api/v1/model-versions/{int(version_id)}"))
        G._write_json(path, data)
        return data, ""
    except Exception as exc:
        cached = G._read_json(path) if os.path.isfile(path) else None
        return cached, f"版本信息和样图参数获取失败：{exc}"


def ensure_info(model_id, version_id=None, refresh: bool = False) -> None:
    """Fetch + cache whatever is missing (used after a by-hash lookup or a download)."""
    if not _to_int(model_id):
        return
    with _lock_for(model_id):
        fetch_model(model_id, refresh)
        if _to_int(version_id):
            fetch_version(version_id, refresh)


def ensure_info_async(model_id, version_id=None) -> None:
    if not _to_int(model_id):
        return
    threading.Thread(target=ensure_info, args=(model_id, version_id), daemon=True, name="unet-gallery-info").start()


# ---------------------------------------------------------------- locating the civitai record of a local file
def civitai_record(name: str, path: str) -> tuple[dict, str]:
    """The by-hash record for a local model: from our civitai/<sha>.json cache, else from a sidecar."""
    sidecar = G.read_sidecar(path)
    sha = G.cached_sha256(path, sidecar)
    if sha and os.path.isfile(G._civitai_cache_path(sha)):
        rec = G._read_json(G._civitai_cache_path(sha))
        if rec and not rec.get("_not_found"):
            return rec, "cached"
        if rec.get("_not_found"):
            return {}, "not_found"
    civ = sidecar.get("civitai") if isinstance(sidecar.get("civitai"), dict) else {}
    if civ:
        return civ, "sidecar"
    model_id = sidecar.get("model_id") or sidecar.get("modelId")
    version_id = sidecar.get("version_id") or sidecar.get("versionId")
    if _to_int(model_id):
        return {"modelId": model_id, "id": version_id}, "sidecar_ids"
    return {}, "none"


# ---------------------------------------------------------------- summarizing
def _as_dict(v):
    return v if isinstance(v, dict) else {}


def _fmt_date(s) -> str:
    s = str(s or "")
    return s[:10] if re.match(r"\d{4}-\d{2}-\d{2}", s) else ""


def _pick(meta: dict, field: str):
    for n in META_FIELDS[field]:
        if meta.get(n) not in (None, ""):
            return meta[n]
    return None


def _sample_from_image(img: dict) -> dict:
    from . import civitai_online as O
    meta = _as_dict(img.get("meta"))
    w = _to_int(meta.get("width")) or _to_int(img.get("width"))
    h = _to_int(meta.get("height")) or _to_int(img.get("height"))
    out = {"thumb": O.media_url(img["url"], 320), "large": O.media_url(img["url"], 1200),
           "nsfw_level": _to_int(img.get("nsfwLevel")) or 0, "has_meta": bool(meta)}
    for field in META_FIELDS:
        v = _pick(meta, field)
        if v is not None:
            out[field] = v if isinstance(v, (int, float)) else str(v)[:60]
    if w and h:
        out["size"] = f"{w}×{h}"
    for src, dst in (("prompt", "prompt"), ("negativePrompt", "negative")):
        if isinstance(meta.get(src), str) and meta[src].strip():
            out[dst] = meta[src].strip()[:4000]
    return out


def _summarize_samples(samples: list[dict]) -> list[dict]:
    out = []
    for field, label in SUMMARY_FIELDS:
        c = Counter(str(s[field]).strip() for s in samples if s.get(field) not in (None, ""))
        if not c:
            continue
        top = c.most_common(3)
        total = sum(c.values())
        out.append({"field": field, "label": label, "count": total,
                    "values": [{"value": v, "count": n} for v, n in top]})
    return out


def build_info(record: dict, model: dict | None, version: dict | None, sha: str = "", file_basename: str = "") -> dict:
    from . import civitai_online as O
    model = model or {}
    rec_model = _as_dict(record.get("model"))
    version_id = _to_int(record.get("id")) or _to_int((version or {}).get("id"))
    model_id = _to_int(record.get("modelId")) or _to_int(rec_model.get("id")) or _to_int(model.get("id"))
    mv = {}
    for v in model.get("modelVersions") or []:
        if isinstance(v, dict) and _to_int(v.get("id")) == version_id:
            mv = v
            break
    ver = version or {}
    # the by-hash record itself has sample meta; prefer the version endpoint, then the record
    images = ver.get("images") or record.get("images") or []
    samples = [_sample_from_image(i) for i in images if isinstance(i, dict) and i.get("url") and str(i.get("type") or "image") == "image"][:24]
    words = ver.get("trainedWords") or record.get("trainedWords") or mv.get("trainedWords") or []
    stats = _as_dict(model.get("stats")) or _as_dict(ver.get("stats")) or _as_dict(record.get("stats"))
    files = []
    for f in ver.get("files") or record.get("files") or []:
        if isinstance(f, dict):
            meta = _as_dict(f.get("metadata"))
            files.append({"name": f.get("name") or "", "type": f.get("type") or "", "fp": meta.get("fp") or f.get("fp") or "",
                          "format": meta.get("format") or f.get("format") or "", "size": round(float(f.get("sizeKB") or 0) * 1024),
                          "this_file": bool(file_basename) and str(f.get("name") or "").lower() == file_basename.lower()})
    if sha and not any(f["this_file"] for f in files):
        for f, src in zip(files, ver.get("files") or record.get("files") or []):
            hashes = _as_dict(_as_dict(src).get("hashes"))
            if str(hashes.get("SHA256") or "").lower() == sha.lower():
                f["this_file"] = True
    try:
        site = O.site_base()
    except Exception:
        site = "https://civitai.com"
    return {
        "model_id": model_id, "version_id": version_id,
        "model_name": model.get("name") or rec_model.get("name") or record.get("model_name") or "",
        "version_name": ver.get("name") or record.get("name") or mv.get("name") or "",
        "base_model": ver.get("baseModel") or record.get("baseModel") or mv.get("baseModel") or "",
        "base_model_type": ver.get("baseModelType") or record.get("baseModelType") or "",
        "type": model.get("type") or rec_model.get("type") or "",
        "creator": model.get("creator") or (record.get("creator") if isinstance(record.get("creator"), str) else _as_dict(record.get("creator")).get("username")) or "",
        "tags": model.get("tags") or [],
        "trained_words": [w for w in words if isinstance(w, str)][:40],
        "model_description": model.get("description") or "",
        "version_description": ver.get("description") or record.get("description") or mv.get("description") or "",
        "published_at": _fmt_date(ver.get("publishedAt") or record.get("publishedAt") or mv.get("publishedAt")),
        "updated_at": _fmt_date(ver.get("updatedAt") or record.get("updatedAt")),
        "created_at": _fmt_date(ver.get("createdAt") or record.get("createdAt") or mv.get("createdAt")),
        "stats": {"downloads": stats.get("downloadCount") or 0, "likes": stats.get("thumbsUpCount") or 0,
                  "comments": stats.get("commentCount") or 0},
        "settings": ver.get("settings"),
        "files": files,
        "samples": samples,
        "sample_summary": _summarize_samples([s for s in samples if s.get("has_meta")]),
        "samples_with_meta": sum(1 for s in samples if s.get("has_meta")),
        "url": f"{site}/models/{model_id}" + (f"?modelVersionId={version_id}" if version_id else "") if model_id else "",
        "have_model": bool(model),
        "have_version": bool(version),
        "fetched_at": max(int(model.get("_fetched_at") or 0), int(ver.get("_fetched_at") or 0)),
    }


def local_info(name: str, refresh: bool = False, offline: bool = False) -> dict:
    listed, path = G.resolve(name)
    record, source = civitai_record(listed, path)
    if not record:
        return {"available": False, "source": source,
                "message": "Civitai 上没有这个文件（SHA256 查不到）。" if source == "not_found"
                else "还没有 Civitai 信息，先点「刷新 Civitai 信息」。"}
    model_id = _to_int(record.get("modelId")) or _to_int(_as_dict(record.get("model")).get("id"))
    version_id = _to_int(record.get("id"))
    errors = []
    model = version = None
    if model_id:
        with _lock_for(model_id):
            if offline:
                model = G._read_json(_model_path(model_id)) or None
            else:
                model, err = fetch_model(model_id, refresh)
                if err:
                    errors.append(err)
            if version_id:
                if offline:
                    version = G._read_json(_version_path(version_id)) or None
                else:
                    version, err = fetch_version(version_id, refresh)
                    if err:
                        errors.append(err)
    sidecar = G.read_sidecar(path)
    sha = G.cached_sha256(path, sidecar)
    info = build_info(record, model, version, sha=sha, file_basename=os.path.basename(path))
    info.update(available=True, source=source, errors=errors, key=G.norm_name(listed))
    return info


def remote_info(model_id, version_id=None, refresh: bool = False) -> dict:
    model_id = _to_int(model_id)
    if not model_id:
        raise ValueError("缺少模型 id")
    errors = []
    with _lock_for(model_id):
        model, err = fetch_model(model_id, refresh)
        if err:
            errors.append(err)
        versions = (model or {}).get("modelVersions") or []
        vid = _to_int(version_id) or (_to_int(versions[0].get("id")) if versions else None)
        version = None
        if vid:
            version, err = fetch_version(vid, refresh)
            if err:
                errors.append(err)
    info = build_info({"modelId": model_id, "id": vid}, model, version)
    info.update(available=bool(model or version), errors=errors)
    return info


# ---------------------------------------------------------------- routes
def register_routes(routes, prefix: str) -> None:
    import asyncio
    from aiohttp import web

    async def civitai_info_api(request):
        try:
            refresh = request.query.get("refresh", "") in ("1", "true")
            offline = request.query.get("offline", "") in ("1", "true")
            return web.json_response(await asyncio.to_thread(local_info, request.query.get("name", ""), refresh, offline))
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def online_info_api(request):
        try:
            refresh = request.query.get("refresh", "") in ("1", "true")
            return web.json_response(await asyncio.to_thread(remote_info, request.query.get("id", ""),
                                                             request.query.get("version", ""), refresh))
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    routes.get(f"{prefix}/civitai/info")(civitai_info_api)
    routes.get(f"{prefix}/online/info")(online_info_api)
    from . import civitai_translate
    civitai_translate.register_routes(routes, prefix)
