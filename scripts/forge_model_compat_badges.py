import json
import os
import re
import struct
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from modules import extra_networks, script_callbacks, sd_models, shared, ui_extra_networks


ENDPOINT_BASE = "/forge-model-compat-badges"
ALLOWED_PAGES = {"checkpoints", "lora"}
VALID_TYPES = {
    "Unknown",
    "sd",
    "sd2",
    "xl",
    "lcm",
    "pony",
    "il",
    "noob",
    "flux",
    "klein",
    "qwen",
    "lumina",
    "zit",
    "wan",
    "wan-video",
    "video",
    "pixart",
    "cascade",
    "aura",
    "chroma",
    "hidream",
    "kolors",
    "playground",
    "anima",
    "ernie",
}
EXTENSION_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OVERRIDE_FILE = os.path.join(EXTENSION_DIR, "model_type_overrides.json")
_file_type_cache = {}
_override_cache = None
UNKNOWN_DETAIL = {"type": "Unknown", "source": "", "evidence": "", "confidence": 0}


def compact(value):
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def normalize_version(value):
    text = str(value or "").strip()
    if not text:
        return "Unknown"

    text = text.replace("SdVersion.", "").replace("SDVersion.", "").strip()
    lowered = compact(text)

    aliases = {compact(key): value for key, value in {
        "sd": "sd",
        "sd1": "sd",
        "sd15": "sd",
        "stable diffusion 1.5": "sd",
        "stablediffusion15": "sd",
        "sd14": "sd",
        "stablediffusion14": "sd",
        "sd2": "sd2",
        "sd21": "sd2",
        "stablediffusion21": "sd2",
        "xl": "xl",
        "lcm": "lcm",
        "sdxl": "xl",
        "sdxl10": "xl",
        "sdxl09": "xl",
        "sdxlbasev10": "xl",
        "sdxlbasev1": "xl",
        "sdxllcm": "xl",
        "sdxllightning": "xl",
        "sdxlhyper": "xl",
        "sdxldistilled": "xl",
        "sdxlturbo": "xl",
        "turbolcm": "lcm",
        "stablediffusionxl10": "xl",
        "stablediffusionxlv1base": "xl",
        "stablediffusionxlv10base": "xl",
        "stablediffusionxlv1baselora": "xl",
        "animagine": "xl",
        "animaginexl": "xl",
        "pony": "pony",
        "ponyv7": "pony",
        "illustrious": "il",
        "illustrious01": "il",
        "il": "il",
        "ilxl": "il",
        "noobai": "noob",
        "noob": "noob",
        "flux": "flux",
        "flux1": "flux",
        "flux1d": "flux",
        "flux1s": "flux",
        "fluxkontext": "flux",
        "fluxkrea": "flux",
        "flux2": "klein",
        "klein": "klein",
        "qwen": "qwen",
        "qwenimage": "qwen",
        "qwen2": "qwen",
        "qwenimage2": "qwen",
        "lumina": "lumina",
        "luminaimage": "lumina",
        "zit": "zit",
        "zimage": "zit",
        "zimagebase": "zit",
        "zimageturbo": "zit",
        "wan": "wan",
        "wan21": "wan",
        "wan22": "wan",
        "wan27": "wan",
        "wan2.1": "wan",
        "wan2.2": "wan",
        "wan2.7": "wan",
        "wanimage": "wan",
        "wanvideo": "wan-video",
        "ltxv": "video",
        "hunyuanvideo": "video",
        "pixart": "pixart",
        "pixarta": "pixart",
        "pixartsigma": "pixart",
        "pixarte": "pixart",
        "stablecascade": "cascade",
        "auraflow": "aura",
        "chroma": "chroma",
        "hidream": "hidream",
        "kolors": "kolors",
        "playgroundv2": "playground",
        "anima": "anima",
        "animabase": "anima",
        "animapreview": "anima",
        "ernie": "ernie",
    }.items()}

    return aliases.get(lowered, "Unknown")


