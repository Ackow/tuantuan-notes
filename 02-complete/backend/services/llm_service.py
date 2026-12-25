"""团团笔记 AI 搭子服务：整合上下文记忆、Chroma 双轨 RAG 召回、@引用、附件读取与 DeepSeek 识图。"""
import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime

from services.client import (
    ServiceError,
    VisionUnsupportedError,
    ask_deepseek,
    ask_deepseek_stream,
    format_context_slip,
    get_items_by_ids,
    get_pending_items,
    is_demo_mode,
)
from services.config_store import DB
from services.memory_service import get_cross_session_context, get_session_memory_context
from services.rag_service import get_documents_by_ids, search_dual_track

SYSTEM_BASE = (
    "你是个人学习助手「团团笔记」里的学习搭子团团。"
    "回答要求：平实、克制、结构清晰，不讲客套空话，不用夸张感叹号。"
    "如果用户只是日常打招呼或简单寒暄（如「你好」「在吗」「哈喽」），直接简短自然地回应即可，绝对不要主动把用户的待办、错题或知识库清单全盘列出来；"
    "只有当用户明确询问待办、笔记、复盘、知识库或主动引用了内容时，再结合上下文小纸条作答，并在需要分段时用「01 / 02」标出重点。"
    "不要在正文中重复罗列「命中了某某知识库文件」，参考来源会由界面底部卡片单独展示。"
    "拆步骤时控制在 3 条以内；助记生词时给 1 个生活化短例句；出变式题时先只出题不直接剧透答案。"
    "【真实写入能力】当用户明确要求「加入错题集 / 写入复盘 / 记成待办 / 帮我记一条 / 存入摘录」时，"
    "你必须在回复最后附带隐藏指令块（可多个），严格使用如下格式："
    "<save_item>{\"category\":\"review|todo|note\",\"title\":\"完整原题题干或简洁标题（60字内）\",\"detail\":\"用清晰 Markdown（换行、列表、加粗）写答案、解题步骤与易错点\",\"due_at\":\"YYYY-MM-DD HH:MM 或空字符串\",\"priority\":\"normal|high|low\",\"tags\":\"标签用逗号分隔，无则空\"}</save_item>。"
    "重要规则：如果是识图解题或错题加入复盘，title 必须是识别出的【原题题干】（例如「当 x→∞ 时，函数 f(x) = 3x² - 5x + 2 的极限是？」），绝对禁止把用户的口语指令（「这题我不会做，教我然后加入错题集」）当作 title；"
    "detail 只写干货解析（保留换行与 Markdown 格式），不要夹带「已加入错题集」或同类练习题等聊天话术。"
    "系统会自动解析该标签并真实写入本地数据库；只有输出了该标签才能在正文中说「已帮你写入」，如果用户没有要求保存则不要输出该标签。"
)

_SAVE_ITEM_RE = re.compile(r"<save_item>\s*(\{.*?\})\s*</save_item>", re.DOTALL | re.IGNORECASE)


def _extract_and_save_items(raw_text):
    """解析回复末尾的 <save_item>{...}</save_item> 并真实写入 SQLite items 表，返回 (干净正文, saved_items)。"""
    text = raw_text or ""
    matches = _SAVE_ITEM_RE.findall(text)
    saved = []
    if matches and DB.is_file():
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        with closing(sqlite3.connect(DB)) as db, db:
            for block in matches[:5]:
                try:
                    obj = json.loads(block)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                title = str(obj.get("title") or "").strip()[:120]
                if not title:
                    continue
                cat = str(obj.get("category") or "review").strip()
                if cat not in ("todo", "note", "review"):
                    cat = "review"
                detail = str(obj.get("detail") or "").strip()[:1200]
                due_at = str(obj.get("due_at") or "").strip().replace("T", " ")[:16]
                priority = str(obj.get("priority") or "normal").strip().lower()
                if priority not in ("low", "normal", "high"):
                    priority = "normal"
                raw_tags = str(obj.get("tags") or "").replace("，", ",").replace("、", ",")
                tags = ",".join(dict.fromkeys(p.strip()[:16] for c in raw_tags.split(",") for p in c.split() if p.strip()))
                cur = db.execute(
                    "INSERT INTO items(category, title, detail, due_at, priority, tags, is_done, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                    (cat, title, detail, due_at, priority, tags, ts),
                )
                saved.append({"id": cur.lastrowid, "category": cat, "title": title, "due_at": due_at})
    clean = _SAVE_ITEM_RE.sub("", text).strip()
    return clean, saved

