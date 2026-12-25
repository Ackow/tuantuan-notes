"""团团笔记完整版后端：SQLite 随手记 + Chroma 双轨 RAG 知识库 + SSE 流式对话 + EdgeTTS 朗读。"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context

from services.client import (
    CATEGORY_LABELS,
    ServiceError,
    fetch_provider_models,
    is_demo_mode,
    test_llm_connection,
)
from services.config_store import DB, get_config, get_public_settings, update_settings
from services.llm_service import assist_reply, assist_reply_stream, split_into_items
from services.memory_service import (
    clear_cross_memories,
    init_memory_tables,
    list_cross_memories,
    maybe_record_cross_memory,
)
from services.rag_service import (
    EmbeddingNotConfiguredError,
    add_document,
    delete_document,
    extract_text_from_upload,
    has_embedding_config,
    init_rag,
    list_documents,
    rag_status,
    rebuild_index,
    search_dual_track,
    test_embedding_connection,
)
from services.tts_service import CURATED_VOICES, synthesize_speech

ROOT = Path(__file__).resolve().parent
FRONT = ROOT.parent / "frontend"
DIST = FRONT / "dist"

app = Flask(__name__, static_folder=str(FRONT / "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


SEED_ITEMS = [
    (
        "review",
        "HTTP 状态码 400 和 500 分别代表谁出了问题？",
        "400：客户端请求错误（如参数错误、格式不对、空输入被拦截）；500：服务器内部错误（后端代码报错、未捕获异常）。",
        0,
    ),
    (
        "note",
        "ephemeral — adj. 短暂的，转瞬即逝的",
        "例句：Campus cherry blossoms are ephemeral, lasting only a week in spring.",
        0,
    ),
    (
        "todo",
        "请同桌做 3 分钟不解释盲测",
        "手离开键盘不提示，只观察对方第一次犹豫卡住的位置。",
        0,
    ),
    (
        "todo",
        "周五 16:00 前整理好 90 秒作品展示提纲",
        "讲清三件事：解决什么日常痛点、items 表存了什么、同桌盲测改了哪一处。",
        0,
    ),
    (
        "note",
        "好产品先做减法：把一个核心动作打磨顺手，胜过十个半成品按钮",
        "摘自课堂产品笔记。",
        1,
    ),
    (
        "review",
        "为什么记录存进了 SQLite，大模型聊天时还是会忘？",
        "本地数据库是留给自己翻看的日记本；每次调用大模型接口时，必须把相关记录拼进上下文小纸条发过去。",
        1,
    ),
]


def init_db():
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL DEFAULT 'todo',
                title TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                due_at TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'normal',
                tags TEXT NOT NULL DEFAULT '',
                is_done INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )"""
        )
        item_cols = [r[1] for r in db.execute("PRAGMA table_info(items)").fetchall()]
        if "due_at" not in item_cols:
            db.execute("ALTER TABLE items ADD COLUMN due_at TEXT NOT NULL DEFAULT ''")
        if "priority" not in item_cols:
            db.execute("ALTER TABLE items ADD COLUMN priority TEXT NOT NULL DEFAULT 'normal'")
        if "tags" not in item_cols:
            db.execute("ALTER TABLE items ADD COLUMN tags TEXT NOT NULL DEFAULT ''")
        db.execute(
            """CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL DEFAULT 1,
                question TEXT NOT NULL,
                reply TEXT NOT NULL,
                demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )"""
        )
        cols = [r[1] for r in db.execute("PRAGMA table_info(messages)").fetchall()]
        if "session_id" not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN session_id INTEGER NOT NULL DEFAULT 1")
        if "actions_json" not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN actions_json TEXT NOT NULL DEFAULT '[]'")
        if "kb_hits_json" not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN kb_hits_json TEXT NOT NULL DEFAULT '[]'")
        if "image_data_url" not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN image_data_url TEXT NOT NULL DEFAULT ''")
        count = db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count == 0:
            base = datetime.now()
            for idx, (cat, title, detail, done) in enumerate(SEED_ITEMS):
                ts = (base - timedelta(hours=idx * 4)).strftime("%Y-%m-%d %H:%M")
                db.execute(
                    "INSERT INTO items(category, title, detail, is_done, created_at) VALUES (?, ?, ?, ?, ?)",
                    (cat, title, detail, done, ts),
                )
    init_memory_tables()
    init_rag()