FUZZY_PATTERNS = (
    ("noob", (r"noob(?:ai|xl|v?\d|[^a-z0-9]|$)", r"anynoob")),
    ("il", (r"illustrious", r"(?<![a-z0-9])il(?:xl|v?\d|[^a-z0-9]|$)")),
    ("pony", (r"pony(?:v?\d|diffusion|[^a-z0-9]|$)",)),
    ("xl", (r"sdxl", r"stable[^a-z0-9]*diffusion[^a-z0-9]*xl", r"animagine", r"(?<![a-z0-9])xl(?:v?\d|base|[^a-z0-9]|$)")),
    ("lcm", (r"(?<![a-z0-9])lcm(?:[^a-z0-9]|$)", r"turbo[^a-z0-9]*lcm")),
    ("sd2", (r"sd[^a-z0-9]*2(?:\.?1|\.?0)?", r"stable[^a-z0-9]*diffusion[^a-z0-9]*2")),
    ("sd", (r"sd[^a-z0-9]*1(?:\.?5|\.?4)?", r"stable[^a-z0-9]*diffusion[^a-z0-9]*1(?:\.?5|\.?4)?")),
    ("klein", (r"flux[^a-z0-9]*2", r"klein")),
    ("flux", (r"flux[^a-z0-9]*(?:1|kontext|krea|dev|schnell|d|s|$)",)),
    ("qwen", (r"qwen(?:image|2|[^a-z0-9]|$)",)),
    ("zit", (r"z[^a-z0-9]*image", r"(?<![a-z0-9])zit(?:[^a-z0-9]|$)")),
    ("wan-video", (r"wan[^a-z0-9]*video",)),
    ("wan", (r"wan(?:image|2(?:\.?[127]|2)?|[^a-z0-9]|$)",)),
    ("anima", (r"anima(?:base|preview|v?\d|[^a-z0-9]|$)", r"lora_anima")),
    ("lumina", (r"lumina",)),
    ("pixart", (r"pixart",)),
    ("cascade", (r"stable[^a-z0-9]*cascade", r"cascade")),
    ("aura", (r"aura[^a-z0-9]*flow",)),
    ("chroma", (r"chroma",)),
    ("hidream", (r"hidream",)),
    ("kolors", (r"kolors",)),
    ("playground", (r"playground[^a-z0-9]*v?2",)),
    ("ernie", (r"ernie",)),
    ("video", (r"ltxv", r"hunyuan[^a-z0-9]*video", r"kling", r"veo", r"sora")),
)

TYPE_PRIORITY = {
    "noob": 80,
    "il": 75,
    "pony": 70,
    "anima": 68,
    "xl": 50,
    "lcm": 20,
}


def candidate(version, score, source, value):
    return {
        "type": version,
        "score": score,
        "source": source,
        "evidence": str(value or "")[:180],
    }


def override_detail(version, key):
    return {
        "type": version if version in VALID_TYPES else "Unknown",
        "source": "user override",
        "evidence": key,
        "confidence": 1000,
    }


