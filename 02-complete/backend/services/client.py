"""外部模型调用与本地小纸条读取工具：动态读取 config_store 配置，支持 SSE 流式输出与识图。"""
import json
import sqlite3
from contextlib import closing

import requests

from services.config_store import DB, get_config

CATEGORY_LABELS = {
    "todo": "待办",
    "note": "摘录",
    "review": "复盘",
}


class ServiceError(Exception):
    """可安全展示在页面上的中文错误提示。"""


class VisionUnsupportedError(ServiceError):
    """当前配置的单一模型不支持图片输入时抛出，用于在对话区温和提醒。"""


def is_demo_mode():
    return not bool((get_config().get("api_key") or "").strip())


def get_pending_items(limit=6):
    if not DB.is_file() or limit <= 0:
        return []
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT id, category, title, detail, due_at, priority, tags FROM items WHERE is_done = 0 ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [
        {
            "id": r[0],
            "category": r[1],
            "category_label": CATEGORY_LABELS.get(r[1], r[1]),
            "title": r[2],
            "detail": r[3],
            "due_at": r[4] or "",
            "priority": r[5] or "normal",
            "tags": r[6] or "",
        }
        for r in rows
    ]


def get_items_by_ids(item_ids):
    clean_ids = [int(i) for i in (item_ids or []) if str(i).isdigit()][:6]
    if not clean_ids or not DB.is_file():
        return []
    placeholders = ",".join("?" for _ in clean_ids)
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            f"SELECT id, category, title, detail, is_done, due_at, priority, tags FROM items WHERE id IN ({placeholders})",
            clean_ids,
        ).fetchall()
    return [
        {
            "id": r[0],
            "category": r[1],
            "category_label": CATEGORY_LABELS.get(r[1], r[1]),
            "title": r[2],
            "detail": r[3],
            "is_done": int(r[4]),
            "due_at": r[5] or "",
            "priority": r[6] or "normal",
            "tags": r[7] or "",
        }
        for r in rows
    ]


def format_context_slip(items):
    if not items:
        return "（当前没有未搞定的记录）"
    lines = []
    for idx, it in enumerate(items, 1):
        meta = []
        if it.get("priority") == "high":
            meta.append("高优先")
        if it.get("due_at"):
            meta.append(f"截止 {it['due_at']}")
        if it.get("tags"):
            meta.append(f"标签:{it['tags']}")
        meta_str = f"（{' / '.join(meta)}）" if meta else ""
        extra = f"｜备注：{it['detail'][:80]}" if it.get("detail") else ""
        lines.append(f"{idx}. [{it['category_label']}] {it['title']}{meta_str}{extra}")
    return "\n".join(lines)