_GREETING_RE = re.compile(
    r"^(?:你好|您好|你好呀|你好啊|哈喽|嗨|在吗|在不在|早|早安|早上好|中午好|下午好|晚上好|团团|团团你好|hi|hello|hey)[!！?？。.~～\s]*$",
    re.IGNORECASE,
)


def _is_casual_greeting(text, ref_item_ids=None, ref_kb_ids=None, attached_text="", has_image=False):
    if ref_item_ids or ref_kb_ids or (attached_text or "").strip() or has_image:
        return False
    return bool(_GREETING_RE.match((text or "").strip()))

SPLIT_SYSTEM = (
    "你是笔记整理助手。请把用户输入的零散通知或长段文字拆解为 1 到 4 条简洁记录。"
    "只输出合法 JSON 数组，不要输出任何额外解释或代码块标记。"
    "数组每项格式为：{\"category\":\"todo|note|review\",\"title\":\"不超过36字的一句话标题\",\"detail\":\"补充细节，无则空字符串\"}。"
    "判断规则：需要去做的任务/截止事项归为 todo；错题/易混点/问答归为 review；单词/金句/知识摘抄归为 note。"
)


def local_split_text(raw_text):
    parts = [
        p.strip(" \t\r\n-•·1234567890.、；;")
        for p in re.split(r"[\n；;。！!]+", raw_text)
        if p and p.strip(" \t\r\n-•·1234567890.、；;")
    ]
    if not parts:
        parts = [raw_text.strip()]

    results = []
    for seg in parts[:5]:
        low = seg.lower()
        if any(k in low for k in ("vs", "区别", "为什么", "易错", "错因", "？", "?")):
            cat = "review"
        elif any(
            k in seg
            for k in ("截止", "交", "提交", "记得", "开会", "准备", "报名", "买", "去", "完成", "待办", "整理", "取", "打卡")
        ):
            cat = "todo"
        else:
            cat = "note"

        if len(seg) <= 34:
            title, detail = seg, ""
        else:
            title, detail = seg[:32] + "…", seg
        results.append({"category": cat, "title": title, "detail": detail})
    return results


def split_into_items(raw_text):
    if is_demo_mode():
        return local_split_text(raw_text), True

    reply = ask_deepseek(SPLIT_SYSTEM, raw_text, history=None)
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip(), flags=re.IGNORECASE)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list) and parsed:
            valid = []
            for entry in parsed[:5]:
                if not isinstance(entry, dict):
                    continue
                title = str(entry.get("title") or "").strip()[:80]
                if not title:
                    continue
                cat = str(entry.get("category") or "todo").strip()
                if cat not in ("todo", "note", "review"):
                    cat = "note"
                detail = str(entry.get("detail") or "").strip()[:500]
                valid.append({"category": cat, "title": title, "detail": detail})
            if valid:
                return valid, False
    except ValueError:
        pass
    return local_split_text(raw_text), False


