import React, { useEffect, useRef, useState } from "react";
import { CAT_LABELS, api } from "../lib/api.js";
import { IconSplit } from "../lib/icons.jsx";
import { Button, Modal } from "./ui.jsx";

export default function NoteModal({ open, editingItem, defaultCategory, onClose, onSaved, onToast }) {
  const [category, setCategory] = useState("todo");
  const [title, setTitle] = useState("");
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
      setDetail(editingItem.detail || "");
    } else {
      setCategory(defaultCategory === "all" ? "todo" : defaultCategory || "todo");
      setTitle("");
      setDetail("");
    }
    setTimeout(() => titleRef.current?.focus(), 20);
  }, [open, editingItem, defaultCategory]);

  if (!open) return null;

  async function handleSubmit() {
    const t = title.trim();
    const d = detail.trim();
    if (!t) {
      onToast("请先输入标题");
      titleRef.current?.focus();
      return;
    }
    setSaving(true);
    try {
      if (editingItem) {
        await api(`/api/items/${editingItem.id}`, {
          method: "PATCH",
          body: JSON.stringify({ category, title: t, detail: d }),
        });
        onToast("已更新");
      } else {
        await api("/api/items", {
          method: "POST",
          body: JSON.stringify({ category, title: t, detail: d }),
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

      <label className="field" style={{ marginTop: 12 }}>
        <span>详情 / 答案解析（选填）</span>
        <textarea
          rows={4}
          placeholder="补充详情、英文例句或错题解析…"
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
