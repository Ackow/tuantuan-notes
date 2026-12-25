"""上下文记忆服务：支持滑动窗口、超出窗口自动压缩摘要，以及可选的跨会话长期记忆。"""
import sqlite3
from contextlib import closing
from datetime import datetime

from services.client import ServiceError, ask_deepseek, is_demo_mode
from services.config_store import DB, get_config


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def init_memory_tables():
    with closing(sqlite3.connect(DB)) as db, db:
        cols = [r[1] for r in db.execute("PRAGMA table_info(chat_sessions)").fetchall()]
        if "summary" not in cols:
            db.execute("ALTER TABLE chat_sessions ADD COLUMN summary TEXT NOT NULL DEFAULT ''")
        if "summarized_up_to" not in cols:
            db.execute("ALTER TABLE chat_sessions ADD COLUMN summarized_up_to INTEGER NOT NULL DEFAULT 0")
        db.execute(
            """CREATE TABLE IF NOT EXISTS cross_session_memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )


def _local_compress(existing_summary, turns):
    """本地演示模式下的确定性窗口压缩：保留早期关键议题与结论，控制在 240 字内。"""
    snippets = []
    if existing_summary:
        snippets.append(existing_summary.strip())
    for t in turns:
        q = (t["question"] or "").replace("\n", " ").strip()[:36]
        a_first = (t["reply"] or "").strip().splitlines()[0][:44] if (t["reply"] or "").strip() else ""
        if q:
            snippets.append(f"问「{q}」→ {a_first}" if a_first else f"问「{q}」")
    merged = "；".join(dict.fromkeys(s for s in snippets if s))
    return merged[-260:] if len(merged) > 260 else merged


def _compress_turns(existing_summary, turns):
    """把超出滑动窗口的旧轮次压缩成简洁摘要。"""
    if not turns:
        return existing_summary or ""
    if is_demo_mode():
        return _local_compress(existing_summary, turns)

    lines = []
    if existing_summary:
        lines.append(f"已有早期摘要：{existing_summary}")
    lines.append("需要合并压缩的新增早期对话：")
    for idx, t in enumerate(turns, 1):
        lines.append(f"{idx}. 用户：{t['question'][:160]}\n   团团：{t['reply'][:220]}")
    prompt = "\n".join(lines)
    system = (
        "你是对话记忆压缩助手。请把已有摘要和新增的早期对话合并压缩为一段 150 字以内的中文要点摘要，"
        "重点保留用户的目标、已确定的方案、错题知识点和未完事项，不要客套话。"
    )
    try:
        compressed = ask_deepseek(system, prompt, history=None)
        return compressed.strip()[:320]
    except ServiceError:
        return _local_compress(existing_summary, turns)


def get_session_memory_context(session_id, window_size=None):
    """返回滑动窗口内近期对话 + 超出窗口自动压缩后的会话摘要。"""
    cfg = get_config()
    win = int(window_size or cfg.get("memory_window_turns") or 6)
    win = max(2, min(20, win))

    if not session_id or not DB.is_file():
        return {
            "summary": "",
            "recent_history": [],
            "total_turns": 0,
            "window_size": win,
            "compressed_count": 0,
        }

    with closing(sqlite3.connect(DB)) as db:
        sess = db.execute(
            "SELECT summary, summarized_up_to FROM chat_sessions WHERE id = ?",
            (int(session_id),),
        ).fetchone()
        rows = db.execute(
            "SELECT id, question, reply FROM messages WHERE session_id = ? ORDER BY id ASC",
            (int(session_id),),
        ).fetchall()

    existing_summary = (sess[0] or "") if sess else ""
    summarized_up_to = int(sess[1] or 0) if sess else 0

    all_turns = [{"id": r[0], "question": r[1], "reply": r[2]} for r in rows]
    total = len(all_turns)

    if total <= win:
        return {
            "summary": existing_summary,
            "recent_history": [{"question": t["question"], "reply": t["reply"]} for t in all_turns],
            "total_turns": total,
            "window_size": win,
            "compressed_count": 0,
        }

    overflow = all_turns[:-win]
    recent = all_turns[-win:]
    uncompressed = [t for t in overflow if t["id"] > summarized_up_to]

    summary = existing_summary
    if uncompressed:
        summary = _compress_turns(existing_summary, uncompressed)
        new_up_to = overflow[-1]["id"]
        with closing(sqlite3.connect(DB)) as db, db:
            db.execute(
                "UPDATE chat_sessions SET summary = ?, summarized_up_to = ? WHERE id = ?",
                (summary, new_up_to, int(session_id)),
            )

    return {
        "summary": summary,
        "recent_history": [{"question": t["question"], "reply": t["reply"]} for t in recent],
        "total_turns": total,
        "window_size": win,
        "compressed_count": len(overflow),
    }


def get_cross_session_context(current_session_id=None, limit=5):
    """当开启跨会话记忆时，读取历史会话提炼的长期记忆与过往会话摘要。"""
    cfg = get_config()
    if not cfg.get("cross_session_memory", False) or not DB.is_file():
        return {"enabled": False, "text": "", "count": 0}

    entries = []
    with closing(sqlite3.connect(DB)) as db:
        if current_session_id:
            mem_rows = db.execute(
                "SELECT content FROM cross_session_memories WHERE session_id IS NULL OR session_id != ? ORDER BY id DESC LIMIT ?",
                (int(current_session_id), int(limit)),
            ).fetchall()
            sess_rows = db.execute(
                "SELECT title, summary FROM chat_sessions WHERE id != ? AND summary != '' ORDER BY updated_at DESC LIMIT 3",
                (int(current_session_id),),
            ).fetchall()
        else:
            mem_rows = db.execute(
                "SELECT content FROM cross_session_memories ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            sess_rows = db.execute(
                "SELECT title, summary FROM chat_sessions WHERE summary != '' ORDER BY updated_at DESC LIMIT 3"
            ).fetchall()

    for (content,) in mem_rows:
        c = (content or "").strip()
        if c:
            entries.append(f"- {c}")
    for title, summary in sess_rows:
        s = (summary or "").strip()
        if s:
            entries.append(f"- 过往会话《{title}》：{s[:120]}")

    dedup = list(dict.fromkeys(entries))[:6]
    return {
        "enabled": True,
        "text": "\n".join(dedup),
        "count": len(dedup),
    }


def maybe_record_cross_memory(session_id, question, reply):
    """在开启跨会话记忆时，从本轮对话提炼 1 条可跨会话复用的长期记忆。"""
    cfg = get_config()
    if not cfg.get("cross_session_memory", False) or not DB.is_file():
        return

    q = (question or "").strip()
    a = (reply or "").strip()
    if len(q) < 4 or not a:
        return

    fact = ""
    if is_demo_mode():
        keywords = ("我", "目标", "计划", "习惯", "偏好", "准备", "复习", "考试", "项目", "展示", "英语", "待办")
        if any(k in q for k in keywords):
            fact = f"关注过「{q[:48]}」"
    else:
        system = (
            "你是长期记忆提炼器。如果本轮对话包含值得在未来新会话中记住的用户偏好、学习目标、项目进度或薄弱知识点，"
            "请提炼为 1 句 40 字以内的中文事实；如果是普通寒暄或一次性琐事，只回复 NONE。"
        )
        try:
            res = ask_deepseek(system, f"用户：{q[:220]}\n助手：{a[:260]}", history=None).strip()
            if res and res.upper() != "NONE" and "NONE" not in res.upper()[:10]:
                fact = res.splitlines()[0].lstrip("-•· ").strip()[:90]
        except ServiceError:
            return

    if not fact:
        return

    with closing(sqlite3.connect(DB)) as db, db:
        exists = db.execute(
            "SELECT 1 FROM cross_session_memories WHERE content = ? LIMIT 1",
            (fact,),
        ).fetchone()
        if not exists:
            db.execute(
                "INSERT INTO cross_session_memories(session_id, content, created_at) VALUES (?, ?, ?)",
                (int(session_id) if session_id else None, fact, _now_str()),
            )
            # 最多保留最近 30 条长期记忆，保持轻量
            db.execute(
                """DELETE FROM cross_session_memories
                   WHERE id NOT IN (SELECT id FROM cross_session_memories ORDER BY id DESC LIMIT 30)"""
            )


def list_cross_memories(limit=20):
    if not DB.is_file():
        return []
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT id, session_id, content, created_at FROM cross_session_memories ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [
        {"id": r[0], "session_id": r[1], "content": r[2], "created_at": r[3]}
        for r in rows
    ]


def clear_cross_memories():
    if not DB.is_file():
        return
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("DELETE FROM cross_session_memories")
        db.execute("UPDATE chat_sessions SET summary = '', summarized_up_to = 0")