def _build_actions(text, reply, has_image, attached_name):
    actions = []
    if has_image:
        # 优先从回复中提取原题行，避免把「这题我不会做」当成错题标题
        title_guess = ""
        for line in (reply or "").splitlines():
            clean_l = re.sub(r"^[#*\-\s]+", "", line).strip()
            if clean_l.startswith(("原题", "题目")):
                title_guess = re.sub(r"^(?:原题|题目)[：:\s]*", "", clean_l).strip()
                break
        if not title_guess:
            title_guess = (text or "图片识题整理").strip()
        actions.append(
            {
                "label": "存入复盘卡",
                "type": "save_item",
                "payload": {"category": "review", "title": title_guess[:80], "detail": (reply or "")[:1200]},
            }
        )
        actions.append(
            {
                "label": "存入知识库",
                "type": "save_kb",
                "payload": {"title": f"识图笔记：{(text or '图片重点')[:24]}", "content": reply[:3000], "source": "image"},
            }
        )
        return actions

    if attached_name:
        actions.append(
            {
                "label": "存入知识库",
                "type": "save_kb",
                "payload": {"title": attached_name[:50], "content": reply[:3000], "source": "file"},
            }
        )
        actions.append(
            {
                "label": "按资料出 1 道考题",
                "type": "prompt",
                "prompt": f"根据刚才的资料《{attached_name}》，给我出 1 道检验理解的小题，先别剧透答案。",
            }
        )
        return actions

    if "逐字稿" in text or "提纲" in text or "展示" in text:
        actions.append({"label": "压缩到 60 秒", "type": "prompt", "prompt": "把刚才的展示稿压缩成更精炼的 60 秒口播版。"})
        actions.append(
            {
                "label": "存为待办备注",
                "type": "save_item",
                "payload": {"category": "todo", "title": "打磨 90 秒作品展示口播稿", "detail": reply[:600]},
            }
        )
    elif "考考我" in text or "错题" in text or "状态码" in text:
        actions.append({"label": "揭晓答案与解析", "type": "prompt", "prompt": "请告诉我刚才那道题的答案，并给一句防踩坑口诀。"})
        actions.append({"label": "再出一道变式题", "type": "prompt", "prompt": "围绕同一知识点再出一道场景变式题。"})
    else:
        actions.append({"label": "生成 90 秒展示逐字稿", "type": "prompt", "prompt": "帮我把作品展示提纲拆一下，生成 90 秒逐字稿吧！"})
        actions.append({"label": "挑一条复盘题考考我", "type": "prompt", "prompt": "挑一条我的复盘错题，出题考考我。"})
        actions.append({"label": "拆成 3 个起步动作", "type": "prompt", "prompt": "把最优先的一条待办拆成 3 个 5 分钟内就能动手的微步骤。"})
    return actions[:3]