init_db()


def check_origin():
    origin = request.headers.get("Origin")
    allowed = {
        request.host_url.rstrip("/"),
        "http://127.0.0.1:5054",
        "http://localhost:5054",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    }
    if origin and origin not in allowed:
        return jsonify(error="请通过本机 127.0.0.1:5054 打开页面。"), 403
    return None


def row_to_item(row):
    return {
        "id": row[0],
        "category": row[1],
        "title": row[2],
        "detail": row[3],
        "is_done": int(row[4]),
        "created_at": row[5],
        "due_at": row[6] or "",
        "priority": row[7] or "normal",
        "tags": row[8] or "",
    }


def _clean_due_at(raw):
    s = str(raw or "").strip().replace("T", " ")
    return s[:16]


def _clean_priority(raw):
    p = str(raw or "normal").strip().lower()
    return p if p in ("low", "normal", "high") else "normal"


def _clean_tags(raw):
    if isinstance(raw, list):
        parts = [str(x).strip() for x in raw if str(x).strip()]
    else:
        s = str(raw or "").replace("，", ",").replace("、", ",")
        parts = [p.strip() for chunk in s.split(",") for p in chunk.split() if p.strip()]
    dedup = list(dict.fromkeys(p[:16] for p in parts))[:5]
    return ",".join(dedup)


@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _web_root():
    return DIST if (DIST / "index.html").is_file() else FRONT


@app.get("/")
@app.get("/stats")
@app.get("/knowledge")
@app.get("/settings")
def index_page():
    return send_from_directory(_web_root(), "index.html")


@app.get("/assets/<path:filename>")
def vite_assets(filename):
    return send_from_directory(DIST / "assets", filename)


@app.get("/style.css")
def style_asset():
    return send_from_directory(_web_root(), "style.css")


@app.get("/app.js")
def script_asset():
    return send_from_directory(_web_root(), "app.js")


@app.get("/api/health")
def health():
    cfg = get_config()
    st = rag_status()
    return jsonify(
        ok=True,
        demo=is_demo_mode(),
        chat_model=cfg["chat_model"],
        vision_model=cfg["vision_model"],
        rag=st,
    )


# ==================== 记录 CRUD ====================
@app.get("/api/items")
def list_items():
    category = (request.args.get("category") or "").strip()
    done_arg = (request.args.get("is_done") or "").strip()
    kw = (request.args.get("q") or "").strip()

    sql = "SELECT id, category, title, detail, is_done, created_at, due_at, priority, tags FROM items WHERE 1=1"
    params = []
    if category and category != "all":
        sql += " AND category = ?"
        params.append(category)
    if done_arg in ("0", "1"):
        sql += " AND is_done = ?"
        params.append(int(done_arg))
    if kw:
        sql += " AND (title LIKE ? OR detail LIKE ? OR tags LIKE ?)"
        like = f"%{kw}%"
        params.extend([like, like, like])

    sql += " ORDER BY is_done ASC, id ASC"
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(sql, params).fetchall()
        all_rows = db.execute("SELECT category, is_done FROM items").fetchall()

    counts = {
        "all": len(all_rows),
        "pending": sum(1 for _, d in all_rows if d == 0),
        "done": sum(1 for _, d in all_rows if d == 1),
    }
    by_cat = {}
    for cat, _ in all_rows:
        by_cat[cat] = by_cat.get(cat, 0) + 1
    counts["by_category"] = by_cat

    return jsonify(items=[row_to_item(r) for r in rows], counts=counts)


