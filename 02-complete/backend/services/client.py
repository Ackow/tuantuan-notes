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
            "SELECT id, category, title, detail FROM items WHERE is_done = 0 ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [
        {
            "id": r[0],
            "category": r[1],
            "category_label": CATEGORY_LABELS.get(r[1], r[1]),
            "title": r[2],
            "detail": r[3],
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
            f"SELECT id, category, title, detail, is_done FROM items WHERE id IN ({placeholders})",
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
        }
        for r in rows
    ]


def format_context_slip(items):
    if not items:
        return "（当前没有未搞定的记录）"
    lines = []
    for idx, it in enumerate(items, 1):
        extra = f"｜备注：{it['detail'][:80]}" if it.get("detail") else ""
        lines.append(f"{idx}. [{it['category_label']}] {it['title']}{extra}")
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


def test_llm_connection():
    """在设置面板点击「测试连接」时验证当前 Key 与模型是否可用。"""
    cfg = get_config()
    if not (cfg.get("api_key") or "").strip():
        return {"ok": True, "message": "未配置 API Key，当前自动处于本地演示模式。"}
    reply = ask_deepseek("你是一个连通性测试助手。", "请仅回复：连接正常", history=None)
    return {"ok": True, "message": f"连接成功（{cfg['chat_model']}）：{reply[:40]}"}
