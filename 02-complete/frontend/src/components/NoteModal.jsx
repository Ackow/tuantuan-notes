import React, { useEffect, useRef, useState } from "react";
import { CAT_LABELS, api } from "../lib/api.js";
import { IconSplit } from "../lib/icons.jsx";
import { Button, Modal } from "./ui.jsx";

function toLocalInputValue(dueStr) {
  const s = (dueStr || "").trim().replace(" ", "T");
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s) ? s.slice(0, 16) : "";
}

function quickDueValue(kind) {
  const now = new Date();
  const d = new Date(now);
  if (kind === "today") {
    d.setHours(18, 0, 0, 0);
    if (d <= now) d.setHours(21, 0, 0, 0);
  } else if (kind === "tomorrow") {
    d.setDate(d.getDate() + 1);
    d.setHours(10, 0, 0, 0);
  } else if (kind === "friday") {
    const diff = (5 - d.getDay() + 7) % 7 || 7;
    d.setDate(d.getDate() + diff);
    d.setHours(16, 0, 0, 0);
  }
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const DETAIL_META = {
  todo: { label: "补充说明（选填）", placeholder: "写下具体步骤、地点或注意事项…" },
  note: { label: "例句 / 出处备注（选填）", placeholder: "补充英文例句、书名页码或灵感来源…" },
  review: { label: "答案与解析（选填，列表默认折叠）", placeholder: "写下正确思路、防踩坑口诀或错因复盘…" },
};

export default function NoteModal({ open, editingItem, defaultCategory, onClose, onSaved, onToast }) {
  const [category, setCategory] = useState("todo");
  const [title, setTitle] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [priority, setPriority] = useState("normal");
  const [tags, setTags] = useState("");
  const [detail, setDetail] = useState("");
  const [splitDrafts, setSplitDrafts] = useState([]);
  const [splitting, setSplitting] = useState(false);
  const [saving, setSaving] = useState(false);
  const titleRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    setSplitDrafts([]);
    if (editingItem) {
      setCategory(editingItem.category || "todo");
      setTitle(editingItem.title || "");
      setDueAt(toLocalInputValue(editingItem.due_at));
      setPriority(editingItem.priority || "normal");
      setTags((editingItem.tags || "").replace(/,/g, " "));
      setDetail(editingItem.detail || "");
    } else {
      setCategory(defaultCategory === "all" ? "todo" : defaultCategory || "todo");
      setTitle("");
      setDueAt("");
      setPriority("normal");
      setTags("");
      setDetail("");
    }
    setTimeout(() => titleRef.current?.focus(), 20);
  }, [open, editingItem, defaultCategory]);

  if (!open) return null;

  const detailMeta = DETAIL_META[category] || DETAIL_META.todo;

  async function handleSubmit() {
    const t = title.trim();
    const d = detail.trim();
    if (!t) {
      onToast("请先输入标题");
      titleRef.current?.focus();
      return;
    }
    setSaving(true);
    const payload = {
      category,
      title: t,
      detail: d,
      due_at: dueAt ? dueAt.replace("T", " ") : "",
      priority: category === "todo" ? priority : "normal",
      tags: tags.trim(),
    };
    try {
      if (editingItem) {
        await api(`/api/items/${editingItem.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        onToast("已更新");
      } else {
        await api("/api/items", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        onToast("已存入手账");
      }
      onSaved();
      onClose();
    } catch (err) {
      onToast(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleSplit() {
    const raw = `${title}\n${detail}`.trim();
    if (!raw) {
      onToast("请先在输入框粘贴一段文字或通知");
      titleRef.current?.focus();
      return;
    }
    setSplitting(true);
    try {
      const res = await api("/api/ai/assist", {
        method: "POST",
        body: JSON.stringify({ action: "split", text: raw }),
      });
      setSplitDrafts(res.suggestions || []);
    } catch (err) {
      onToast(err.message);
    } finally {
      setSplitting(false);
    }
  }

  async function handleConfirmSplit() {
    if (!splitDrafts.length) return;
    setSaving(true);
    try {
      await api("/api/items", { method: "POST", body: JSON.stringify({ items: splitDrafts }) });
      onToast("拆条结果已全部存入");
      onSaved();
      onClose();
    } catch (err) {
      onToast(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open={open}
      title={editingItem ? "编辑记录" : "新建记录"}
      onClose={onClose}
      footerBetween
      footer={
        <>
          <div>
            {!editingItem && (
              <Button
                variant="ghost"
                disabled={splitting}
                title="把长段通知或零散文字智能拆成多条"
                onClick={handleSplit}
              >
                <IconSplit />
                <span>{splitting ? "拆条中…" : "团团拆条"}</span>
              </Button>
            )}
          </div>
          <div className="modal-foot-right">
            <Button variant="ghost" onClick={onClose}>取消</Button>
            <Button variant="primary" disabled={saving} onClick={handleSubmit}>
              {editingItem ? "保存修改" : "保存记录"}
            </Button>
          </div>
        </>
      }
    >
      <div className="field">
        <span>记录分类</span>
        <div className="cat-picker" role="radiogroup" aria-label="记录分类">
          {[
            { id: "todo", label: "待办", dot: "dot-todo" },
            { id: "note", label: "摘录", dot: "dot-note" },
            { id: "review", label: "复盘", dot: "dot-review" },
          ].map((c) => (
            <button
              key={c.id}
              type="button"
              data-pick={c.id}
              className={`cat-pill${category === c.id ? " active" : ""}`}
              onClick={() => setCategory(c.id)}
            >
              <i className={`dot ${c.dot}`} />
              {c.label}
            </button>
          ))}
        </div>
      </div>

      <label className="field" style={{ marginTop: 12 }}>
        <span>标题</span>
        <input
          ref={titleRef}
          type="text"
          placeholder="记一件要做的事、一句摘录或一道错题…"
          maxLength={120}
          autoComplete="off"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              handleSubmit();
            }
          }}
        />
      </label>

      <div className="form-two-col" style={{ marginTop: 12 }}>
        <div className="field">
          <span>{category === "todo" ? "截止时间（选填）" : "提醒 / 计划时间（选填）"}</span>
          <input
            type="datetime-local"
            value={dueAt}
            onChange={(e) => setDueAt(e.target.value)}
          />
          <div className="quick-time-row">
            <button type="button" className="quick-time-chip" onClick={() => setDueAt(quickDueValue("today"))}>
              今天
            </button>
            <button type="button" className="quick-time-chip" onClick={() => setDueAt(quickDueValue("tomorrow"))}>
              明天
            </button>
            <button type="button" className="quick-time-chip" onClick={() => setDueAt(quickDueValue("friday"))}>
              本周五
            </button>
            {dueAt && (
              <button type="button" className="quick-time-chip clear" onClick={() => setDueAt("")}>
                清除
              </button>
            )}
          </div>
        </div>

        <div className="field">
          <span>标签（选填，空格分隔）</span>
          <input
            type="text"
            placeholder="如：课程 英语 面试"
            maxLength={60}
            value={tags}
            onChange={(e) => setTags(e.target.value)}
          />
          {category === "todo" && (
            <div className="priority-row" role="radiogroup" aria-label="优先级">
              <span className="priority-label">优先级</span>
              {[
                { id: "low", label: "低" },
                { id: "normal", label: "普通" },
                { id: "high", label: "高" },
              ].map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className={`priority-chip p-${p.id}${priority === p.id ? " active" : ""}`}
                  onClick={() => setPriority(p.id)}
                >
                  {p.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      <label className="field" style={{ marginTop: 12 }}>
        <span>{detailMeta.label}</span>
        <textarea
          rows={4}
          placeholder={detailMeta.placeholder}
          maxLength={1200}
          value={detail}
          onChange={(e) => setDetail(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              handleSubmit();
            }
          }}
        />
      </label>

      {splitDrafts.length > 0 && (
        <div className="split-preview">
          <div className="split-head">
            <span>拆条预览（确认后一键存入）：</span>
            <Button variant="text" onClick={() => setSplitDrafts([])}>取消</Button>
          </div>
          <div className="split-list">
            {splitDrafts.map((it, idx) => (
              <div key={idx} className="split-row">
                <span className={`split-tag ${it.category}`}>{CAT_LABELS[it.category] || it.category}</span>
                <span>{it.title}</span>
              </div>
            ))}
          </div>
          <div className="split-foot">
            <Button variant="primary" disabled={saving} onClick={handleConfirmSplit}>全部存入</Button>
          </div>
        </div>
      )}
    </Modal>
  );
}