@app.post("/api/items")
def create_item():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}

    batch = data.get("items")
    if isinstance(batch, list):
        cleaned = []
        for entry in batch[:10]:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            cat = str(entry.get("category") or "todo").strip()[:24] or "todo"
            detail = str(entry.get("detail") or "").strip()[:1200]
            due_at = _clean_due_at(entry.get("due_at"))
            priority = _clean_priority(entry.get("priority"))
            tags = _clean_tags(entry.get("tags"))
            cleaned.append((cat, title[:120], detail, due_at, priority, tags))
        if not cleaned:
            return jsonify(error="没有可保存的有效内容。"), 400
        ts = now_str()
        created = []
        with closing(sqlite3.connect(DB)) as db, db:
            for cat, title, detail, due_at, priority, tags in cleaned:
                cur = db.execute(
                    "INSERT INTO items(category, title, detail, due_at, priority, tags, is_done, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                    (cat, title, detail, due_at, priority, tags, ts),
                )
                row = db.execute(
                    "SELECT id, category, title, detail, is_done, created_at, due_at, priority, tags FROM items WHERE id = ?",
                    (cur.lastrowid,),
                ).fetchone()
                created.append(row_to_item(row))
        return jsonify(created=created), 201

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        return jsonify(error="请先输入一条内容再保存。"), 400
    title = title.strip()
    if len(title) > 120:
        return jsonify(error="标题请控制在 120 字以内。"), 400

    category = str(data.get("category") or "todo").strip()[:24] or "todo"
    detail = str(data.get("detail") or "").strip()
    if len(detail) > 1200:
        return jsonify(error="补充详情请控制在 1200 字以内。"), 400
    due_at = _clean_due_at(data.get("due_at"))
    priority = _clean_priority(data.get("priority"))
    tags = _clean_tags(data.get("tags"))

    ts = now_str()
    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute(
            "INSERT INTO items(category, title, detail, due_at, priority, tags, is_done, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (category, title, detail, due_at, priority, tags, ts),
        )
        row = db.execute(
            "SELECT id, category, title, detail, is_done, created_at, due_at, priority, tags FROM items WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return jsonify(item=row_to_item(row)), 201


@app.patch("/api/items/<int:item_id>")
def update_item(item_id):
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    with closing(sqlite3.connect(DB)) as db, db:
        existing = db.execute(
            "SELECT id, category, title, detail, is_done, created_at, due_at, priority, tags FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if not existing:
            return jsonify(error="未找到这条记录。"), 404

        category, title, detail, is_done = existing[1], existing[2], existing[3], existing[4]
        due_at, priority, tags = existing[6] or "", existing[7] or "normal", existing[8] or ""

        if "category" in data:
            c = str(data.get("category") or "").strip()[:24]
            if c:
                category = c
        if "title" in data:
            t = data.get("title")
            if not isinstance(t, str) or not t.strip():
                return jsonify(error="标题不能为空。"), 400
            if len(t.strip()) > 120:
                return jsonify(error="标题请控制在 120 字以内。"), 400
            title = t.strip()
        if "detail" in data:
            d = str(data.get("detail") or "").strip()
            if len(d) > 1200:
                return jsonify(error="补充详情请控制在 1200 字以内。"), 400
            detail = d
        if "due_at" in data:
            due_at = _clean_due_at(data.get("due_at"))
        if "priority" in data:
            priority = _clean_priority(data.get("priority"))
        if "tags" in data:
            tags = _clean_tags(data.get("tags"))
        if "is_done" in data:
            is_done = 1 if bool(data.get("is_done")) else 0

        db.execute(
            "UPDATE items SET category = ?, title = ?, detail = ?, due_at = ?, priority = ?, tags = ?, is_done = ? WHERE id = ?",
            (category, title, detail, due_at, priority, tags, is_done, item_id),
        )
        updated = db.execute(
            "SELECT id, category, title, detail, is_done, created_at, due_at, priority, tags FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return jsonify(item=row_to_item(updated))


@app.delete("/api/items/<int:item_id>")
def delete_item(item_id):
    err = check_origin()
    if err:
        return err
    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            return jsonify(error="未找到要删除的记录。"), 404
    return jsonify(ok=True, deleted_id=item_id)


# ==================== 知识库 & Chroma 双轨 RAG ====================
@app.get("/api/knowledge")
def get_knowledge():
    return jsonify(docs=list_documents(), status=rag_status())


@app.post("/api/knowledge")
def create_knowledge():
    err = check_origin()
    if err:
        return err

    if request.content_type and "multipart/form-data" in request.content_type:
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(error="请先选择要导入的文件。"), 400
        raw = f.read()
        if len(raw) > 8 * 1024 * 1024:
            return jsonify(error="单个导入文件请控制在 8MB 以内。"), 400
        try:
            content = extract_text_from_upload(f.filename, raw)
            title = (request.form.get("title") or "").strip() or f.filename
            doc = add_document(title, content, source="file")
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        warn = "" if doc.get("vector_indexed") else "资料已保存（当前仅关键词检索），请前往「系统设置」配置向量嵌入模型以启用 Chroma 向量召回。"
        return jsonify(doc=doc, status=rag_status(), warning=warn), 201

    data = request.get_json(silent=True) or {}
    try:
        doc = add_document(data.get("title"), data.get("content"), data.get("source") or "text")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    warn = "" if doc.get("vector_indexed") else "资料已保存（当前仅关键词检索），请前往「系统设置」配置向量嵌入模型以启用 Chroma 向量召回。"
    return jsonify(doc=doc, status=rag_status(), warning=warn), 201


@app.delete("/api/knowledge/<int:doc_id>")
def remove_knowledge(doc_id):
    err = check_origin()
    if err:
        return err
    if not delete_document(doc_id):
        return jsonify(error="未找到要删除的知识库资料。"), 404
    return jsonify(ok=True, deleted_id=doc_id, status=rag_status())


@app.post("/api/knowledge/search")
def search_knowledge_api():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    q = str(data.get("query") or "").strip()
    if not q:
        return jsonify(error="请输入测试查询词。"), 400
    mode = data.get("mode")
    top_k = data.get("top_k")
    try:
        hits = search_dual_track(q, top_k=top_k, mode=mode)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    warn = "" if has_embedding_config() else "尚未配置向量嵌入模型，当前仅返回关键词召回结果；前往「系统设置」配置后可开启 Chroma 向量双轨召回。"
    return jsonify(query=q, hits=hits, warning=warn, status=rag_status())


@app.post("/api/knowledge/rebuild")
def rebuild_knowledge_api():
    err = check_origin()
    if err:
        return err
    try:
        info = rebuild_index()
    except (EmbeddingNotConfiguredError, ValueError) as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True, **info, status=rag_status())


# ==================== 设置面板接口 ====================
@app.get("/api/settings")
def get_settings_api():
    return jsonify(settings=get_public_settings(), rag=rag_status(), memories=list_cross_memories())


@app.post("/api/settings")
def save_settings_api():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    updated = update_settings(data)
    return jsonify(ok=True, settings=updated, rag=rag_status(), memories=list_cross_memories())


@app.get("/api/memories")
def get_memories_api():
    return jsonify(memories=list_cross_memories())


@app.delete("/api/memories")
def clear_memories_api():
    err = check_origin()
    if err:
        return err
    clear_cross_memories()
    return jsonify(ok=True, memories=[])


@app.post("/api/settings/test")
def test_settings_api():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        res = test_llm_connection(
            api_base_url=data.get("api_base_url"),
            api_key=data.get("api_key"),
            chat_model=data.get("chat_model"),
        )
    except ServiceError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(res)


@app.post("/api/settings/test-embedding")
def test_embedding_api():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        res = test_embedding_connection(
            embedding_api_url=data.get("embedding_api_url"),
            embedding_api_key=data.get("embedding_api_key"),
            embedding_model=data.get("embedding_model"),
        )
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(res)


@app.post("/api/settings/models")
def fetch_models_api():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    kind = "embedding" if data.get("kind") == "embedding" else "chat"
    try:
        res = fetch_provider_models(
            api_base_url=data.get("api_base_url"),
            api_key=data.get("api_key"),
            kind=kind,
        )
    except ServiceError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(res)


# ==================== AI 搭子与多会话历史 ====================
@app.get("/api/ai/sessions")
def list_sessions():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            """SELECT s.id, s.title, s.updated_at, COUNT(m.id) AS msg_cnt
               FROM chat_sessions s
               LEFT JOIN messages m ON m.session_id = s.id
               GROUP BY s.id
               ORDER BY s.updated_at DESC, s.id DESC
               LIMIT 30"""
        ).fetchall()
    return jsonify(
        sessions=[
            {"id": r[0], "title": r[1], "updated_at": r[2], "message_count": r[3]}
            for r in rows
        ]
    )


@app.delete("/api/ai/sessions/<int:session_id>")
def delete_session(session_id):
    err = check_origin()
    if err:
        return err
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        cur = db.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
        if cur.rowcount == 0:
            return jsonify(error="未找到该对话记录。"), 404
    return jsonify(ok=True, deleted_id=session_id)


@app.get("/api/ai/history")
def ai_history():
    sid_arg = (request.args.get("session_id") or "").strip()
    with closing(sqlite3.connect(DB)) as db:
        if sid_arg.isdigit():
            sid = int(sid_arg)
        else:
            latest = db.execute("SELECT id FROM chat_sessions ORDER BY updated_at DESC, id DESC LIMIT 1").fetchone()
            sid = latest[0] if latest else None

        if sid is None:
            return jsonify(session_id=None, records=[])

        rows = db.execute(
            "SELECT id, question, reply, demo, created_at, actions_json, kb_hits_json, image_data_url FROM messages WHERE session_id = ? ORDER BY id ASC LIMIT 40",
            (sid,),
        ).fetchall()
    records = []
    for r in rows:
        try:
            acts = json.loads(r[5]) if r[5] else []
        except ValueError:
            acts = []
        try:
            hits = json.loads(r[6]) if r[6] else []
        except ValueError:
            hits = []
        records.append(
            {
                "id": r[0],
                "question": r[1],
                "reply": r[2],
                "demo": bool(r[3]),
                "created_at": r[4],
                "actions": acts if isinstance(acts, list) else [],
                "kb_hits": hits if isinstance(hits, list) else [],
                "image_data_url": r[7] or "",
            }
        )
    return jsonify(session_id=sid, records=records)


@app.delete("/api/ai/history")
def clear_ai_history():
    err = check_origin()
    if err:
        return err
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("DELETE FROM messages")
        db.execute("DELETE FROM chat_sessions")
    return jsonify(ok=True)


@app.post("/api/ai/assist")
def ai_assist():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "chat").strip()
    text = str(data.get("text") or "").strip()
    image_data_url = data.get("image_data_url")
    attached_text = str(data.get("attached_text") or "")
    attached_name = str(data.get("attached_name") or "")

    if action == "split":
        if not text:
            return jsonify(error="请先输入内容再让团团拆条。"), 400
        if len(text) > 2000:
            return jsonify(error="输入内容请控制在 2000 字以内。"), 400
        try:
            suggestions, is_demo = split_into_items(text)
        except ServiceError as exc:
            return jsonify(error=str(exc)), 502
        return jsonify(suggestions=suggestions, demo=is_demo)

    if not text and not image_data_url and not attached_text.strip():
        return jsonify(error="请先输入问题，或附上文件/图片再发给团团。"), 400
    if len(text) > 2000:
        return jsonify(error="提问内容请控制在 2000 字以内。"), 400
    if not text and image_data_url:
        text = "请帮我识别并整理这张图片里的重点内容。"
    elif not text and attached_text.strip():
        text = f"请帮我提炼这份资料《{attached_name or '附件'}》的核心重点。"

    use_context = bool(data.get("use_context", True))
    ref_item_ids = data.get("ref_item_ids") or []
    ref_kb_ids = data.get("ref_kb_ids") or []
    raw_sid = data.get("session_id")
    session_id = int(raw_sid) if str(raw_sid or "").isdigit() else None

    try:
        result = assist_reply(
            text=text,
            use_context=use_context,
            ref_item_ids=ref_item_ids,
            ref_kb_ids=ref_kb_ids,
            attached_text=attached_text,
            attached_name=attached_name,
            image_data_url=image_data_url,
            session_id=session_id,
        )
    except ServiceError as exc:
        return jsonify(error=str(exc)), 502

    ts = now_str()
    saved_img = image_data_url if (isinstance(image_data_url, str) and image_data_url.startswith("data:image/")) else ""
    saved_q = text + (f" [附件:{attached_name}]" if attached_name else "")
    with closing(sqlite3.connect(DB)) as db, db:
        if session_id is None:
            cur = db.execute(
                "INSERT INTO chat_sessions(title, created_at, updated_at) VALUES (?, ?, ?)",
                (text[:28], ts, ts),
            )
            session_id = cur.lastrowid
        else:
            exists = db.execute("SELECT id FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
            if not exists:
                cur = db.execute(
                    "INSERT INTO chat_sessions(title, created_at, updated_at) VALUES (?, ?, ?)",
                    (text[:28], ts, ts),
                )
                session_id = cur.lastrowid
            else:
                db.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (ts, session_id))
        db.execute(
            "INSERT INTO messages(session_id, question, reply, demo, created_at, actions_json, kb_hits_json, image_data_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                saved_q[:400],
                result["reply"],
                int(result["demo"]),
                ts,
                json.dumps(result.get("actions") or [], ensure_ascii=False),
                json.dumps(result.get("kb_hits") or [], ensure_ascii=False),
                saved_img,
            ),
        )
    maybe_record_cross_memory(session_id, text, result["reply"])
    result["session_id"] = session_id
    return jsonify(result)