def get_recent_messages(limit=5, session_id=None):
    if not DB.is_file() or limit <= 0:
        return []
    with closing(sqlite3.connect(DB)) as db:
        if session_id:
            rows = db.execute(
                "SELECT question, reply FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (int(session_id), int(limit)),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT question, reply FROM messages ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
    return [{"question": q, "reply": a} for q, a in reversed(rows)]


def _chat_url(cfg):
    base = (cfg.get("api_base_url") or "https://api.deepseek.com").rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _post_completion(url, key, model_name, messages):
    return requests.post(
        url,
        headers={"Authorization": "Bearer " + key},
        json={"model": model_name, "messages": messages, "stream": False},
        timeout=(10, 75),
        allow_redirects=False,
    )


def ask_deepseek(system, text, history=None, image_data_url=None):
    """调用兼容 OpenAI 的单一模型入口；未配置 API Key 时自动走演示模式，不支持识图时给出对话提醒。"""
    cfg = get_config()
    key = (cfg.get("api_key") or "").strip()
    if not key:
        raise ServiceError("未配置 API Key，当前自动处于本地演示模式。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ServiceError("API Key 格式有误（含空格或非英文字符），请在「系统设置」中检查。")

    messages = [{"role": "system", "content": system}]
    if history:
        for item in history:
            if isinstance(item, dict) and "question" in item and "reply" in item:
                messages.append({"role": "user", "content": str(item["question"])})
                messages.append({"role": "assistant", "content": str(item["reply"])})

    has_image = bool(image_data_url and isinstance(image_data_url, str) and image_data_url.startswith("data:image/"))
    if has_image:
        user_content = [
            {"type": "text", "text": text or "请帮我识别并整理这张图片里的重点内容。"},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
    else:
        user_content = text

    preferred_model = (cfg.get("chat_model") or "deepseek-chat").strip()
    messages.append({"role": "user", "content": user_content})
    url = _chat_url(cfg)

    try:
        response = _post_completion(url, key, preferred_model, messages)
    except requests.Timeout:
        raise ServiceError("模型响应超时，请稍后重试。") from None
    except requests.RequestException:
        raise ServiceError("无法连接模型服务，请检查网络或 API 地址。") from None

    if response.status_code != 200:
        err_body = (response.text or "").lower()
        if has_image and (
            response.status_code in (400, 415, 422)
            or any(k in err_body for k in ("image", "vision", "multimodal", "unknown variant", "unsupported"))
        ):
            raise VisionUnsupportedError(
                f"当前配置的模型「{preferred_model}」暂不支持识图，请在左侧「系统设置」更换为支持多模态识图的模型后再上传图片。"
            )
        errors = {
            401: "API Key 无效，请在「系统设置」中核对。",
            402: "模型账户余额不足，请检查额度。",
            429: "请求过于频繁，请稍后再试。",
        }
        tip = errors.get(response.status_code, "请检查网络、账户额度或模型名称。")
        raise ServiceError(f"模型服务返回 {response.status_code}：{tip}")

    try:
        reply = response.json()["choices"][0]["message"]["content"]
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError()
    except (KeyError, IndexError, ValueError, TypeError):
        raise ServiceError("模型未返回有效文本，请稍后重试。") from None

    return reply.strip()


def ask_deepseek_stream(system, text, history=None, image_data_url=None):
    """流式调用兼容 OpenAI 的单一模型接口，逐片 yield 文本增量。"""
    cfg = get_config()
    key = (cfg.get("api_key") or "").strip()
    if not key:
        raise ServiceError("未配置 API Key，当前自动处于本地演示模式。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ServiceError("API Key 格式有误（含空格或非英文字符），请在「系统设置」中检查。")

    messages = [{"role": "system", "content": system}]
    if history:
        for item in history:
            if isinstance(item, dict) and "question" in item and "reply" in item:
                messages.append({"role": "user", "content": str(item["question"])})
                messages.append({"role": "assistant", "content": str(item["reply"])})

    has_image = bool(image_data_url and isinstance(image_data_url, str) and image_data_url.startswith("data:image/"))
    if has_image:
        user_content = [
            {"type": "text", "text": text or "请帮我识别并整理这张图片里的重点内容。"},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
    else:
        user_content = text

    preferred_model = (cfg.get("chat_model") or "deepseek-chat").strip()
    messages.append({"role": "user", "content": user_content})
    url = _chat_url(cfg)

    try:
        response = requests.post(
            url,
            headers={"Authorization": "Bearer " + key},
            json={"model": preferred_model, "messages": messages, "stream": True},
            timeout=(10, 90),
            stream=True,
            allow_redirects=False,
        )
    except requests.Timeout:
        raise ServiceError("模型响应超时，请稍后重试。") from None
    except requests.RequestException:
        raise ServiceError("无法连接模型服务，请检查网络或 API 地址。") from None

    with response:
        if response.status_code != 200:
            err_body = (response.text or "").lower()
            if has_image and (
                response.status_code in (400, 415, 422)
                or any(k in err_body for k in ("image", "vision", "multimodal", "unknown variant", "unsupported"))
            ):
                raise VisionUnsupportedError(
                    f"当前配置的模型「{preferred_model}」暂不支持识图，请在左侧「系统设置」更换为支持多模态识图的模型后再上传图片。"
                )
            errors = {
                401: "API Key 无效，请在「系统设置」中核对。",
                402: "模型账户余额不足，请检查额度。",
                429: "请求过于频繁，请稍后再试。",
            }
            tip = errors.get(response.status_code, "请检查网络、账户额度或模型名称。")
            raise ServiceError(f"模型服务返回 {response.status_code}：{tip}")

        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = raw_line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
                delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content")
                if delta:
                    yield str(delta)
            except (ValueError, IndexError, KeyError, TypeError):
                continue


def _models_url(base_url):
    base = (base_url or "https://api.deepseek.com").strip().rstrip("/")
    for suffix in ("/chat/completions", "/embeddings", "/models"):
        if base.endswith(suffix):
            base = base[: -len(suffix)].rstrip("/")
    return f"{base}/models"


def fetch_provider_models(api_base_url=None, api_key=None, kind="chat"):
    """动态拉取 OpenAI 兼容服务商的可用模型列表（GET /models）。"""
    cfg = get_config()
    if kind == "embedding":
        base = (api_base_url or cfg.get("embedding_api_url") or "").strip()
        key = (api_key or "").strip()
        if not key or "••••" in key:
            key = (cfg.get("embedding_api_key") or "").strip()
    else:
        base = (api_base_url or cfg.get("api_base_url") or "https://api.deepseek.com").strip()
        key = (api_key or "").strip()
        if not key or "••••" in key:
            key = (cfg.get("api_key") or "").strip()

    if not base:
        raise ServiceError("请先选择服务商或填写 API 地址。")
    if not key:
        raise ServiceError("请先填入 API Key 再获取模型列表。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ServiceError("API Key 格式有误（含空格或非英文字符）。")

    url = _models_url(base)
    try:
        res = requests.get(
            url,
            headers={"Authorization": "Bearer " + key},
            timeout=(8, 20),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise ServiceError("获取模型列表超时，请检查网络或 API 地址。") from None
    except requests.RequestException:
        raise ServiceError("无法连接服务商接口，请检查 API 地址或网络。") from None

    if res.status_code != 200:
        errors = {
            401: "API Key 无效，请核对后重试。",
            403: "该 API Key 无权获取模型列表，可手动输入模型名称。",
            404: "该服务商暂不支持自动拉取模型列表，请从推荐列表选择或手动输入。",
        }
        raise ServiceError(errors.get(res.status_code, f"获取模型列表失败（HTTP {res.status_code}）。"))

    try:
        payload = res.json()
        raw_list = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(raw_list, list):
            raise ValueError()
        ids = []
        for item in raw_list:
            mid = item.get("id") if isinstance(item, dict) else str(item)
            if isinstance(mid, str) and mid.strip():
                ids.append(mid.strip())
    except (ValueError, TypeError, AttributeError):
        raise ServiceError("服务商返回的模型列表格式无法解析。") from None

    ids = sorted(set(ids))
    if not ids:
        raise ServiceError("未获取到可用模型，请检查账户权限。")

    if kind == "embedding":
        emb_ids = [m for m in ids if any(k in m.lower() for k in ("embed", "bge", "m3", "gte", "text-embedding"))]
        models = emb_ids if emb_ids else ids
    else:
        skip = ("embed", "rerank", "whisper", "tts", "moderation", "bge-", "dall-e", "flux", "stable-diffusion")
        chat_ids = [m for m in ids if not any(k in m.lower() for k in skip)]
        models = chat_ids if chat_ids else ids

    return {"ok": True, "models": models[:120], "total": len(models)}


def test_llm_connection(api_base_url=None, api_key=None, chat_model=None):
    """在设置面板点击「测试连接」时验证当前 Key 与模型是否可用（支持未保存的表单直测）。"""
    cfg = get_config()
    key = (api_key or "").strip()
    if not key or "••••" in key:
        key = (cfg.get("api_key") or "").strip()
    if not key:
        return {"ok": True, "message": "未配置 API Key，当前自动处于本地演示模式。"}

    base = (api_base_url or cfg.get("api_base_url") or "https://api.deepseek.com").strip().rstrip("/")
    model = (chat_model or cfg.get("chat_model") or "deepseek-chat").strip()
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    try:
        res = _post_completion(
            url,
            key,
            model,
            [
                {"role": "system", "content": "你是一个连通性测试助手。"},
                {"role": "user", "content": "请仅回复：连接正常"},
            ],
        )
    except requests.Timeout:
        raise ServiceError("模型响应超时，请稍后重试。") from None
    except requests.RequestException:
        raise ServiceError("无法连接模型服务，请检查网络或 API 地址。") from None

    if res.status_code != 200:
        errors = {
            401: "API Key 无效，请核对后重试。",
            402: "模型账户余额不足，请检查额度。",
            429: "请求过于频繁，请稍后再试。",
        }
        raise ServiceError(f"模型服务返回 {res.status_code}：{errors.get(res.status_code, '请检查模型名称或账户额度。')}")
    try:
        reply = str(res.json()["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, ValueError, TypeError):
        raise ServiceError("模型未返回有效文本。") from None
    return {"ok": True, "message": f"连接成功（{model}）：{reply[:40]}"}