def _demo_assist_reply(text, items, rag_hits, use_context, attached_name, attached_text, has_image):
    """本地演示回复：正文保持干净自然，绝不夹带「命中了某某知识库」调试括号。"""
    if _is_casual_greeting(text, attached_text=attached_text, has_image=has_image):
        return "你好，我是团团。有什么想梳理的待办、错题或资料，直接发给我即可。"

    if has_image:
        return (
            "已收到你上传的图片，整理要点如下：\n\n"
            "01 画面重点识别：\n"
            "• 已自动路由至多模态通道（真实模式下使用同一个 API Key 调用 deepseek-flash）\n"
            "• 提取出核心题干与关键推导步骤，可直接沉淀为复盘笔记\n\n"
            "02 下一步建议：\n"
            "点下方按钮可将本次整理一键存入「复盘卡」或「知识库」；在左侧「设置」中填入 API Key 并关闭演示模式即可切换真实识图。"
        )

    if attached_name and attached_text:
        preview = attached_text.strip().replace("\n", " ")[:100]
        return (
            f"已读取你附加的文件《{attached_name}》（共 {len(attached_text)} 字）：\n\n"
            f"01 内容摘录：\n「{preview}…」\n\n"
            "02 建议动作：\n"
            "• 点击下方「存入知识库」完成切片与 Chroma 向量入库\n"
            "• 或直接让我按这份材料提炼 3 条待办 / 出 1 道自测题"
        )

    if not use_context and not rag_hits:
        return (
            "当前已关闭「上下文记忆」，我看不到左侧便签本与历史对话，只能给一条通用建议：\n\n"
            "01 通用起步法：\n"
            "先挑今天截止时间最近的一件小事动手做 5 分钟，降低心理阻力。\n\n"
            "打开右上角「上下文记忆」开关再问一次，即可对比读日记本后的定制回答。"
        )

    if "逐字稿" in text or "展示" in text:
        return (
            "为你整理了一版 90 秒作品展示逐字稿（分三段）：\n\n"
            "01 0-30s 痛点开场：\n"
            "“大家好，平时待办、摘录和错题散在好几个软件里，所以我用两天时间做出了团团笔记。”\n\n"
            "02 30-60s 核心闭环：\n"
            "“前端随手记一条就能落进 SQLite，刷新不丢；个人知识库接入了 Chroma 双轨召回，右边团团搭子能结合笔记和资料帮我拆步骤、出考题。”\n\n"
            "03 60-90s 盲测改进：\n"
            "“同桌 3 分钟盲测时发现复盘答案直接露在外面没法自测，所以我改成了折叠解析盒加已掌握归档。”"
        )

    if "考考我" in text or "错题" in text or "变式" in text:
        return (
            "结合你的复盘记录，来一道快测题：\n\n"
            "01 场景题：\n"
            "用户在团团笔记输入框里只敲了 3 个空格就点「记录」，后端拦截后应该返回 HTTP 状态码 400 还是 500？\n\n"
            "02 提示：\n"
            "先别偷看左侧解析盒，直接回复你的判断和一句话理由。"
        )

    if "400" in text or "500" in text or "状态码" in text or "排错" in text:
        return (
            "前后端联调遇到状态码异常，可以按这个顺序快速定位：\n\n"
            "01 区分责任边界：\n"
            "• 400 是客户端传参不合法（空输入、字段格式错）\n"
            "• 404 是接口路径拼错或 ID 不存在\n"
            "• 500 是后端 Python 抛出了未捕获异常\n\n"
            "02 三步排错法：\n"
            "先看浏览器 Network 返回体 → 再看 Flask 终端报错栈 → 最后核对 SQLite 表数据。"
        )

    if "造" in text or "生词" in text or "例句" in text:
        return (
            "给你一个贴近校园生活的场景例句：\n\n"
            "01 例句：\n"
            "The weekend always feels ephemeral when you have a Monday deadline.\n"
            "（一想到周一的截止时间，周末就显得转瞬即逝。）\n\n"
            "02 记忆建议：\n"
            "点左侧卡片右上角的「朗读」跟读两遍，顺手联想一下本周的截止任务。"
        )

    if "拆" in text:
        first = items[0]["title"] if items else "当前最优先的任务"
        return (
            f"帮你把「{first}」拆成 3 个零压力起步动作：\n\n"
            "01 列骨架（2 分钟）：先写出 3 个核心小标题，不纠结文笔\n"
            "02 填素材（5 分钟）：对照左侧已有记录补进例子或截图\n"
            "03 快收尾（2 分钟）：通读一遍删掉废话，回到左栏打钩归档"
        )

    if rag_hits and not any(k in text for k in ("今天", "先做", "未搞定")):
        top = rag_hits[0]
        return (
            "结合你知识库中的相关资料，核心要点整理如下：\n\n"
            f"01 重点摘录：\n{top['content'][:220]}\n\n"
            "02 下一步：\n你可以点击下方参考来源查看完整切片，或让我基于这份资料帮你出 1 道检验题。"
        )

    if not items:
        return "你左侧的记录已经全部搞定归档了。可以在顶部速记框记一条新想法，或在「知识库」中导入学习资料。"

    first = items[0]["title"]
    others = items[1:3]
    lines = [
        f"为你梳理了当前未搞定的 {len(items)} 条记录，优先级建议如下：",
        "",
        "01 最优先推荐：",
        f"• {first}（建议现在先花 5 分钟起个头）",
    ]
    if others:
        lines.append("")
        lines.append("02 碎片时间随时完成：")
        for it in others:
            lines.append(f"• [{it['category_label']}] {it['title']}")
    return "\n".join(lines)


