import React, { useState } from "react";
import { CAT_LABELS, VIEW_TITLES, extractDueTag, extractEnglishText, shortTime } from "../lib/api.js";
import {
  IconCheck,
  IconChevronDown,
  IconChevronUp,
  IconClock,
  IconEdit,
  IconMsg,
  IconPlus,
  IconSearch,
  IconTrash,
  IconVolume,
} from "../lib/icons.jsx";
import { Button, ViewHeader } from "./ui.jsx";
import MarkdownText from "./MarkdownText.jsx";

export default function NotesView({
  items,
  activeCat,
  activeStatus,
  searchQuery,
  searchInputRef,
  chatCollapsed,
  speakingKey,
  onExpandSidebar,
  onOpenChat,
  onSearchChange,
  onStatusChange,
  onOpenCreateModal,
  onOpenEditModal,
  onToggleDone,
  onDeleteItem,
  onAskAboutItem,
  onSpeak,
}) {
  const [expandedReviews, setExpandedReviews] = useState(() => new Set());
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const reviewItems = items.filter((i) => i.category === "review");
  const allReviewsOpen = reviewItems.length > 0 && reviewItems.every((i) => expandedReviews.has(i.id));

  function toggleReview(id) {
    setExpandedReviews((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAllReviews() {
    setExpandedReviews((prev) => {
      const next = new Set(prev);
      if (allReviewsOpen) reviewItems.forEach((i) => next.delete(i.id));
      else reviewItems.forEach((i) => next.add(i.id));
      return next;
    });
  }

  return (
    <div className="workspace-inner view-pane">
      <ViewHeader
        title={VIEW_TITLES[activeCat] || "全部记录"}
        chatCollapsed={chatCollapsed}
        onExpandSidebar={onExpandSidebar}
        onOpenChat={onOpenChat}
        actions={
          <>
            <label className="search-box">
              <IconSearch />
              <input
                ref={searchInputRef}
                type="search"
                placeholder="搜索记录…"
                autoComplete="off"
                value={searchQuery}
                onChange={(e) => onSearchChange(e.target.value)}
              />
              <kbd className="kbd-hint">⌘K</kbd>
            </label>
            <Button variant="primary" onClick={onOpenCreateModal}>
              <IconPlus />
              <span>新建记录</span>
            </Button>
          </>
        }
      />

      <div className="filter-bar-wrap">
        <div className="filter-bar">
          <div className="status-tabs" role="tablist">
            {[
              { id: "all", label: "全部" },
              { id: "pending", label: "进行中" },
              { id: "done", label: "已完成" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={`status-tab${activeStatus === tab.id ? " active" : ""}`}
                onClick={() => onStatusChange(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <div className="filter-right">
            {reviewItems.length > 0 && (
              <button className="filter-action-pill" type="button" onClick={toggleAllReviews}>
                {allReviewsOpen ? "收起全部解析" : "展开全部解析"}
              </button>
            )}
            <span className="filter-count-pill tabular">共 {items.length} 条</span>
          </div>
        </div>
      </div>

      <div className="ws-scroll">

      <section className="cards-list" aria-live="polite">
        {items.length === 0 ? (
          <div className="empty-state">
            <img src="/static/img/mascot_round.jpg" alt="团团" className="empty-mascot" draggable={false} />
            <p>{searchQuery ? "没有搜到匹配的记录，换个关键词试试？" : "这里还空着，点右上角「新建记录」记下第一条吧"}</p>
          </div>
        ) : (
          items.map((item) => {
            const rawDue = (item.due_at || "").trim();
            const due = !item.is_done
              ? (rawDue ? shortTime(rawDue) : (item.category === "todo" ? extractDueTag(item.title) : ""))
              : "";
            const isOverdue = Boolean(
              rawDue && !item.is_done && new Date(rawDue.replace(" ", "T")).getTime() < Date.now()
            );
            const itemTags = (item.tags || "").split(",").map((t) => t.trim()).filter(Boolean).slice(0, 3);
            const enText = item.category === "note" ? extractEnglishText(item) : "";
            const isOpen = expandedReviews.has(item.id);
            const isSpeaking = speakingKey === `item-${item.id}`;
            const isConfirming = confirmDeleteId === item.id;

            return (
              <article key={item.id} className={`note-card cat-${item.category}${item.is_done ? " is-done" : ""}`}>
                <div className="card-main">
                  <div className={`card-left${item.category === "note" ? " note-accent" : ""}`}>
                    {item.category === "todo" && (
                      <button
                        type="button"
                        className={`todo-check${item.is_done ? " checked" : ""}`}
                        aria-label="切换完成状态"
                        onClick={() => onToggleDone(item)}
                      >
                        {item.is_done ? <IconCheck size={12} /> : null}
                      </button>
                    )}

                    {item.category === "review" && <span className="dot dot-review review-dot" />}

                    <div className="card-body">
                      <div className="card-title">{item.title}</div>
                      {item.category !== "review" && item.detail && (
                        <div className={`card-detail${item.category === "note" && enText ? " is-quote" : ""}`}>
                          <MarkdownText text={item.detail} />
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="card-right-action">
                    {item.category === "todo" && item.priority === "high" && !item.is_done && (
                      <span className="priority-badge high">高优先</span>
                    )}

                    {due && (
                      <span className={`deadline-pill${isOverdue ? " overdue" : ""}`}>
                        <IconClock />
                        <span>{due}</span>
                      </span>
                    )}

                    {enText && (
                      <button
                        type="button"
                        className={`action-pill${isSpeaking ? " active" : ""}`}
                        title={isSpeaking ? "停止朗读" : "朗读英文"}
                        aria-label={isSpeaking ? "停止朗读" : "朗读英文"}
                        onClick={() => onSpeak(enText, `item-${item.id}`, true)}
                      >
                        <IconVolume size={14} />
                      </button>
                    )}

                    {item.category === "review" && item.detail && (
                      <button
                        type="button"
                        className="action-pill link-like"
                        onClick={() => toggleReview(item.id)}
                      >
                        <span>{isOpen ? "收起解析" : "看解析"}</span>
                        {isOpen ? <IconChevronUp /> : <IconChevronDown />}
                      </button>
                    )}
                  </div>
                </div>

                {item.category === "review" && item.detail && isOpen && (
                  <div className="review-tray">
                    <MarkdownText text={item.detail} />
                    <div className="review-tray-foot">
                      <button
                        type="button"
                        className="master-btn"
                        onClick={() => onToggleDone(item)}
                      >
                        <IconCheck size={12} />
                        <span>{item.is_done ? "已掌握（点此重学）" : "已掌握"}</span>
                      </button>
                    </div>
                  </div>
                )}

                <div className="card-footer">
                  <div className="card-meta">
                    <span className={`meta-cat ${item.category}`}>{CAT_LABELS[item.category] || item.category}</span>
                    <span>·</span>
                    <span className="tabular">{shortTime(item.created_at)}</span>
                    {itemTags.map((tag) => (
                      <span key={tag} className="item-tag-pill">#{tag}</span>
                    ))}
                    {item.is_done ? (
                      <span className="done-badge">{item.category === "todo" ? "已完成" : "已归档"}</span>
                    ) : null}
                  </div>

                  <div className={`card-hover-ops${isConfirming ? " confirming" : ""}`}>
                    <button type="button" className="op-btn" onClick={() => onAskAboutItem(item)}>
                      <IconMsg />
                      <span>问团团</span>
                    </button>
                    <button
                      type="button"
                      className="op-btn"
                      onClick={() => {
                        setConfirmDeleteId(null);
                        onOpenEditModal(item);
                      }}
                    >
                      <IconEdit />
                      <span>编辑</span>
                    </button>
                    <button
                      type="button"
                      className={`op-btn${isConfirming ? " danger" : ""}`}
                      onClick={() => {
                        if (isConfirming) {
                          setConfirmDeleteId(null);
                          onDeleteItem(item.id);
                        } else {
                          setConfirmDeleteId(item.id);
                        }
                      }}
                    >
                      <IconTrash />
                      <span>{isConfirming ? "确认删除" : "删除"}</span>
                    </button>
                  </div>
                </div>
              </article>
            );
          })
        )}
      </section>
      </div>
    </div>
  );
}
