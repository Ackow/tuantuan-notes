"""学生起步版 AI 搭子服务：首轮默认单轮问答，课堂实验 02 时可补充 get_recent_messages(5) 开启多轮记忆。"""
import re

from services.client import DEMO, ask_deepseek, format_context_slip, get_pending_items

SYSTEM_BASE = (
    "你是个人随手记工具「团团笔记」里的学习搭子团团。"
    "请用平实简明的中文回答：拆步骤不超过 3 条；助记给 1 个短例句；考错题时先出题不直接给答案。"
)


def local_split_text(raw_text):
    """本地规则拆条（无需模型额度即可把通知长句拆成结构化条目）。"""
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
        elif any(k in seg for k in ("截止", "交", "提交", "记得", "开会", "准备", "报名", "买", "去", "完成", "待办", "整理", "取", "打卡")):
            cat = "todo"
        else:
            cat = "note"
        title = seg if len(seg) <= 34 else seg[:32] + "…"
        detail = "" if len(seg) <= 34 else seg
        results.append({"category": cat, "title": title, "detail": detail})
    return results


def split_into_items(raw_text):
    return local_split_text(raw_text), DEMO


def assist_reply(text, use_context=True):
    """生成团团回复。课堂实验 02 可在此处读取 get_recent_messages(5) 传给 history。"""
    pending = get_pending_items(limit=6) if use_context else []
    slip = format_context_slip(pending) if use_context else "（未附带本地记录）"

    if DEMO:
        if not use_context:
            ans = "【演示】未附带左侧记录：建议先做今天截止最早的一件事。"
        elif pending:
            ans = f"【演示】已参考你左侧 {len(pending)} 条未搞定记录，建议优先处理：「{pending[0]['title']}」。"
        else:
            ans = "【演示】收到啦！你左侧的记录目前都已搞定。"
        return ans, True, len(pending), slip

    system = SYSTEM_BASE
    if use_context:
        system += f"\n\n用户当前未搞定的便签记录（小纸条）：\n{slip}"
    # 课堂实验 02 提示：默认 history=None（单轮无记忆），补齐 get_recent_messages(5) 即可记住前 5 轮对话
    answer = ask_deepseek(system, text, history=None)
    return answer, False, len(pending), slip