@app.post("/api/ai/assist/stream")
def ai_assist_stream():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "").strip()
    image_data_url = data.get("image_data_url")
    attached_text = str(data.get("attached_text") or "")
    attached_name = str(data.get("attached_name") or "")

    if not text and not image_data_url and not attached_text.strip():
        return jsonify(error="请先输入问题，或附上文件/图片再发给团团。"), 400
    if len(text) > 2000:
        return jsonify(error="提问内容请控制在 2000 字以内。"), 400
    if not text and image_data_url:
        text = "请帮我识别并整理这张图片里的重点内容。"
    elif not text and attached_text.strip():
        text = f"请帮我提炼这份资料《{attached_name or '附件'}》的核心重点。"

    use_context = bool(data.get("use_context", True))
    ref_item_ids = data.get("ref_item_ids") or []
    ref_kb_ids = data.get("ref_kb_ids") or []
    raw_sid = data.get("session_id")
    session_id = int(raw_sid) if str(raw_sid or "").isdigit() else None

    def sse_format(event_name, payload):
        return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def generate():
        nonlocal session_id
        try:
            for item in assist_reply_stream(
                text=text,
                use_context=use_context,
                ref_item_ids=ref_item_ids,
                ref_kb_ids=ref_kb_ids,
                attached_text=attached_text,
                attached_name=attached_name,
                image_data_url=image_data_url,
                session_id=session_id,
            ):
                ev = item["event"]
                payload = item["data"]
                if ev == "final":
                    ts = now_str()
                    saved_img = image_data_url if (isinstance(image_data_url, str) and image_data_url.startswith("data:image/")) else ""
                    saved_q = text + (f" [附件:{attached_name}]" if attached_name else "")
                    with closing(sqlite3.connect(DB)) as db, db:
                        if session_id is None:
                            cur = db.execute(
                                "INSERT INTO chat_sessions(title, created_at, updated_at) VALUES (?, ?, ?)",
                                (text[:28], ts, ts),
                            )
                            session_id = cur.lastrowid
                        else:
                            exists = db.execute("SELECT id FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
                            if not exists:
                                cur = db.execute(
                                    "INSERT INTO chat_sessions(title, created_at, updated_at) VALUES (?, ?, ?)",
                                    (text[:28], ts, ts),
                                )
                                session_id = cur.lastrowid
                            else:
                                db.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (ts, session_id))
                        db.execute(
                            "INSERT INTO messages(session_id, question, reply, demo, created_at, actions_json, kb_hits_json, image_data_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                session_id,
                                saved_q[:400],
                                payload["reply"],
                                int(payload["demo"]),
                                ts,
                                json.dumps(payload.get("actions") or [], ensure_ascii=False),
                                json.dumps(payload.get("kb_hits") or [], ensure_ascii=False),
                                saved_img,
                            ),
                        )
                    maybe_record_cross_memory(session_id, text, payload["reply"])
                    payload["session_id"] = session_id
                    yield sse_format("done", payload)
                else:
                    yield sse_format(ev, payload)
        except ServiceError as exc:
            yield sse_format("error", {"error": str(exc)})
        except Exception:
            yield sse_format("error", {"error": "流式输出中断，请稍后重试。"})

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    }
    return Response(stream_with_context(generate()), mimetype="text/event-stream", headers=headers)