def _generate_followups_with_llm(question, answer):
    """调用当前配置的 LLM，基于刚完成的对话动态生成 2-3 条简短追问。"""
    system = (
        "你是对话追问建议生成器。根据用户的提问和助手的回复，生成 2 到 3 个用户接下来最可能点击的简短中文追问。"
        "严格输出一个 JSON 字符串数组，例如 [\"帮我拆成具体步骤\", \"出一道变式题考考我\"]。"
        "每个追问不超过 16 个汉字，不要输出任何额外解释或代码块标记。"
    )
    prompt = f"用户提问：{question[:240]}\n助手回复：{answer[:420]}"
    try:
        raw = ask_deepseek(system, prompt, history=None)
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            qs = [str(x).strip()[:28] for x in parsed if isinstance(x, str) and x.strip()]
            return qs[:3]
    except (ServiceError, ValueError, TypeError):
        pass
    return []


def _demo_followups(question, answer, has_image, attached_title):
    q = (question or "").strip()
    if _is_casual_greeting(q, attached_text=attached_title, has_image=has_image):
        return ["帮我看看今天未搞定的记录", "挑一条复盘题考考我"]
    if has_image:
        return ["按这道题再出一道变式题", "帮我总结这类题的避坑口诀"]
    if attached_title:
        return [f"针对《{attached_title[:12]}》出 2 道自测题", "把这份资料拆成 3 个复习行动"]
    if any(k in q for k in ("400", "500", "报错", "接口", "排错")):
        return ["给我一份 3 步联调排错清单", "考我一道状态码辨析题"]
    if any(k in q for k in ("先做", "优先", "待办", "提纲", "90")):
        return ["帮我生成 90 秒展示逐字稿", "把最优先任务拆成 3 个 5 分钟动作"]
    if any(k in q for k in ("考", "出题", "测", "错题")):
        return ["公布参考答案与解析", "再换一道更难的变式题"]
    return ["把刚才的建议拆成 3 个起步动作", "基于这个主题出 1 道自测题"]


def _combine_actions(question, answer, has_image, attached_title, followups, already_saved=False):
    actions = []
    # 先保留实用入库动作（若已自动落库则跳过重复的「存入复盘卡」按钮）
    base_actions = _build_actions(question, answer, has_image, attached_title)
    for act in base_actions:
        if act.get("type") == "save_item" and already_saved:
            continue
        if act.get("type") in ("save_item", "save_kb"):
            actions.append(act)
    # 追问芯片全部使用动态生成结果
    for fq in (followups or [])[:3]:
        actions.append({"type": "prompt", "label": fq, "prompt": fq})
    return actions