def load_overrides():
    global _override_cache
    if _override_cache is not None:
        return _override_cache

    try:
        with open(OVERRIDE_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        data = {"overrides": {}}
    except Exception as exc:
        print(f"[ModelCompatBadges] Failed to read overrides from {OVERRIDE_FILE}: {exc}")
        data = {"overrides": {}}

    if not isinstance(data, dict):
        data = {"overrides": {}}
    if not isinstance(data.get("overrides"), dict):
        data["overrides"] = {}

    _override_cache = data
    return _override_cache


def save_overrides(data):
    global _override_cache
    os.makedirs(os.path.dirname(OVERRIDE_FILE), exist_ok=True)
    temp_file = OVERRIDE_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(temp_file, OVERRIDE_FILE)
    _override_cache = data


def normalized_filename_key(filename):
    if not filename:
        return ""
    try:
        filename = os.path.abspath(str(filename))
    except Exception:
        filename = str(filename)
    return os.path.normcase(filename)


def override_keys(page_name, name="", filename=""):
    keys = []
    file_key = normalized_filename_key(filename)
    if page_name and file_key:
        keys.append(f"{page_name}|file|{file_key}")
    if page_name and name:
        keys.append(f"{page_name}|name|{str(name).strip()}")
    return keys


def item_override_detail(page_name, name="", item=None):
    filename = item.get("filename") if isinstance(item, dict) else ""
    item_name = name or (item.get("name") if isinstance(item, dict) else "")
    overrides = load_overrides().get("overrides", {})
    for key in override_keys(page_name, item_name, filename):
        entry = overrides.get(key)
        if isinstance(entry, dict):
            version = normalize_version(entry.get("type"))
            if version in VALID_TYPES:
                return override_detail(version, key)
    return dict(UNKNOWN_DETAIL)


def set_item_override(page_name, name, item, version):
    data = load_overrides()
    overrides = data.setdefault("overrides", {})
    filename = item.get("filename") if isinstance(item, dict) else ""
    keys = override_keys(page_name, name, filename)
    if not keys:
        raise ValueError("Missing card identity")

    if str(version).lower() == "auto":
        for key in keys:
            overrides.pop(key, None)
        save_overrides(data)
        return dict(UNKNOWN_DETAIL)

    normalized = normalize_version(version)
    if normalized not in VALID_TYPES:
        raise ValueError(f"Unsupported model type: {version}")

    key = keys[0]
    overrides[key] = {
        "type": normalized,
        "page": page_name,
        "name": name,
        "filename": normalized_filename_key(filename),
        "updated_at": int(time.time()),
    }

    if len(keys) > 1 and keys[1] in overrides:
        overrides.pop(keys[1], None)

    save_overrides(data)
    return override_detail(normalized, key)


def text_family_candidates(value, score, source):
    if isinstance(value, (list, tuple, set)):
        found = []
        for item in value:
            found.extend(text_family_candidates(item, score, source))
        return found

    if isinstance(value, dict):
        found = []
        for key, item in value.items():
            found.extend(text_family_candidates(key, max(1, score - 8), source))
            found.extend(text_family_candidates(item, score, source))
        return found

    if value is None:
        return []

    text = str(value).strip()
    if not text:
        return []

    parsed = None
    if text[:1] in "[{":
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = None
    if parsed is not None:
        return text_family_candidates(parsed, score, source)

    normalized = normalize_version(text)
    if normalized != "Unknown":
        return [candidate(normalized, score, source, text)]

    lowered = text.lower()
    found = []
    seen = set()
    for version, patterns in FUZZY_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, lowered):
                if version not in seen:
                    found.append(candidate(version, score, source, text))
                    seen.add(version)
                break
    return found


def choose_candidate(candidates):
    filtered = [item for item in candidates if item.get("type") != "Unknown"]
    if not filtered:
        return dict(UNKNOWN_DETAIL)

    filtered.sort(key=lambda item: (item["score"], TYPE_PRIORITY.get(item["type"], 0)), reverse=True)
    best = filtered[0]

    if best["type"] == "xl" and best["score"] >= 85:
        refinements = [
            item for item in filtered
            if item["type"] in {"pony", "il", "noob"} and item["score"] >= 58
        ]
        if refinements:
            refinements.sort(key=lambda item: (item["score"], TYPE_PRIORITY.get(item["type"], 0)), reverse=True)
            best = refinements[0]

    same_score_conflicts = {
        item["type"] for item in filtered
        if item["score"] == best["score"] and item["type"] != best["type"]
    }
    if same_score_conflicts:
        if TYPE_PRIORITY.get(best["type"], 0) == 0:
            return {
                "type": "Unknown",
                "source": "conflicting metadata",
                "evidence": ", ".join(sorted({best["type"], *same_score_conflicts})),
                "confidence": best["score"],
            }

    return {
        "type": best["type"],
        "source": best["source"],
        "evidence": best["evidence"],
        "confidence": best["score"],
    }


def infer_detail_from_text(value, score=20, source="text"):
    return choose_candidate(text_family_candidates(value, score, source))


def infer_version_from_text(value):
    return infer_detail_from_text(value).get("type", "Unknown")


def detect_from_metadata(metadata, include_text=False, source_prefix="metadata"):
    if not isinstance(metadata, dict):
        return dict(UNKNOWN_DETAIL)

    candidates = []

    user_direct_keys = (
        "sd_version_str",
        "sd version",
        "baseModel",
        "base_model",
        "base model",
    )
    for key in user_direct_keys:
        candidates.extend(text_family_candidates(metadata.get(key), 100, f"{source_prefix}.{key}"))

    strong_keys = (
        "ss_base_model_version",
        "modelspec.architecture",
        "modelspec.implementation",
    )
    for key in strong_keys:
        candidates.extend(text_family_candidates(metadata.get(key), 95, f"{source_prefix}.{key}"))

    module_keys = (
        "ss_network_module",
        "network_module",
    )
    for key in module_keys:
        candidates.extend(text_family_candidates(metadata.get(key), 88, f"{source_prefix}.{key}"))

    model = metadata.get("model")
    if isinstance(model, dict):
        candidates.extend(text_family_candidates(model.get("baseModel"), 92, f"{source_prefix}.model.baseModel"))

    support_keys = (
        "ss_sd_model_name",
        "trainedModel",
        "trained model",
        "vae_te",
        "vae",
        "modelspec.title",
        "ss_output_name",
        "sd_merge_models",
        "sd_merge_recipe",
    )
    for key in support_keys:
        candidates.extend(text_family_candidates(metadata.get(key), 62, f"{source_prefix}.{key}"))

    if isinstance(model, dict):
        for key in ("name", "type"):
            candidates.extend(text_family_candidates(model.get(key), 50, f"{source_prefix}.model.{key}"))

    if include_text:
        for key in ("description", "notes"):
            candidates.extend(text_family_candidates(metadata.get(key), 22, f"{source_prefix}.{key}"))

    return choose_candidate(candidates)


