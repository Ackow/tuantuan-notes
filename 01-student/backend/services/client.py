"""教师提供的外部模型调用与本地记录小纸条读取工具。只从本项目 backend/.env 取配置。"""
import sqlite3
from contextlib import closing
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tuantuan.db"
config = dotenv_values(ROOT / ".env", interpolate=False)
DEMO = config.get("DEMO_MODE") != "0"
URL = "https://api.deepseek.com/chat/completions"

CATEGORY_LABELS = {
    "todo": "待办",
    "note": "摘录",
    "review": "复盘",
}


class ServiceError(Exception):
    """可安全展示在网页上的中文提示。"""


def get_pending_items(limit=6):
    """从本机 tuantuan.db 读取尚未搞定的记录，用于拼装上下文小纸条。"""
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


def format_context_slip(items):
    """将未搞定记录整理成易读的上下文小纸条。"""
    if not items:
        return "（当前没有未搞定的记录）"
    lines = []
    for idx, it in enumerate(items, 1):
        extra = f"｜备注：{it['detail'][:60]}" if it["detail"] else ""
        lines.append(f"{idx}. [{it['category_label']}] {it['title']}{extra}")
    return "\n".join(lines)


def get_recent_messages(limit=5):
    """从本机 tuantuan.db 读取最近 limit 轮问答历史，按时间正序返回。"""
    if not DB.is_file() or limit <= 0:
        return []
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT question, reply FROM messages ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [{"question": q, "reply": a} for q, a in reversed(rows)]


def _post_completion(key, model_name, messages):
    return requests.post(
        URL,
        headers={"Authorization": "Bearer " + key},
        json={"model": model_name, "messages": messages, "stream": False},
        timeout=(8, 60),
        allow_redirects=False,
    )


def ask_deepseek(system, text, history=None):
    """提交系统角色、可选近期历史与当前问题，返回回答文字。"""
    if DEMO:
        raise ServiceError("当前还在演示模式，未调用外部服务。")
    key = (config.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        raise ServiceError("请本人在 backend/.env 填写作品密钥后重启后端。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ServiceError("密钥格式异常，请本人核对后重启。")

    messages = [{"role": "system", "content": system}]
    if history:
        for item in history:
            if isinstance(item, dict) and "question" in item and "reply" in item:
                messages.append({"role": "user", "content": str(item["question"])})
                messages.append({"role": "assistant", "content": str(item["reply"])})
    messages.append({"role": "user", "content": text})

    preferred_model = (config.get("DEEPSEEK_MODEL") or "deepseek-chat").strip()
    try:
        response = _post_completion(key, preferred_model, messages)
        if response.status_code == 400 and preferred_model != "deepseek-chat":
            response = _post_completion(key, "deepseek-chat", messages)
    except requests.Timeout:
        raise ServiceError("等待时间过长，请稍后再试。") from None
    except requests.RequestException:
        raise ServiceError("无法连接模型服务，请检查网络。") from None

    if response.status_code != 200:
        errors = {
            401: "请本人核对作品密钥。",
            402: "请检查账户额度。",
            429: "请求过于频繁，稍后再试。",
        }
        tip = errors.get(response.status_code, "请检查网络、账户和模型设置。")
        raise ServiceError(f"模型服务返回 {response.status_code}。{tip}")

    try:
        reply = response.json()["choices"][0]["message"]["content"]
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError()
    except (KeyError, IndexError, ValueError, TypeError):
        raise ServiceError("模型没有返回可用的文字，请检查服务。") from None

    print("DeepSeek 调用成功，已收到回答文字。", flush=True)
    return reply.strip()