def assist_reply(
    text,
    use_context=True,
    ref_item_ids=None,
    ref_kb_ids=None,
    attached_text="",
    attached_name="",
    image_data_url=None,
    session_id=None,
):
    has_image = bool(image_data_url and isinstance(image_data_url, str) and image_data_url.startswith("data:image/"))
    attached_clean = (attached_text or "").strip()[:6000]
    attached_title = (attached_name or "").strip()[:80]
    casual = _is_casual_greeting(text, ref_item_ids, ref_kb_ids, attached_clean, has_image)

    # 1. 记录上下文（优先 @引用；日常寒暄不主动灌入待办清单）
    explicit_items = get_items_by_ids(ref_item_ids)
    pending_items = get_pending_items(limit=6) if (use_context and not casual) else []
    merged_items = list(explicit_items)
    seen_item_ids = {it["id"] for it in merged_items}
    for it in pending_items:
        if it["id"] not in seen_item_ids:
            merged_items.append(it)
            seen_item_ids.add(it["id"])

    # 2. 双轨 RAG 召回（优先 @显式引用文档，其次 Chroma + BM25 双轨检索）
    explicit_docs = get_documents_by_ids(ref_kb_ids)
    rag_hits = [
        {
            "doc_id": d["id"],
            "title": d["title"],
            "chunk_index": 0,
            "content": d["content"][:800],
            "snippet": d["content"][:180] + ("…" if len(d["content"]) > 180 else ""),
            "track": "手动引用",
            "kw_score": 0.0,
            "vec_score": 1.0,
            "rrf_score": 100.0,
        }
        for d in explicit_docs
    ]
    seen_doc_ids = {d["id"] for d in explicit_docs}

    if use_context and text and not casual and not has_image:
        for hit in search_dual_track(text):
            if hit["doc_id"] not in seen_doc_ids:
                rag_hits.append(hit)
                seen_doc_ids.add(hit["doc_id"])

    slip_parts = []
    if merged_items:
        slip_parts.append("【当前待跟进/引用的记录】\n" + format_context_slip(merged_items))
    if rag_hits:
        kb_lines = [f"- 《{h['title']}》(切片#{h['chunk_index'] + 1} / {h['track']})：{h['content'][:600]}" for h in rag_hits]
        slip_parts.append("【双轨 RAG 召回的知识库片段】\n" + "\n".join(kb_lines))
    if attached_clean:
        slip_parts.append(f"【本次附加文件《{attached_title or '未命名文本'}》】\n{attached_clean}")

    mem_ctx = get_session_memory_context(session_id) if use_context else {
        "summary": "",
        "recent_history": [],
        "total_turns": 0,
        "window_size": 6,
        "compressed_count": 0,
    }
    cross_ctx = get_cross_session_context(current_session_id=session_id) if (use_context and not casual) else {
        "enabled": False,
        "text": "",
        "count": 0,
    }

    if mem_ctx["summary"]:
        slip_parts.append("【本会话早期对话压缩摘要】\n" + mem_ctx["summary"])
    if cross_ctx["enabled"] and cross_ctx["text"]:
        slip_parts.append("【跨会话长期记忆】\n" + cross_ctx["text"])

    slip = "\n\n".join(slip_parts) if slip_parts else "（未附带本地记录或知识库，仅发送当前问题）"

    memory_meta = {
        "window_size": mem_ctx["window_size"],
        "compressed_count": mem_ctx["compressed_count"],
        "has_summary": bool(mem_ctx["summary"]),
        "cross_session_enabled": cross_ctx["enabled"],
        "cross_memory_count": cross_ctx["count"],
    }

    public_hits = [
        {
            "doc_id": h["doc_id"],
            "title": h["title"],
            "chunk_index": h["chunk_index"],
            "track": h["track"],
            "vec_score": h["vec_score"],
            "kw_score": h["kw_score"],
            "snippet": h["snippet"],
        }
        for h in rag_hits
    ]

    if is_demo_mode():
        reply = _demo_assist_reply(
            text, merged_items, rag_hits, use_context, attached_title, attached_clean, has_image
        )
        followups = _demo_followups(text, reply, has_image, attached_title)
        actions = _combine_actions(text, reply, has_image, attached_title, followups)
        return {
            "reply": reply,
            "demo": True,
            "vision_used": has_image,
            "kb_hits": public_hits,
            "context_count": len(merged_items),
            "context_slip": slip,
            "memory_meta": memory_meta,
            "actions": actions,
        }

    system = SYSTEM_BASE
    if slip_parts:
        system += "\n\n以下是本次对话可参考的本地上下文小纸条：\n" + slip
    history = mem_ctx["recent_history"] if use_context else None
    try:
        answer = ask_deepseek(system, text, history=history, image_data_url=image_data_url if has_image else None)
    except VisionUnsupportedError as exc:
        return {
            "reply": str(exc),
            "demo": False,
            "vision_used": False,
            "kb_hits": public_hits,
            "context_count": len(merged_items),
            "context_slip": slip,
            "memory_meta": memory_meta,
            "actions": [],
        }

    clean_answer, saved_items = _extract_and_save_items(answer)
    followups = _generate_followups_with_llm(text, clean_answer) or _demo_followups(text, clean_answer, has_image, attached_title)
    actions = _combine_actions(text, clean_answer, has_image, attached_title, followups, already_saved=bool(saved_items))
    return {
        "reply": clean_answer,
        "demo": False,
        "vision_used": has_image,
        "kb_hits": public_hits,
        "saved_items": saved_items,
        "context_count": len(merged_items),
        "context_slip": slip,
        "memory_meta": memory_meta,
        "actions": actions,
    }