# ==================== EdgeTTS 语音合成 ====================
@app.get("/api/tts/voices")
def list_tts_voices():
    return jsonify(voices=CURATED_VOICES, current=get_config().get("tts_voice", "zh-CN-XiaoxiaoNeural"))


@app.post("/api/tts")
def tts_synthesize():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "").strip()
    voice = str(data.get("voice") or "").strip() or None
    lang = "en" if str(data.get("lang") or "").lower() == "en" else "zh"
    if not text:
        return jsonify(error="没有可朗读的内容。"), 400
    try:
        audio = synthesize_speech(text, voice=voice, lang=lang)
    except Exception as exc:
        return jsonify(error=f"语音合成失败：{exc}"), 502
    return Response(audio, mimetype="audio/mpeg", headers={"Cache-Control": "no-store"})


# ==================== 本地统计与备份 ====================
@app.get("/api/stats")
def stats():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT id, category, title, is_done, created_at FROM items ORDER BY id DESC"
        ).fetchall()
        msg_rows = db.execute("SELECT created_at FROM messages").fetchall()
        session_count = db.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]
        mem_count = db.execute("SELECT COUNT(*) FROM cross_session_memories").fetchone()[0]
        kb_chars = db.execute("SELECT COALESCE(SUM(LENGTH(content)), 0) FROM kb_documents").fetchone()[0]

    msg_count = len(msg_rows)
    total = len(rows)
    done_total = sum(1 for r in rows if r[3] == 1)
    pending_total = total - done_total
    completion_rate = round((done_total / total) * 100) if total else 0

    by_category = []
    seen_cats = list(CATEGORY_LABELS.keys())
    for r in rows:
        if r[1] not in seen_cats:
            seen_cats.append(r[1])
    for cat in seen_cats:
        cat_rows = [r for r in rows if r[1] == cat]
        c_total = len(cat_rows)
        c_done = sum(1 for r in cat_rows if r[3] == 1)
        by_category.append(
            {
                "category": cat,
                "label": CATEGORY_LABELS.get(cat, cat),
                "total": c_total,
                "done": c_done,
                "pending": c_total - c_done,
            }
        )

    today = datetime.now().date()
    daily_map = {(today - timedelta(days=i)).strftime("%Y-%m-%d"): 0 for i in range(6, -1, -1)}
    heat_map = {(today - timedelta(days=i)).strftime("%Y-%m-%d"): 0 for i in range(27, -1, -1)}
    active_dates = set()

    for r in rows:
        day_key = str(r[4])[:10]
        if day_key:
            active_dates.add(day_key)
        if day_key in daily_map:
            daily_map[day_key] += 1
        if day_key in heat_map:
            heat_map[day_key] += 1

    for (ts,) in msg_rows:
        day_key = str(ts)[:10]
        if day_key:
            active_dates.add(day_key)
        if day_key in heat_map:
            heat_map[day_key] += 1

    # 计算连续活跃天数（从今天或昨天开始往前连续计）
    streak_days = 0
    cursor = today if today.strftime("%Y-%m-%d") in active_dates else today - timedelta(days=1)
    while cursor.strftime("%Y-%m-%d") in active_dates:
        streak_days += 1
        cursor -= timedelta(days=1)

    recent_days = [{"date": k[5:], "count": v} for k, v in daily_map.items()]
    heatmap_days = [{"date": k[5:], "full_date": k, "count": v} for k, v in heat_map.items()]
    active_28_days = sum(1 for v in heat_map.values() if v > 0)

    recent_done = [
        {
            "id": r[0],
            "category": r[1],
            "category_label": CATEGORY_LABELS.get(r[1], r[1]),
            "title": r[2],
            "created_at": r[4],
        }
        for r in rows
        if r[3] == 1
    ][:8]

    st = rag_status()
    return jsonify(
        demo=is_demo_mode(),
        total=total,
        done=done_total,
        pending=pending_total,
        completion_rate=completion_rate,
        ai_interactions=msg_count,
        session_count=session_count,
        memory_count=mem_count,
        knowledge_count=st["doc_count"],
        chunk_count=st["chunk_count"],
        kb_total_chars=int(kb_chars or 0),
        streak_days=streak_days,
        active_28_days=active_28_days,
        rag=st,
        by_category=by_category,
        recent_days=recent_days,
        heatmap_days=heatmap_days,
        recent_done=recent_done,
    )


@app.get("/api/export/json")
def export_json():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT id, category, title, detail, is_done, created_at FROM items ORDER BY id ASC").fetchall()
    return jsonify(
        exported_at=now_str(),
        items=[row_to_item(r) for r in rows],
        knowledge=list_documents(),
    )


if __name__ == "__main__":
    mode_tip = "本地演示模式" if is_demo_mode() else "真实 API 模式"
    print(f"团团笔记完整版后端已启动 [{mode_tip} · {rag_status()['engine']}] -> http://127.0.0.1:5054")
    app.run(host="127.0.0.1", port=5054, debug=False)
