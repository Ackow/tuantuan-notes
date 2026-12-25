"""统一配置管理：合并 backend/.env 默认值与 backend/settings.json 运行时设置，支持设置面板热更新。"""
import json
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tuantuan.db"
CHROMA_DIR = ROOT / "chroma_db"
SETTINGS_FILE = ROOT / "settings.json"


def _env_defaults():
    env = dotenv_values(ROOT / ".env", interpolate=False)
    return {
        "demo_mode": env.get("DEMO_MODE") != "0",
        "api_base_url": (env.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").strip().rstrip("/"),
        "api_key": (env.get("DEEPSEEK_API_KEY") or "").strip(),
        "chat_model": (env.get("DEEPSEEK_MODEL") or "deepseek-chat").strip(),
        "vision_model": (env.get("DEEPSEEK_VISION_MODEL") or "deepseek-flash").strip(),
        "embedding_provider": "openai_compat",
        "embedding_api_url": (env.get("EMBEDDING_API_URL") or "https://api.siliconflow.cn/v1/embeddings").strip(),
        "embedding_api_key": (env.get("EMBEDDING_API_KEY") or "").strip(),
        "embedding_model": (env.get("EMBEDDING_MODEL") or "BAAI/bge-m3").strip(),
        "rag_mode": "hybrid",
        "rag_top_k": 3,
        "rag_chunk_size": 400,
        "rag_chunk_overlap": 60,
        "rag_kw_weight": 0.45,
        "rag_vec_weight": 0.55,
        "rag_min_score": 0.50,
        "memory_window_turns": 6,
        "cross_session_memory": True,
        "tts_voice": "zh-CN-XiaoxiaoNeural",
        "ui_glass_mode": "standard",
        "ui_palette": "forest",
        "ui_default_chat_open": True,
    }


def get_config():
    cfg = _env_defaults()
    if SETTINGS_FILE.is_file():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
        except (ValueError, OSError):
            pass
    return cfg


def _mask_secret(secret):
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}••••{s[-4:]}"


def get_public_settings():
    cfg = get_config()
    has_key = bool((cfg.get("api_key") or "").strip())
    has_emb_cfg = bool(
        (cfg.get("embedding_api_url") or "").strip()
        and (cfg.get("embedding_api_key") or "").strip()
        and (cfg.get("embedding_model") or "").strip()
    )
    return {
        "demo_mode": not has_key,
        "api_base_url": cfg["api_base_url"],
        "api_key_masked": _mask_secret(cfg["api_key"]),
        "has_api_key": has_key,
        "chat_model": cfg["chat_model"],
        "embedding_provider": "openai_compat",
        "embedding_api_url": cfg["embedding_api_url"],
        "embedding_key_masked": _mask_secret(cfg["embedding_api_key"]),
        "has_embedding_key": bool((cfg.get("embedding_api_key") or "").strip()),
        "has_embedding_config": has_emb_cfg,
        "embedding_model": cfg["embedding_model"],
        "rag_mode": cfg["rag_mode"],
        "rag_top_k": int(cfg["rag_top_k"]),
        "rag_chunk_size": int(cfg["rag_chunk_size"]),
        "rag_chunk_overlap": int(cfg["rag_chunk_overlap"]),
        "rag_kw_weight": float(cfg["rag_kw_weight"]),
        "rag_vec_weight": float(cfg["rag_vec_weight"]),
        "rag_min_score": float(cfg["rag_min_score"]),
        "memory_window_turns": int(cfg.get("memory_window_turns", 6)),
        "cross_session_memory": bool(cfg.get("cross_session_memory", False)),
        "tts_voice": cfg.get("tts_voice", "zh-CN-XiaoxiaoNeural"),
        "ui_glass_mode": cfg["ui_glass_mode"],
        "ui_palette": cfg.get("ui_palette", "forest"),
        "ui_default_chat_open": bool(cfg["ui_default_chat_open"]),
    }


def update_settings(patch):
    cfg = get_config()
    if not isinstance(patch, dict):
        return get_public_settings()

    if "api_base_url" in patch:
        url = str(patch["api_base_url"] or "").strip().rstrip("/")
        if url.startswith("http://") or url.startswith("https://"):
            cfg["api_base_url"] = url
    if patch.get("clear_api_key"):
        cfg["api_key"] = ""
    elif "api_key" in patch and patch["api_key"] is not None:
        raw_k = str(patch["api_key"]).strip()
        if "••••" not in raw_k:
            cfg["api_key"] = raw_k
    if "chat_model" in patch:
        m = str(patch["chat_model"] or "").strip()
        if m:
            cfg["chat_model"] = m[:80]
    cfg["demo_mode"] = not bool((cfg.get("api_key") or "").strip())

    if "embedding_provider" in patch and patch["embedding_provider"] in ("local_hash", "openai_compat"):
        cfg["embedding_provider"] = patch["embedding_provider"]
    if "embedding_api_url" in patch:
        cfg["embedding_api_url"] = str(patch["embedding_api_url"] or "").strip()
    if patch.get("clear_embedding_key"):
        cfg["embedding_api_key"] = ""
    elif "embedding_api_key" in patch and patch["embedding_api_key"] is not None:
        raw_ek = str(patch["embedding_api_key"]).strip()
        if "••••" not in raw_ek:
            cfg["embedding_api_key"] = raw_ek
    if "embedding_model" in patch:
        em = str(patch["embedding_model"] or "").strip()
        if em:
            cfg["embedding_model"] = em[:100]

    if "rag_mode" in patch and patch["rag_mode"] in ("hybrid", "vector", "keyword"):
        cfg["rag_mode"] = patch["rag_mode"]
    if "rag_top_k" in patch:
        cfg["rag_top_k"] = max(1, min(8, int(patch["rag_top_k"])))
    if "rag_chunk_size" in patch:
        cfg["rag_chunk_size"] = max(150, min(1200, int(patch["rag_chunk_size"])))
    if "rag_chunk_overlap" in patch:
        cfg["rag_chunk_overlap"] = max(0, min(200, int(patch["rag_chunk_overlap"])))
    if "rag_kw_weight" in patch:
        cfg["rag_kw_weight"] = max(0.0, min(1.0, float(patch["rag_kw_weight"])))
    if "rag_vec_weight" in patch:
        cfg["rag_vec_weight"] = max(0.0, min(1.0, float(patch["rag_vec_weight"])))
    if "rag_min_score" in patch:
        cfg["rag_min_score"] = max(0.05, min(0.85, float(patch["rag_min_score"])))

    if "memory_window_turns" in patch:
        cfg["memory_window_turns"] = max(2, min(20, int(patch["memory_window_turns"])))
    if "cross_session_memory" in patch:
        cfg["cross_session_memory"] = bool(patch["cross_session_memory"])
    if "tts_voice" in patch and patch["tts_voice"]:
        cfg["tts_voice"] = str(patch["tts_voice"]).strip()[:64]

    if "ui_glass_mode" in patch and patch["ui_glass_mode"] in ("standard", "clear", "solid"):
        cfg["ui_glass_mode"] = patch["ui_glass_mode"]
    if "ui_palette" in patch and patch["ui_palette"] in ("forest", "ocean", "amber"):
        cfg["ui_palette"] = patch["ui_palette"]
    if "ui_default_chat_open" in patch:
        cfg["ui_default_chat_open"] = bool(patch["ui_default_chat_open"])

    SETTINGS_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return get_public_settings()
