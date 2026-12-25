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

ZH_STOP_CHARS = set(
    "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无系军很情者最立代想已通并提直题党程展五果料象员革位入常文总次品式活设及管特件长求老头基资边流路级少图山统接知较将组见计别她手角期根论运农指几九区强放决西被干做必战先回则任取据处队南给色光门即保治北造百规热领七海口东导器压志世金增争济阶油思术极交受联什认六共权收证改清己美再采转更单风切打白教速花带安场身车例真务具万每目至达走积示议声报斗完类八离华名确才科张信马节话米整空元况今集温传土许步群广石记需段研界拉林律叫且究观越织装影算低持音众书布复容儿须际商非验连断深难近矿千周委素技备半办青省列习响约支般史感劳便团往酸历市克何除消构府称太准精值号率族维划选标写存候毛亲快效斯院查江型眼王按格养易置派层片始却专状育厂京识适属圆包火住调满县局照参红细引听该铁价严"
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


def _local_hash_embedding(text, dim=384):
    """零下载本地特征哈希向量（384 维 L2 归一化），免外部权重直接驱动 Chroma 余弦检索。"""
    vec = [0.0] * dim
    low = (text or "").lower()
    en_words = re.findall(r"[a-z0-9_+#.-]{2,}", low)
    zh_chunks = re.findall(r"[\u4e00-\u9fff]+", low)
    counts = Counter()
    weights = {}
    for w in en_words:
        k = "e:" + w
        counts[k] += 1
        weights[k] = 2.4
    for chunk in zh_chunks:
        for i in range(len(chunk) - 1):
            bg = chunk[i : i + 2]
            if bg not in STOPWORDS:
                k = "b:" + bg
                counts[k] += 1
                weights[k] = 1.6
        for ch in chunk:
            if ch not in ZH_STOP_CHARS:
                k = "c:" + ch
                counts[k] += 1
                weights[k] = 0.65
    if not counts:
        vec[0] = 1.0
        return vec
    for tok, freq in counts.items():
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign * weights[tok] * (1.0 + math.log(1.0 + freq))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def embed_text(text):
    """按设置面板配置生成向量：优先调用 OpenAI 兼容 Embedding 接口，未配或失败时自动回退本地特征向量。"""
    cfg = get_config()
    if (
        cfg.get("embedding_provider") == "openai_compat"
        and cfg.get("embedding_api_url")
        and cfg.get("embedding_api_key")
        and cfg.get("embedding_model")
    ):
        try:
            res = requests.post(
                cfg["embedding_api_url"],
                headers={"Authorization": "Bearer " + cfg["embedding_api_key"]},
                json={"model": cfg["embedding_model"], "input": text[:2000]},
                timeout=(6, 20),
                allow_redirects=False,
            )
            if res.status_code == 200:
                vec = res.json()["data"][0]["embedding"]
                if isinstance(vec, list) and vec:
                    return [float(x) for x in vec], "openai_compat"
        except Exception:
            pass
    return _local_hash_embedding(text), "local_hash"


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
            add_document(title, content, source)
    else:
        # 若 Chroma 目录被清空或首次切换，自动补建向量索引
        col = _get_collection()
        if col is not None and col.count() == 0:
            rebuild_index()


def _index_doc_chunks(doc_id, title, content):
    cfg = get_config()
    chunks = chunk_text(content, int(cfg["rag_chunk_size"]), int(cfg["rag_chunk_overlap"]))
    if not chunks:
        return 0

    col = _get_collection()
    chroma_ids, chroma_embs, chroma_docs, chroma_metas = [], [], [], []

    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("DELETE FROM kb_chunks WHERE doc_id = ?", (doc_id,))
        for idx, c_text in enumerate(chunks):
            vec, _ = embed_text(f"{title}\n{c_text}")
            cur = db.execute(
                "INSERT INTO kb_chunks(doc_id, chunk_index, content, embedding) VALUES (?, ?, ?, ?)",
                (doc_id, idx, c_text, json.dumps(vec)),
            )
            chunk_id = cur.lastrowid
            chroma_ids.append(f"c_{chunk_id}")
            chroma_embs.append(vec)
            chroma_docs.append(c_text)
            chroma_metas.append({"doc_id": int(doc_id), "doc_title": title, "chunk_index": idx, "chunk_id": int(chunk_id)})
        db.execute("UPDATE kb_documents SET chunk_count = ? WHERE id = ?", (len(chunks), doc_id))

    if col is not None and chroma_ids:
        try:
            col.upsert(ids=chroma_ids, embeddings=chroma_embs, documents=chroma_docs, metadatas=chroma_metas)
        except Exception:
            # 维度变化（例如切换了 Embedding 模型）时自动重建整个 Chroma 集合
            rebuild_index()
    return len(chunks)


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

    chunk_count = _index_doc_chunks(doc_id, clean_title, clean_content)
    return {
        "id": doc_id,
        "title": clean_title,
        "content": clean_content,
        "source": clean_source,
        "chunk_count": chunk_count,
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
    """清空 Chroma 并按当前切片与嵌入配置重新建库。"""
    _reset_collection()
    docs = list_documents()
    total_chunks = 0
    for d in docs:
        total_chunks += _index_doc_chunks(d["id"], d["title"], d["content"])
    return {"doc_count": len(docs), "chunk_count": total_chunks, "chroma_ready": HAS_CHROMA}


def rag_status():
    cfg = get_config()
    col = _get_collection()
    chroma_cnt = col.count() if col is not None else 0
    with closing(sqlite3.connect(DB)) as db:
        doc_cnt = db.execute("SELECT COUNT(*) FROM kb_documents").fetchone()[0]
        chunk_cnt = db.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()[0]
    emb_label = (
        f"外部向量 ({cfg['embedding_model']})"
        if cfg.get("embedding_provider") == "openai_compat" and cfg.get("embedding_api_key")
        else "本地特征向量 (384维 · 免Key)"
    )
    return {
        "engine": "ChromaDB 双轨 RAG" if HAS_CHROMA else "SQLite 降级双轨 RAG",
        "chroma_ready": HAS_CHROMA,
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
    min_vec_sim = float(cfg["rag_min_score"])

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
        q_vec, _ = embed_text(q)
        col = _get_collection()
        if col is not None and col.count() > 0:
            try:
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
            except Exception:
                pass
        else:
            # 仅在未安装 chromadb 时的降级余弦检索
            for cid, info in chunk_map.items():
                try:
                    c_vec = json.loads(info["embedding"]) if info["embedding"] else []
                except ValueError:
                    c_vec = []
                sim = _cosine(q_vec, c_vec)
                if sim >= min_vec_sim:
                    vec_scores[cid] = round(sim, 3)
            vec_ranked = sorted(vec_scores.keys(), key=lambda c: vec_scores[c], reverse=True)[: k * 2]

    # ---------- RRF 倒数秩双轨融合 ----------
    candidates = set(kw_ranked) | set(vec_ranked)
    if not candidates:
        return []

    kw_rank_map = {cid: idx + 1 for idx, cid in enumerate(kw_ranked)}
    vec_rank_map = {cid: idx + 1 for idx, cid in enumerate(vec_ranked)}

    fused = []
    for cid in candidates:
        in_kw = cid in kw_rank_map
        in_vec = cid in vec_rank_map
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