def assist_reply_stream(
    text,
    use_context=True,
    ref_item_ids=None,
    ref_kb_ids=None,
    attached_text="",
    attached_name="",
    image_data_url=None,
    session_id=None,
):
    """SSE 流式对话生成器：依次产出 meta / delta / final 事件。"""
    has_image = bool(image_data_url and isinstance(image_data_url, str) and image_data_url.startswith("data:image/"))
    attached_clean = (attached_text or "").strip()[:4000]
    attached_title = (attached_name or "").strip()[:80]
    casual = _is_casual_greeting(text, ref_item_ids, ref_kb_ids, attached_clean, has_image)

    explicit_items = get_items_by_ids(ref_item_ids)
    pending_items = get_pending_items(limit=6) if (use_context and not casual) else []
    merged_items = []
    seen_item_ids = set()
    for it in explicit_items + pending_items:
        if it["id"] not in seen_item_ids:
            merged_items.append(it)
            seen_item_ids.add(it["id"])

    explicit_docs = get_documents_by_ids(ref_kb_ids)
    rag_hits = [
        {
            "doc_id": d["id"],
            "title": d["title"],
            "chunk_index": 0,
            "content": d["content"][:800],
            "snippet": d["content"][:180] + ("…" if len(d["content"]) > 180 else ""),
            "track": "手动引用",
            "kw_score": 0.0,
            "vec_score": 1.0,
            "rrf_score": 100.0,
        }
        for d in explicit_docs
    ]
    seen_doc_ids = {d["id"] for d in explicit_docs}

    if use_context and text and not casual and not has_image:
        for hit in search_dual_track(text):
            if hit["doc_id"] not in seen_doc_ids:
                rag_hits.append(hit)
                seen_doc_ids.add(hit["doc_id"])

    slip_parts = []
    if merged_items:
        slip_parts.append("【当前待跟进/引用的记录】\n" + format_context_slip(merged_items))
    if rag_hits:
        kb_lines = [f"- 《{h['title']}》(切片#{h['chunk_index'] + 1} / {h['track']})：{h['content'][:600]}" for h in rag_hits]
        slip_parts.append("【双轨 RAG 召回的知识库片段】\n" + "\n".join(kb_lines))
    if attached_clean:
        slip_parts.append(f"【本次附加文件《{attached_title or '未命名文本'}》】\n{attached_clean}")

    mem_ctx = get_session_memory_context(session_id) if use_context else {
        "summary": "",
        "recent_history": [],
        "total_turns": 0,
        "window_size": 6,
        "compressed_count": 0,
    }
    cross_ctx = get_cross_session_context(current_session_id=session_id) if (use_context and not casual) else {
        "enabled": False,
        "text": "",
        "count": 0,
    }

    if mem_ctx["summary"]:
        slip_parts.append("【本会话早期对话压缩摘要】\n" + mem_ctx["summary"])
    if cross_ctx["enabled"] and cross_ctx["text"]:
        slip_parts.append("【跨会话长期记忆】\n" + cross_ctx["text"])

    memory_meta = {
        "window_size": mem_ctx["window_size"],
        "compressed_count": mem_ctx["compressed_count"],
        "has_summary": bool(mem_ctx["summary"]),
        "cross_session_enabled": cross_ctx["enabled"],
        "cross_memory_count": cross_ctx["count"],
    }

    public_hits = [
        {
            "doc_id": h["doc_id"],
            "title": h["title"],
            "chunk_index": h["chunk_index"],
            "track": h["track"],
            "vec_score": h["vec_score"],
            "kw_score": h["kw_score"],
            "snippet": h["snippet"],
        }
        for h in rag_hits
    ]

    if is_demo_mode():
        yield {"event": "meta", "data": {"kb_hits": public_hits, "memory_meta": memory_meta, "demo": True, "vision_used": has_image}}
        reply = _demo_assist_reply(
            text, merged_items, rag_hits, use_context, attached_title, attached_clean, has_image
        )
        # 演示模式平滑分段流式输出
        step = 6
        for i in range(0, len(reply), step):
            yield {"event": "delta", "data": {"text": reply[i:i + step]}}
            time.sleep(0.014)
        followups = _demo_followups(text, reply, has_image, attached_title)
        actions = _combine_actions(text, reply, has_image, attached_title, followups)
        yield {
            "event": "final",
            "data": {
                "reply": reply,
                "demo": True,
                "vision_used": has_image,
                "kb_hits": public_hits,
                "memory_meta": memory_meta,
                "actions": actions,
            },
        }
        return

    yield {"event": "meta", "data": {"kb_hits": public_hits, "memory_meta": memory_meta, "demo": False, "vision_used": has_image}}
    system = SYSTEM_BASE
    if slip_parts:
        system += "\n\n以下是本次对话可参考的本地上下文小纸条：\n" + "\n\n".join(slip_parts)
    history = mem_ctx["recent_history"] if use_context else None

    chunks = []
    in_hidden_tag = False
    pending_buf = ""
    try:
        for piece in ask_deepseek_stream(system, text, history=history, image_data_url=image_data_url if has_image else None):
            chunks.append(piece)
            if in_hidden_tag:
                continue
            pending_buf += piece
            tag_idx = pending_buf.find("<save_item")
            if tag_idx != -1:
                if tag_idx > 0:
                    yield {"event": "delta", "data": {"text": pending_buf[:tag_idx]}}
                pending_buf = ""
                in_hidden_tag = True
                continue
            # 保留末尾可能是不完整的 "<save_item" 前缀
            hold = 0
            for k in range(min(len(pending_buf), 10), 0, -1):
                if "<save_item".startswith(pending_buf[-k:]):
                    hold = k
                    break
            emit_len = len(pending_buf) - hold
            if emit_len > 0:
                yield {"event": "delta", "data": {"text": pending_buf[:emit_len]}}
                pending_buf = pending_buf[emit_len:]
        if pending_buf and not in_hidden_tag:
            yield {"event": "delta", "data": {"text": pending_buf}}
    except VisionUnsupportedError as exc:
        msg = str(exc)
        yield {"event": "delta", "data": {"text": msg}}
        yield {
            "event": "final",
            "data": {
                "reply": msg,
                "demo": False,
                "vision_used": False,
                "kb_hits": public_hits,
                "saved_items": [],
                "memory_meta": memory_meta,
                "actions": [],
            },
        }
        return

    raw_answer = "".join(chunks).strip()
    if not raw_answer:
        raise ServiceError("模型未返回有效文本，请稍后重试。")
    answer, saved_items = _extract_and_save_items(raw_answer)
    followups = _generate_followups_with_llm(text, answer) or _demo_followups(text, answer, has_image, attached_title)
    actions = _combine_actions(text, answer, has_image, attached_title, followups, already_saved=bool(saved_items))
    yield {
        "event": "final",
        "data": {
            "reply": answer,
            "demo": False,
            "vision_used": has_image,
            "kb_hits": public_hits,
            "saved_items": saved_items,
            "memory_meta": memory_meta,
            "actions": actions,
        },
    }