def version_from_metadata(metadata, include_text=False):
    return detect_from_metadata(metadata, include_text).get("type", "Unknown")


def read_safetensors_metadata(filename):
    if not filename or not str(filename).lower().endswith(".safetensors") or not os.path.isfile(filename):
        return {}

    try:
        with open(filename, "rb") as file:
            header_size = struct.unpack("<Q", file.read(8))[0]
            if header_size <= 0 or header_size > 100 * 1024 * 1024:
                return {}
            header = json.loads(file.read(header_size))
        metadata = header.get("__metadata__", {})
        return metadata if isinstance(metadata, dict) else {}
    except Exception as exc:
        print(f"[ModelCompatBadges] Failed to read safetensors metadata from {filename}: {exc}")
        return {}


def cached_file_detail(filename):
    if not filename:
        return dict(UNKNOWN_DETAIL)

    try:
        mtime = os.path.getmtime(filename)
    except OSError:
        mtime = None

    cached = _file_type_cache.get(filename)
    if cached and cached.get("mtime") == mtime:
        return cached.get("detail", dict(UNKNOWN_DETAIL))

    detail = detect_from_metadata(read_safetensors_metadata(filename), source_prefix="safetensors")
    sidecar = None
    if detail["type"] == "Unknown":
        sidecar = read_sidecar_metadata(filename)
        detail = detect_from_metadata(sidecar, source_prefix="sidecar")
    if detail["type"] == "Unknown":
        if sidecar is None:
            sidecar = read_sidecar_metadata(filename)
        detail = detect_from_metadata(sidecar, include_text=True, source_prefix="sidecar")
    if detail["type"] == "Unknown":
        detail = infer_detail_from_text(os.path.splitext(os.path.basename(str(filename)))[0], 10, "filename")

    _file_type_cache[filename] = {"mtime": mtime, "detail": detail}
    return detail


def cached_file_version(filename):
    return cached_file_detail(filename).get("type", "Unknown")


def read_sidecar_metadata(filename):
    if not filename:
        return {}

    basename = os.path.splitext(filename)[0]
    paths = [basename + ".json", basename + ".civitai.info", basename + ".info"]
    merged = {}

    for metadata_path in paths:
        if not os.path.isfile(metadata_path):
            continue

        try:
            with open(metadata_path, "r", encoding="utf-8") as file:
                data = json.load(file)
                if isinstance(data, dict):
                    merged.update(data)
        except Exception as exc:
            print(f"[ModelCompatBadges] Failed to read {metadata_path}: {exc}")

    return merged


def current_checkpoint_info():
    loaded = getattr(shared, "sd_model", None)
    checkpoint_info = getattr(loaded, "sd_checkpoint_info", None)
    if checkpoint_info is not None:
        return checkpoint_info

    selected = shared.opts.data.get("sd_model_checkpoint", "")
    return sd_models.get_closet_checkpoint_match(selected)


