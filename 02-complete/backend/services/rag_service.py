"""完整版 RAG 双轨召回引擎：SQLite BM25 关键词轨道 + Chroma 向量相似度轨道 + RRF 融合重排。"""
import hashlib
import io
import json
import math
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime

import requests

from services.config_store import CHROMA_DIR, DB, get_config

try:
    import chromadb
    HAS_CHROMA = True
except Exception:
    chromadb = None
    HAS_CHROMA = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except Exception:
    PdfReader = None
    HAS_PYPDF = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except Exception:
    DocxDocument = None
    HAS_DOCX = False

SEED_DOCS = [
    (
        "90 秒作品展示结构指南.md",
        "90 秒作品展示建议分成三段：0-30秒讲真实日常痛点（为什么做这个个人工具）；"
        "30-60秒演示核心闭环（随手记一条、刷新不丢、让团团结合本地记录与知识库拆步骤或出题）；"
        "60-90秒展示同桌 3 分钟不解释盲测中发现的 1 个真实卡点以及你如何迭代改顺手。",
        "text",
    ),
    (
        "HTTP 状态码与接口排错速查.md",
        "常见前后端联调 HTTP 状态码：200/201 表示请求成功；400 表示前端参数校验未通过（例如空标题被拦截）；"
        "404 表示接口路径写错或对应 ID 记录不存在；500 表示后端 Python 代码抛出未捕获异常。"
        "排错三步法：先打开浏览器开发者工具 Network 看返回体，再看 Flask 终端堆栈报错，最后检查 SQLite 数据表。",
        "text",
    ),
]

STOPWORDS = {
    "怎么", "什么", "如何", "一下", "帮我", "可以", "这个", "那个", "我的", "今天",
    "问题", "看看", "哪个", "哪一", "先做", "最合", "合适", "记录", "未搞", "搞定",
    "还有", "以及", "或者", "如果", "因为", "所以", "就是", "一个", "一些", "内容",
    "结合", "总结", "这份", "引用", "进行", "通过", "使用",
}


class EmbeddingNotConfiguredError(ValueError):
    """未配置外部 Embedding API 时抛出，用于前端弹出清晰提示。"""


def has_embedding_config(cfg=None):
    c = cfg or get_config()
    return bool(
        (c.get("embedding_api_url") or "").strip()
        and (c.get("embedding_api_key") or "").strip()
        and (c.get("embedding_model") or "").strip()
    )

_chroma_client = None
_chroma_collection = None


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _get_collection():
    """获取或初始化本地持久化 Chroma Collection（cosine 空间）。"""
    global _chroma_client, _chroma_collection
    if not HAS_CHROMA:
        return None
    if _chroma_collection is None:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _chroma_collection = _chroma_client.get_or_create_collection(
            name="tuantuan_kb",
            metadata={"hnsw:space": "cosine"},
        )
    return _chroma_collection


def _reset_collection():
    global _chroma_client, _chroma_collection
    if not HAS_CHROMA:
        return None
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        _chroma_client.delete_collection("tuantuan_kb")
    except Exception:
        pass
    _chroma_collection = _chroma_client.get_or_create_collection(
        name="tuantuan_kb",
        metadata={"hnsw:space": "cosine"},
    )
    return _chroma_collection


def tokenize(text):
    """中英文混合切词：英文词 + 中文 2-gram，用于 BM25 关键词轨道与本地特征向量。"""
    low = (text or "").lower()
    en_words = re.findall(r"[a-z0-9_+#.-]{2,}", low)
    zh_chunks = re.findall(r"[\u4e00-\u9fff]+", low)
    zh_grams = []
    for chunk in zh_chunks:
        if len(chunk) == 1:
            zh_grams.append(chunk)
        else:
            for i in range(len(chunk) - 1):
                zh_grams.append(chunk[i : i + 2])
    return [t for t in (en_words + zh_grams) if t not in STOPWORDS]


