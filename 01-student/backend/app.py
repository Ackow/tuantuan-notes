"""团团笔记学生起步后端：提供单表 items 增删改查与按需 AI 搭子接口（监听 127.0.0.1:5054）。"""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from services.client import DEMO, ServiceError
from services.llm_service import assist_reply, split_into_items

ROOT = Path(__file__).resolve().parent
DB = ROOT / "tuantuan.db"
FRONT = ROOT.parent / "frontend"

app = Flask(__name__, static_folder=str(FRONT / "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 65536


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


with closing(sqlite3.connect(DB)) as db, db:
    db.execute(
        """CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL DEFAULT 'todo',
            title TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            is_done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            reply TEXT NOT NULL,
            demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )"""
    )


def check_origin():
    origin = request.headers.get("Origin")
    allowed = {request.host_url.rstrip("/"), "http://127.0.0.1:5054", "http://localhost:5054"}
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
    }


@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index_page():
    if not (FRONT / "index.html").is_file():
        return "团团笔记后端已启动！请先按练习单在 frontend 文件夹里生成 index.html，再刷新本页。"
    return send_from_directory(FRONT, "index.html")


@app.get("/api/health")
def health():
    return jsonify(ok=True, demo=DEMO)


@app.get("/api/items")
def list_items():
    category = (request.args.get("category") or "").strip()
    done_arg = (request.args.get("is_done") or "").strip()
    kw = (request.args.get("q") or "").strip()

    sql = "SELECT id, category, title, detail, is_done, created_at FROM items WHERE 1=1"
    params = []
    if category and category != "all":
        sql += " AND category = ?"
        params.append(category)
    if done_arg in ("0", "1"):
        sql += " AND is_done = ?"
        params.append(int(done_arg))
    if kw:
        sql += " AND (title LIKE ? OR detail LIKE ?)"
        params.extend([f"%{kw}%", f"%{kw}%"])

    sql += " ORDER BY is_done ASC, id DESC"
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(sql, params).fetchall()
        all_rows = db.execute("SELECT category, is_done FROM items").fetchall()

    by_cat = {}
    for cat, _ in all_rows:
        by_cat[cat] = by_cat.get(cat, 0) + 1
    counts = {
        "all": len(all_rows),
        "pending": sum(1 for _, d in all_rows if d == 0),
        "by_category": by_cat,
    }
    return jsonify(items=[row_to_item(r) for r in rows], counts=counts)


@app.post("/api/items")
def create_item():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        return jsonify(error="请先输入一条内容再保存。"), 400
    title = title.strip()[:120]
    category = str(data.get("category") or "todo").strip()[:24] or "todo"
    detail = str(data.get("detail") or "").strip()[:1200]
    ts = now_str()
    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute(
            "INSERT INTO items(category, title, detail, is_done, created_at) VALUES (?, ?, ?, 0, ?)",
            (category, title, detail, ts),
        )
        row = db.execute(
            "SELECT id, category, title, detail, is_done, created_at FROM items WHERE id = ?",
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
            "SELECT id, category, title, detail, is_done, created_at FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if not existing:
            return jsonify(error="未找到这条记录。"), 404
        category = str(data.get("category") or existing[1]).strip()[:24] or existing[1]
        title = existing[2]
        if "title" in data:
            if not isinstance(data["title"], str) or not data["title"].strip():
                return jsonify(error="标题不能为空。"), 400
            title = data["title"].strip()[:120]
        detail = str(data["detail"]).strip()[:1200] if "detail" in data else existing[3]
        is_done = (1 if bool(data["is_done"]) else 0) if "is_done" in data else existing[4]
        db.execute(
            "UPDATE items SET category = ?, title = ?, detail = ?, is_done = ? WHERE id = ?",
            (category, title, detail, is_done, item_id),
        )
        row = db.execute(
            "SELECT id, category, title, detail, is_done, created_at FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return jsonify(item=row_to_item(row))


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


@app.get("/api/ai/history")
def ai_history():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT id, question, reply, demo, created_at FROM messages ORDER BY id DESC LIMIT 20"
        ).fetchall()
    return jsonify(
        records=[
            {"id": r[0], "question": r[1], "reply": r[2], "demo": bool(r[3]), "created_at": r[4]}
            for r in reversed(rows)
        ]
    )


@app.post("/api/ai/assist")
def ai_assist():
    err = check_origin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "chat").strip()
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        return jsonify(error="请先输入文字。"), 400
    text = text.strip()[:2000]
    if action == "split":
        suggestions, is_demo = split_into_items(text)
        return jsonify(suggestions=suggestions, demo=is_demo)

    use_context = bool(data.get("use_context", True))
    try:
        reply, is_demo, ctx_count, slip = assist_reply(text, use_context=use_context)
    except ServiceError as exc:
        return jsonify(error=str(exc)), 502

    with closing(sqlite3.connect(DB)) as db, db:
        db.execute(
            "INSERT INTO messages(question, reply, demo, created_at) VALUES (?, ?, ?, ?)",
            (text, reply, int(is_demo), now_str()),
        )
    return jsonify(reply=reply, demo=is_demo, context_count=ctx_count, context_slip=slip)


if __name__ == "__main__":
    print("当前模式：" + ("本地演示" if DEMO else "真实问答，请留意 API 用量"))
    app.run(host="127.0.0.1", port=5054, debug=False)