def item_detail(item, page_name="", name=""):
    override = item_override_detail(page_name, name, item)
    if override["source"] == "user override":
        return override

    if not item:
        return infer_detail_from_text(name, 10, "card.name")

    user_metadata = item.get("user_metadata")
    if user_metadata is None:
        user_metadata = extra_networks.get_user_metadata(item.get("filename"))

    filename = item.get("filename")
    for metadata, source in (
        (user_metadata, "user_metadata"),
    ):
        detail = detect_from_metadata(metadata, source_prefix=source)
        if detail["type"] != "Unknown":
            return detail

    detail = cached_file_detail(filename)
    if detail["type"] != "Unknown":
        return detail

    for metadata, source in (
        (item, "item"),
        (item.get("metadata"), "item.metadata"),
    ):
        detail = detect_from_metadata(metadata, source_prefix=source)
        if detail["type"] != "Unknown":
            return detail

    for metadata, source in (
        (user_metadata, "user_metadata"),
        (item, "item"),
        (read_sidecar_metadata(filename), "sidecar"),
    ):
        detail = detect_from_metadata(metadata, include_text=True, source_prefix=source)
        if detail["type"] != "Unknown":
            return detail

    detail = infer_detail_from_text(item.get("name") or name or filename, 10, "item.name")
    if detail["type"] != "Unknown":
        return detail

    return dict(UNKNOWN_DETAIL)


def item_version(item):
    return item_detail(item).get("type", "Unknown")


def find_page(page_name):
    if page_name not in ALLOWED_PAGES:
        return None

    return next((page for page in ui_extra_networks.extra_pages if page.extra_networks_tabname == page_name or page.name == page_name), None)


def register_routes(demo, app):
    @app.get(f"{ENDPOINT_BASE}/current")
    async def get_current_model_type():
        checkpoint = current_checkpoint_info()
        filename = getattr(checkpoint, "filename", None)
        checkpoint_name = getattr(checkpoint, "name_for_extra", None)
        checkpoint_item = {"filename": filename, "name": checkpoint_name}
        detail = item_override_detail("checkpoints", checkpoint_name, checkpoint_item)
        if detail["source"] == "user override":
            return JSONResponse(
                {
                    "ok": True,
                    "checkpoint": checkpoint_name,
                    "type": detail["type"],
                    "source": detail["source"],
                    "evidence": detail["evidence"],
                    "confidence": detail["confidence"],
                    "has_type": detail["type"] != "Unknown",
                }
            )

        metadata = read_sidecar_metadata(filename)
        detail = detect_from_metadata(metadata, source_prefix="checkpoint.sidecar")
        if detail["type"] == "Unknown":
            detail = detect_from_metadata(getattr(checkpoint, "metadata", {}), source_prefix="checkpoint.metadata")
        if detail["type"] == "Unknown":
            detail = cached_file_detail(filename)
        if detail["type"] == "Unknown":
            detail = infer_detail_from_text(getattr(checkpoint, "name_for_extra", None) or filename, 10, "checkpoint.name")
        if detail["type"] == "Unknown":
            detail = infer_detail_from_text(getattr(shared.opts, "forge_preset", ""), 80, "forge_preset")

        return JSONResponse(
            {
                "ok": True,
                "checkpoint": getattr(checkpoint, "name_for_extra", None),
                "type": detail["type"],
                "source": detail["source"],
                "evidence": detail["evidence"],
                "confidence": detail["confidence"],
                "has_type": detail["type"] != "Unknown",
            }
        )

    @app.post(f"{ENDPOINT_BASE}/types")
    async def get_card_model_types(request: Request):
        try:
            payload = await request.json()
            cards = payload.get("cards", []) if isinstance(payload, dict) else []
            result = {}

            for card in cards[:160]:
                if not isinstance(card, dict):
                    continue

                key = str(card.get("key") or "")
                page = find_page(str(card.get("page") or ""))
                name = str(card.get("name") or "")
                detail = dict(UNKNOWN_DETAIL)

                if key and page is not None and name:
                    item = page.items.get(name)
                    detail = item_detail(item, str(card.get("page") or ""), name)
                    result[key] = detail

            return JSONResponse({"ok": True, "types": result})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post(f"{ENDPOINT_BASE}/override")
    async def set_card_model_type(request: Request):
        try:
            payload = await request.json()
            if not isinstance(payload, dict):
                raise ValueError("Invalid payload")

            page_name = str(payload.get("page") or "")
            name = str(payload.get("name") or "")
            version = str(payload.get("type") or "")
            page = find_page(page_name)
            if page is None or not name:
                raise ValueError("Unsupported page or missing card name")

            item = page.items.get(name)
            detail = set_item_override(page_name, name, item, version)
            if detail["type"] == "Unknown":
                detail = item_detail(item, page_name, name)

            return JSONResponse({"ok": True, "detail": detail})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


script_callbacks.on_app_started(register_routes)