def embed_text(text):
    """调用设置面板配置的 OpenAI 兼容 Embedding 接口生成向量；未配置或调用失败直接抛错提示。"""
    cfg = get_config()
    if not has_embedding_config(cfg):
        raise EmbeddingNotConfiguredError(
            "尚未配置向量嵌入模型，请先前往「系统设置 → 知识库向量嵌入（硅基流动）」填写 API Key。"
        )
    url = cfg["embedding_api_url"].strip()
    key = cfg["embedding_api_key"].strip()
    model = cfg["embedding_model"].strip()
    try:
        res = requests.post(
            url,
            headers={"Authorization": "Bearer " + key},
            json={"model": model, "input": (text or "")[:2000]},
            timeout=(8, 25),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise ValueError("向量嵌入接口响应超时，请检查网络或接口地址。") from None
    except requests.RequestException:
        raise ValueError("无法连接向量嵌入接口，请检查 Embedding API URL 是否正确。") from None

    if res.status_code != 200:
        raise ValueError(f"向量嵌入接口返回 {res.status_code}，请检查 API Key、模型名称或账户额度。")
    try:
        vec = res.json()["data"][0]["embedding"]
        if not isinstance(vec, list) or not vec:
            raise ValueError()
        return [float(x) for x in vec], "openai_compat"
    except (KeyError, IndexError, ValueError, TypeError):
        raise ValueError("向量嵌入接口返回格式不兼容 OpenAI 标准。") from None


def test_embedding_connection(embedding_api_url=None, embedding_api_key=None, embedding_model=None):
    """在设置面板测试当前嵌入配置是否可用，支持未保存的表单直测。"""
    cfg = get_config()
    url = (embedding_api_url or cfg.get("embedding_api_url") or "").strip()
    key = (embedding_api_key or "").strip()
    if not key or "••••" in key:
        key = (cfg.get("embedding_api_key") or "").strip()
    model = (embedding_model or cfg.get("embedding_model") or "").strip()
    if not url or not key or not model:
        raise EmbeddingNotConfiguredError(
            "尚未配置硅基流动 API Key，请先填写 API Key 再测试。"
        )
    try:
        res = requests.post(
            url,
            headers={"Authorization": "Bearer " + key},
            json={"model": model, "input": "团团笔记向量连通性测试"},
            timeout=(8, 25),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise ValueError("向量嵌入接口响应超时，请检查网络或接口地址。") from None
    except requests.RequestException:
        raise ValueError("无法连接向量嵌入接口，请检查 Embedding API URL 是否正确。") from None

    if res.status_code != 200:
        raise ValueError(f"向量嵌入接口返回 {res.status_code}，请检查 API Key、模型名称或账户额度。")
    try:
        vec = res.json()["data"][0]["embedding"]
        if not isinstance(vec, list) or not vec:
            raise ValueError()
    except (KeyError, IndexError, ValueError, TypeError):
        raise ValueError("向量嵌入接口返回格式不兼容 OpenAI 标准。") from None
    return {
        "ok": True,
        "provider": "openai_compat",
        "dim": len(vec),
        "message": f"连接成功（{model} · {len(vec)} 维）",
    }


def chunk_text(text, chunk_size=400, overlap=60):
    """按段落优先切分并保留滑动窗口重叠，兼顾可读性与上下文完整度。"""
    clean = re.sub(r"\r\n?", "\n", (text or "").strip())
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    chunks = []
    buf = ""
    for para in paragraphs:
        if len(para) > chunk_size:
            if buf:
                chunks.append(buf)
                buf = ""
            step = max(80, chunk_size - overlap)
            for start in range(0, len(para), step):
                part = para[start : start + chunk_size].strip()
                if part:
                    chunks.append(part)
        elif not buf:
            buf = para
        elif len(buf) + 2 + len(para) <= chunk_size:
            buf = f"{buf}\n\n{para}"
        else:
            chunks.append(buf)
            tail = buf[-overlap:].strip() if overlap > 0 and len(buf) > overlap else ""
            buf = f"{tail}\n{para}".strip() if tail else para
    if buf:
        chunks.append(buf)
    return chunks[:80]


def extract_text_from_upload(filename, raw_bytes):
    """解析上传的文本 / Markdown / CSV / PDF / Word 文件。"""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext == ".pdf":
        if not HAS_PYPDF:
            raise ValueError("后端未安装 pypdf，请先运行 pip install -r requirements.txt。")
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [(p.extract_text() or "").strip() for p in reader.pages[:40]]
        text = "\n\n".join(p for p in pages if p)
        if not text:
            raise ValueError("未能从该 PDF 提取到文字（可能是扫描图片版 PDF，建议截图后直接发给团团识图）。")
        return text
    if ext == ".docx":
        if not HAS_DOCX:
            raise ValueError("后端未安装 python-docx，请先运行 pip install -r requirements.txt。")
        doc = DocxDocument(io.BytesIO(raw_bytes))
        text = "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
        if not text:
            raise ValueError("该 Word 文档内容为空。")
        return text
    # 纯文本类：.txt / .md / .csv / .json
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("文件编码无法识别，请转为 UTF-8 文本后再导入。")


def init_rag():
    """初始化 SQLite 知识库文档表、切片表，并确保 Chroma 向量索引同步。"""
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS kb_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'text',
                chunk_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS kb_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL DEFAULT ''
            )"""
        )
        doc_count = db.execute("SELECT COUNT(*) FROM kb_documents").fetchone()[0]

    if doc_count == 0:
        for title, content, source in SEED_DOCS:
            try:
                add_document(title, content, source)
            except ValueError:
                # 首次启动时若网络不可达或嵌入接口暂不可用，降级仅写入 SQLite 切片，不阻塞启动
                ts = _now()
                with closing(sqlite3.connect(DB)) as db, db:
                    cur = db.execute(
                        "INSERT INTO kb_documents(title, content, source, chunk_count, created_at) VALUES (?, ?, ?, 1, ?)",
                        (title, content, source, ts),
                    )
                    db.execute(
                        "INSERT INTO kb_chunks(doc_id, chunk_index, content, embedding) VALUES (?, 0, ?, '')",
                        (cur.lastrowid, content),
                    )
    elif has_embedding_config():
        col = _get_collection()
        if col is not None and col.count() == 0:
            try:
                rebuild_index()
            except ValueError:
                pass


def _index_doc_chunks(doc_id, title, content, allow_rebuild=True):
    cfg = get_config()
    chunks = chunk_text(content, int(cfg["rag_chunk_size"]), int(cfg["rag_chunk_overlap"]))
    if not chunks:
        return 0, False

    emb_ready = has_embedding_config(cfg)
    col = _get_collection() if emb_ready else None
    chroma_ids, chroma_embs, chroma_docs, chroma_metas = [], [], [], []
    vector_indexed = False

    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("DELETE FROM kb_chunks WHERE doc_id = ?", (doc_id,))
        for idx, c_text in enumerate(chunks):
            vec = None
            if emb_ready:
                vec, _ = embed_text(f"{title}\n{c_text}")
            cur = db.execute(
                "INSERT INTO kb_chunks(doc_id, chunk_index, content, embedding) VALUES (?, ?, ?, ?)",
                (doc_id, idx, c_text, json.dumps(vec) if vec else ""),
            )
            chunk_id = cur.lastrowid
            if vec is not None:
                chroma_ids.append(f"c_{chunk_id}")
                chroma_embs.append(vec)
                chroma_docs.append(c_text)
                chroma_metas.append({"doc_id": int(doc_id), "doc_title": title, "chunk_index": idx, "chunk_id": int(chunk_id)})
        db.execute("UPDATE kb_documents SET chunk_count = ? WHERE id = ?", (len(chunks), doc_id))

    if col is not None and chroma_ids:
        try:
            col.upsert(ids=chroma_ids, embeddings=chroma_embs, documents=chroma_docs, metadatas=chroma_metas)
            vector_indexed = True
        except Exception:
            if allow_rebuild:
                rebuild_index()
                vector_indexed = True
    return len(chunks), vector_indexed


def add_document(title, content, source="text"):
    clean_title = str(title or "").strip()[:120]
    clean_content = str(content or "").strip()[:40000]
    if not clean_title or not clean_content:
        raise ValueError("资料标题和正文都不能为空。")
    clean_source = source if source in ("text", "file", "image") else "text"
    ts = _now()

    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute(
            "INSERT INTO kb_documents(title, content, source, chunk_count, created_at) VALUES (?, ?, ?, 0, ?)",
            (clean_title, clean_content, clean_source, ts),
        )
        doc_id = cur.lastrowid

    chunk_count, vector_indexed = _index_doc_chunks(doc_id, clean_title, clean_content)
    return {
        "id": doc_id,
        "title": clean_title,
        "content": clean_content,
        "source": clean_source,
        "chunk_count": chunk_count,
        "vector_indexed": vector_indexed,
        "char_count": len(clean_content),
        "created_at": ts,
    }


def list_documents():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            "SELECT id, title, content, source, chunk_count, created_at FROM kb_documents ORDER BY id DESC"
        ).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1],
            "content": r[2],
            "source": r[3],
            "chunk_count": r[4],
            "char_count": len(r[2] or ""),
            "created_at": r[5],
        }
        for r in rows
    ]


def get_documents_by_ids(doc_ids):
    clean_ids = [int(i) for i in (doc_ids or []) if str(i).isdigit()][:5]
    if not clean_ids:
        return []
    placeholders = ",".join("?" for _ in clean_ids)
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            f"SELECT id, title, content, source, chunk_count, created_at FROM kb_documents WHERE id IN ({placeholders})",
            clean_ids,
        ).fetchall()
    return [
        {"id": r[0], "title": r[1], "content": r[2], "source": r[3], "chunk_count": r[4], "created_at": r[5]}
        for r in rows
    ]


def delete_document(doc_id):
    with closing(sqlite3.connect(DB)) as db, db:
        chunk_rows = db.execute("SELECT id FROM kb_chunks WHERE doc_id = ?", (int(doc_id),)).fetchall()
        cur = db.execute("DELETE FROM kb_documents WHERE id = ?", (int(doc_id),))
        db.execute("DELETE FROM kb_chunks WHERE doc_id = ?", (int(doc_id),))
        if cur.rowcount == 0:
            return False

    col = _get_collection()
    if col is not None and chunk_rows:
        try:
            col.delete(ids=[f"c_{r[0]}" for r in chunk_rows])
        except Exception:
            pass
    return True


def rebuild_index():
    """清空 Chroma 并按当前嵌入配置重新建库；未配置 Embedding API 时直接报错提示。"""
    if not has_embedding_config():
        raise EmbeddingNotConfiguredError(
            "尚未配置向量嵌入模型，请先前往「系统设置 → 知识库向量嵌入（硅基流动）」填写 API Key。"
        )
    _reset_collection()
    docs = list_documents()
    total_chunks = 0
    for d in docs:
        cnt, _ = _index_doc_chunks(d["id"], d["title"], d["content"], allow_rebuild=False)
        total_chunks += cnt
    return {"doc_count": len(docs), "chunk_count": total_chunks, "chroma_ready": HAS_CHROMA}


def rag_status():
    cfg = get_config()
    emb_ready = has_embedding_config(cfg)
    col = _get_collection()
    chroma_cnt = col.count() if col is not None else 0
    with closing(sqlite3.connect(DB)) as db:
        doc_cnt = db.execute("SELECT COUNT(*) FROM kb_documents").fetchone()[0]
        chunk_cnt = db.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()[0]
    emb_label = f"{cfg['embedding_model']}" if emb_ready else "未配置（请在系统设置填写）"
    return {
        "engine": "ChromaDB 双轨 RAG" if (HAS_CHROMA and emb_ready) else "关键词检索（未配置向量模型）",
        "chroma_ready": HAS_CHROMA,
        "embedding_ready": emb_ready,
        "chroma_count": chroma_cnt,
        "doc_count": doc_cnt,
        "chunk_count": chunk_cnt,
        "rag_mode": cfg["rag_mode"],
        "embedding_label": emb_label,
        "supported_formats": [".txt", ".md", ".csv"] + ([".pdf"] if HAS_PYPDF else []) + ([".docx"] if HAS_DOCX else []),
    }


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search_dual_track(query, top_k=None, mode=None):
    """
    双轨召回主入口：
      轨道 A：SQLite BM25 关键词精确打分
      轨道 B：Chroma 向量库余弦相似度检索
      合并：RRF（Reciprocal Rank Fusion）融合 + 阈值过滤
    """
    q = (query or "").strip()
    if not q:
        return []

    cfg = get_config()
    k = int(top_k or cfg["rag_top_k"])
    active_mode = mode or cfg["rag_mode"]
    kw_weight = float(cfg["rag_kw_weight"])
    vec_weight = float(cfg["rag_vec_weight"])
    # bge-m3 等稠密中文向量对无关句子的基线余弦相似度通常在 0.30~0.44，保底 0.48 防误召回
    min_vec_sim = max(float(cfg["rag_min_score"]), 0.48)

    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute(
            """SELECT c.id, c.doc_id, d.title, c.chunk_index, c.content, c.embedding
               FROM kb_chunks c JOIN kb_documents d ON c.doc_id = d.id"""
        ).fetchall()
    if not rows:
        return []

    chunk_map = {
        r[0]: {"chunk_id": r[0], "doc_id": r[1], "title": r[2], "chunk_index": r[3], "content": r[4], "embedding": r[5]}
        for r in rows
    }

    # ---------- 轨道 1：BM25 关键词召回 ----------
    kw_ranked = []
    kw_scores = {}
    if active_mode in ("hybrid", "keyword"):
        q_tokens = tokenize(q)
        if q_tokens:
            N = len(rows)
            doc_tokens_map = {}
            df = Counter()
            total_len = 0
            for cid, info in chunk_map.items():
                toks = tokenize(f"{info['title']} {info['title']} {info['content']}")
                doc_tokens_map[cid] = toks
                total_len += len(toks)
                for t in set(toks):
                    df[t] += 1
            avgdl = max(1.0, total_len / N)
            k1, b = 1.5, 0.75

            for cid, toks in doc_tokens_map.items():
                tf = Counter(toks)
                dl = len(toks)
                score = 0.0
                matched_terms = 0
                for qt in set(q_tokens):
                    if tf[qt] > 0:
                        matched_terms += 1
                        idf = math.log(1.0 + (N - df[qt] + 0.5) / (df[qt] + 0.5))
                        score += idf * (tf[qt] * (k1 + 1)) / (tf[qt] + k1 * (1 - b + b * dl / avgdl))
                # 至少命中有效关键词且得分达标，避免日常闲聊误触发
                if score >= 0.85 and (matched_terms >= 2 or len(set(q_tokens)) == 1 or score >= 1.6):
                    kw_scores[cid] = round(score, 3)
            kw_ranked = sorted(kw_scores.keys(), key=lambda c: kw_scores[c], reverse=True)[: k * 2]

    # ---------- 轨道 2：Chroma 向量相似度召回 ----------
    vec_ranked = []
    vec_scores = {}
    if active_mode in ("hybrid", "vector"):
        if not has_embedding_config(cfg):
            if active_mode == "vector":
                raise EmbeddingNotConfiguredError(
                    "尚未配置向量嵌入模型，请先前往「系统设置 → 知识库向量嵌入」填写 API URL、API Key 和模型名称。"
                )
        else:
            col = _get_collection()
            try:
                q_vec, _ = embed_text(q)
                if col is not None and col.count() > 0:
                    n_res = min(max(k * 2, 4), col.count())
                    res = col.query(query_embeddings=[q_vec], n_results=n_res, include=["distances", "metadatas"])
                    metas = (res.get("metadatas") or [[]])[0]
                    dists = (res.get("distances") or [[]])[0]
                    for meta, dist in zip(metas, dists):
                        cid = int(meta.get("chunk_id", -1))
                        if cid not in chunk_map:
                            continue
                        sim = max(0.0, 1.0 - float(dist))
                        if sim >= min_vec_sim:
                            vec_scores[cid] = round(sim, 3)
                    vec_ranked = sorted(vec_scores.keys(), key=lambda c: vec_scores[c], reverse=True)
                else:
                    for cid, info in chunk_map.items():
                        try:
                            c_vec = json.loads(info["embedding"]) if info["embedding"] else []
                        except ValueError:
                            c_vec = []
                        sim = _cosine(q_vec, c_vec)
                        if sim >= min_vec_sim:
                            vec_scores[cid] = round(sim, 3)
                    vec_ranked = sorted(vec_scores.keys(), key=lambda c: vec_scores[c], reverse=True)[: k * 2]
            except ValueError:
                if active_mode == "vector":
                    raise

    # ---------- RRF 倒数秩双轨融合 ----------
    candidates = set(kw_ranked) | set(vec_ranked)
    if not candidates:
        return []

    kw_rank_map = {cid: idx + 1 for idx, cid in enumerate(kw_ranked)}
    vec_rank_map = {cid: idx + 1 for idx, cid in enumerate(vec_ranked)}

    pure_vec_min = max(min_vec_sim, 0.60)
    fused = []
    for cid in candidates:
        in_kw = cid in kw_rank_map
        in_vec = cid in vec_rank_map
        # 仅向量轨命中且无任何关键词重叠时，要求更高余弦相似度（防 bge-m3 跨题误召回）
        if in_vec and not in_kw and vec_scores.get(cid, 0.0) < pure_vec_min:
            continue
        rrf = 0.0
        if in_kw:
            rrf += kw_weight / (60.0 + kw_rank_map[cid])
        if in_vec:
            rrf += vec_weight / (60.0 + vec_rank_map[cid])

        if in_kw and in_vec:
            track = "双轨命中"
        elif in_vec:
            track = "向量相似"
        else:
            track = "关键词命中"

        info = chunk_map[cid]
        fused.append(
            {
                "chunk_id": cid,
                "doc_id": info["doc_id"],
                "title": info["title"],
                "chunk_index": info["chunk_index"],
                "content": info["content"],
                "snippet": info["content"][:180] + ("…" if len(info["content"]) > 180 else ""),
                "track": track,
                "kw_score": kw_scores.get(cid, 0.0),
                "vec_score": vec_scores.get(cid, 0.0),
                "rrf_score": round(rrf * 100, 2),
            }
        )

    fused.sort(key=lambda x: (x["rrf_score"], x["vec_score"], x["kw_score"]), reverse=True)
    return fused[:k]
