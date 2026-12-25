import React, { useEffect, useRef, useState } from "react";
import { CAT_LABELS, api, compressImageFile, shortTime } from "../lib/api.js";
import {
  IconChatCollapse,
  IconCheck,
  IconClose,
  IconCopy,
  IconHistory,
  IconMic,
  IconNewChat,
  IconPaperclip,
  IconPlus,
  IconSend,
  IconTrash,
  IconVolume,
} from "../lib/icons.jsx";
import { Button } from "./ui.jsx";
import MarkdownText from "./MarkdownText.jsx";

const MAX_ATTACH_BYTES = 2 * 1024 * 1024;
const TEXT_EXTS = [".txt", ".md", ".markdown", ".csv", ".json", ".log"];
const IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".webp", ".gif"];

export default function ChatPanel({
  mobileOpen,
  offline,
  isDemo,
  modelName,
  resizing,
  onStartResize,
  onResetWidth,
  items,
  kbDocs,
  sessions,
  activeSessionId,
  messages,
  refItemIds,
  refKbIds,
  speakingKey,
  chatInputRef,
  onCollapseChat,
  onNewChat,
  onSelectSession,
  onDeleteSession,
  onClearCurrentChat,
  onToggleRefItem,
  onToggleRefKb,
  onSendChat,
  onHandleAction,
  onSaveAttachmentToKb,
  onOpenSnippet,
  onSpeak,
  onToast,
}) {
  const [inputText, setInputText] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [refOpen, setRefOpen] = useState(false);
  const [attachedFile, setAttachedFile] = useState(null);
  const [attachedImage, setAttachedImage] = useState(null);
  const [copiedId, setCopiedId] = useState(null);
  const [isRecording, setIsRecording] = useState(false);
  const [sending, setSending] = useState(false);

  const msgEndRef = useRef(null);
  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    msgEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  function handleCopy(text, key) {
    const clean = String(text || "").trim();
    if (!clean) return;
    const done = () => {
      setCopiedId(key);
      onToast("已复制到剪贴板");
      setTimeout(() => setCopiedId((prev) => (prev === key ? null : prev)), 1600);
    };
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(clean).then(done).catch(() => {});
    }
  }

  function toggleVoice() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      onToast("当前环境暂不支持语音转文字");
      return;
    }
    if (isRecording && recognitionRef.current) {
      recognitionRef.current.stop();
      return;
    }
    const rec = new SpeechRec();
    rec.lang = "zh-CN";
    rec.interimResults = false;
    rec.onstart = () => setIsRecording(true);
    rec.onend = () => {
      setIsRecording(false);
      recognitionRef.current = null;
    };
    rec.onerror = () => {
      setIsRecording(false);
      onToast("语音识别未捕获到声音");
    };
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        setInputText((prev) => (prev ? `${prev} ${transcript}` : transcript));
        chatInputRef.current?.focus();
      }
    };
    recognitionRef.current = rec;
    rec.start();
  }

  async function handleFilePicked(file) {
    if (!file) return;
    const lower = file.name.toLowerCase();
    const isImage = file.type.startsWith("image/") || IMAGE_EXTS.some((ext) => lower.endsWith(ext));
    const isText = file.type.startsWith("text/") || TEXT_EXTS.some((ext) => lower.endsWith(ext));

    if (isImage) {
      if (file.size > 8 * 1024 * 1024) {
        onToast("图片请控制在 8MB 以内");
        return;
      }
      try {
        const dataUrl = await compressImageFile(file);
        setAttachedImage({ name: file.name, dataUrl });
        onToast(`已附加图片：${file.name}`);
      } catch (err) {
        onToast(err.message);
      }
      return;
    }
    if (isText) {
      if (file.size > MAX_ATTACH_BYTES) {
        onToast("文本文件请控制在 2MB 以内");
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        setAttachedFile({ name: file.name, content: String(reader.result || "").slice(0, 6000) });
        onToast(`已读取文件：${file.name}`);
      };
      reader.readAsText(file, "utf-8");
      return;
    }
    onToast("支持图片（png/jpg/webp）或文本文件（txt/md/csv）");
  }

  function handlePaste(e) {
    const dt = e.clipboardData;
    if (!dt) return;
    let file = null;
    if (dt.files && dt.files.length > 0) {
      file = dt.files[0];
    } else if (dt.items && dt.items.length > 0) {
      for (let i = 0; i < dt.items.length; i += 1) {
        const item = dt.items[i];
        if (item.kind === "file") {
          file = item.getAsFile();
          if (file) break;
        }
      }
    }
    if (file) {
      e.preventDefault();
      if (!file.name && file.type.startsWith("image/")) {
        const ext = file.type.split("/")[1] || "png";
        file = new File([file], `粘贴图片.${ext}`, { type: file.type });
      }
      handleFilePicked(file);
    }
  }

  function handleDrop(e) {
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    e.preventDefault();
    handleFilePicked(file);
  }

  async function submit(customPrompt = null) {
    const text = (customPrompt !== null ? customPrompt : inputText).trim();
    if (!text && !attachedImage && !attachedFile) {
      onToast("请先输入问题，或附上文件/图片");
      chatInputRef.current?.focus();
      return;
    }
    if (sending) return;

    const payloadFile = attachedFile;
    const payloadImage = attachedImage;
    if (customPrompt === null) setInputText("");
    setAttachedFile(null);
    setAttachedImage(null);
    setRefOpen(false);
    setSending(true);
    try {
      await onSendChat({
        text,
        attachedFile: payloadFile,
        attachedImage: payloadImage,
      });
    } finally {
      setSending(false);
    }
  }

  const hasAttachments = refItemIds.size > 0 || refKbIds.size > 0 || Boolean(attachedFile) || Boolean(attachedImage);

  return (
    <aside className={`chat-panel${mobileOpen ? " mobile-open" : ""}`} aria-label="团团搭子">
      <div
        className={`chat-resizer${resizing ? " dragging" : ""}`}
        title="拖拽调整宽度（双击恢复默认）"
        onMouseDown={onStartResize}
        onDoubleClick={onResetWidth}
      />
      <header className="chat-header drag-region">
        <div className="chat-brand no-drag">
          <img src="/static/img/logo_squircle.png" alt="团团搭子" className="chat-avatar" draggable={false} />
          <div>
            <div className="chat-name">团团搭子</div>
            <div className="chat-status">
              <i className={`status-dot${offline || isDemo ? " demo" : ""}`} />
              <span>{offline ? "后端未连接" : isDemo ? "本地演示模式" : `${modelName || "模型"} 已连接`}</span>
            </div>
          </div>
        </div>

        <div className="chat-controls no-drag">
          <button
            className="icon-btn"
            type="button"
            title="对话历史"
            aria-label="对话历史"
            onClick={() => {
              setHistoryOpen((v) => !v);
              setRefOpen(false);
            }}
          >
            <IconHistory />
          </button>
          <button
            className="icon-btn"
            type="button"
            title="新对话"
            aria-label="新对话"
            onClick={() => {
              setHistoryOpen(false);
              onNewChat();
            }}
          >
            <IconNewChat />
          </button>
          <button
            className="icon-btn"
            type="button"
            title="收起团团搭子 (⌘J)"
            aria-label="收起团团搭子"
            onClick={onCollapseChat}
          >
            <IconChatCollapse />
          </button>
        </div>
      </header>

      {/* 对话历史浮层 */}
      {historyOpen && (
        <div className="history-popover">
          <div className="history-pop-head">
            <span>对话历史</span>
            <button className="text-btn" type="button" onClick={() => setHistoryOpen(false)}>
              关闭
            </button>
          </div>
          <div className="history-list">
            {sessions.length === 0 ? (
              <div className="history-empty">暂无历史对话</div>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className={`history-item${s.id === activeSessionId ? " active" : ""}`}
                  onClick={() => {
                    setHistoryOpen(false);
                    onSelectSession(s.id);
                  }}
                >
                  <div className="history-item-main">
                    <div className="history-item-title">{s.title || "未命名对话"}</div>
                    <div className="history-item-meta">
                      {shortTime(s.updated_at)} · {s.message_count || 0} 轮
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon-btn"
                    title="删除对话"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteSession(s.id);
                    }}
                  >
                    <IconTrash size={13} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* 对话消息流 */}
      <div className="chat-messages">
        {messages.map((msg, idx) => {
          const msgKey = `msg-${idx}`;
          const isSpeaking = speakingKey === msgKey;

          if (msg.role === "user") {
            return (
              <div key={msgKey} className="msg-row user">
                <div className="bubble-user">
                  {msg.imageUrl && (
                    <img src={msg.imageUrl} alt="已上传图片" className="bubble-img-preview" draggable={false} />
                  )}
                  {msg.tags?.length > 0 && (
                    <div className="bubble-meta-tags">
                      {msg.tags.map((t, i) => (
                        <span key={i} className="bubble-meta-tag">{t}</span>
                      ))}
                    </div>
                  )}
                  <div>{msg.text}</div>
                </div>
              </div>
            );
          }

          return (
            <div key={msgKey} className="msg-row assistant">
              <div className="msg-sender">
                <img src="/static/img/logo_squircle.png" alt="" draggable={false} />
                <span>团团搭子</span>
              </div>

              <div className="bubble-ai">
                <MarkdownText text={msg.text} className="ai-text" />

                {msg.kbHits?.length > 0 && (
                  <div className="ai-kb-hits">
                    <span>参考来源：</span>
                    {msg.kbHits.map((h, i) => {
                      const titleText = typeof h === "string" ? h : h.title;
                      const trackText = typeof h === "string" ? "" : h.track;
                      return (
                        <button
                          key={i}
                          type="button"
                          className="kb-hit-pill"
                          onClick={() => typeof h === "object" && h.snippet && onOpenSnippet(h)}
                        >
                          <span>{titleText}</span>
                          {trackText && <em className="kb-hit-track">{trackText}</em>}
                        </button>
                      );
                    })}
                  </div>
                )}

                {msg.memoryMeta && (msg.memoryMeta.compressed_count > 0 || msg.memoryMeta.cross_memory_count > 0) && (
                  <div className="memory-tag">
                    {msg.memoryMeta.compressed_count > 0 && (
                      <span>已压缩早期 {msg.memoryMeta.compressed_count} 轮摘要</span>
                    )}
                    {msg.memoryMeta.compressed_count > 0 && msg.memoryMeta.cross_memory_count > 0 && <span>·</span>}
                    {msg.memoryMeta.cross_memory_count > 0 && (
                      <span>已载入 {msg.memoryMeta.cross_memory_count} 条跨会话记忆</span>
                    )}
                  </div>
                )}
              </div>

              {/* 气泡外正下方：纯图标复制 / 朗读（静态招呼不显示） */}
              {!msg.welcome && !msg.streaming && msg.text && msg.text !== "团团正在整理思路…" && (
                <div className="ai-msg-tools">
                  <button
                    type="button"
                    className={`ai-tool-btn${copiedId === msgKey ? " active" : ""}`}
                    title={copiedId === msgKey ? "已复制" : "复制"}
                    aria-label="复制"
                    onClick={() => handleCopy(msg.text, msgKey)}
                  >
                    {copiedId === msgKey ? <IconCheck size={14} /> : <IconCopy size={14} />}
                  </button>
                  <button
                    type="button"
                    className={`ai-tool-btn${isSpeaking ? " active" : ""}`}
                    title={isSpeaking ? "停止朗读" : "朗读"}
                    aria-label={isSpeaking ? "停止朗读" : "朗读"}
                    onClick={() => onSpeak(msg.text, msgKey, false)}
                  >
                    <IconVolume size={14} />
                  </button>
                </div>
              )}

              {/* 气泡外下方：由 LLM 动态生成的追问建议 / 入库按钮 */}
              {msg.actions?.length > 0 && (
                <div className="ai-actions">
                  {msg.actions.map((act, i) => (
                    <button
                      key={i}
                      type="button"
                      className={`ai-action-btn${act._done ? " saved" : ""}`}
                      disabled={Boolean(act._done)}
                      onClick={() => {
                        if (act.type === "prompt" && act.prompt) submit(act.prompt);
                        else onHandleAction(idx, i, act);
                      }}
                    >
                      {act._done && <IconCheck size={12} />}
                      <span>{act._done ? `已${act.label}` : act.label}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
        <div ref={msgEndRef} />
      </div>

      {/* 底部输入区（已彻底去除上方静态快捷输入栏） */}
      <div className="composer-wrap">
        {refOpen && (
          <div className="ref-popover">
            <div className="ref-pop-head">
              <span>勾选要引用的记录或知识库</span>
              <button className="text-btn" type="button" onClick={() => setRefOpen(false)}>
                完成
              </button>
            </div>
            <div className="ref-pop-body">
              <div className="ref-group-label">本地记录</div>
              {items.slice(0, 8).map((it) => (
                <label key={`item-${it.id}`} className="ref-option">
                  <input
                    type="checkbox"
                    checked={refItemIds.has(it.id)}
                    onChange={() => onToggleRefItem(it.id)}
                  />
                  <span>[{CAT_LABELS[it.category] || it.category}] {it.title}</span>
                </label>
              ))}
              {kbDocs.length > 0 && (
                <>
                  <div className="ref-group-label">个人知识库</div>
                  {kbDocs.map((doc) => (
                    <label key={`kb-${doc.id}`} className="ref-option">
                      <input
                        type="checkbox"
                        checked={refKbIds.has(doc.id)}
                        onChange={() => onToggleRefKb(doc.id)}
                      />
                      <span>《{doc.title}》</span>
                    </label>
                  ))}
                </>
              )}
            </div>
          </div>
        )}

        <div
          className="composer-box"
          onDragOver={(e) => {
            if (e.dataTransfer?.types?.includes("Files")) e.preventDefault();
          }}
          onDrop={handleDrop}
        >
          {hasAttachments && (
            <div className="attach-bar">
              {Array.from(refItemIds).map((id) => {
                const it = items.find((x) => x.id === id);
                if (!it) return null;
                return (
                  <span key={`ri-${id}`} className="attach-chip">
                    <span className="attach-chip-name">@{it.title}</span>
                    <button type="button" className="attach-chip-close" onClick={() => onToggleRefItem(id)}>
                      <IconClose size={12} />
                    </button>
                  </span>
                );
              })}
              {Array.from(refKbIds).map((id) => {
                const doc = kbDocs.find((x) => x.id === id);
                if (!doc) return null;
                return (
                  <span key={`rk-${id}`} className="attach-chip">
                    <span className="attach-chip-name">@{doc.title}</span>
                    <button type="button" className="attach-chip-close" onClick={() => onToggleRefKb(id)}>
                      <IconClose size={12} />
                    </button>
                  </span>
                );
              })}
              {attachedFile && (
                <span className="attach-chip">
                  <span className="attach-chip-name">{attachedFile.name}</span>
                  <button
                    type="button"
                    className="attach-chip-action"
                    onClick={() => onSaveAttachmentToKb(attachedFile)}
                  >
                    存知识库
                  </button>
                  <button type="button" className="attach-chip-close" onClick={() => setAttachedFile(null)}>
                    <IconClose size={12} />
                  </button>
                </span>
              )}
              {attachedImage && (
                <span className="attach-chip">
                  <img src={attachedImage.dataUrl} alt="" draggable={false} />
                  <span className="attach-chip-name">{attachedImage.name}</span>
                  <button type="button" className="attach-chip-close" onClick={() => setAttachedImage(null)}>
                    <IconClose size={12} />
                  </button>
                </span>
              )}
            </div>
          )}

          <textarea
            ref={chatInputRef}
            className="composer-input"
            rows={2}
            placeholder="让团团帮你拆步骤、助记、出题，或粘贴/拖入图片与文件…"
            maxLength={2000}
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onPaste={handlePaste}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <div className="composer-foot">
            <div className="composer-tools">
              <button
                className="tool-icon-btn"
                type="button"
                title="引用本地记录或知识库"
                onClick={() => {
                  setRefOpen((v) => !v);
                  setHistoryOpen(false);
                }}
              >
                <IconPlus size={16} />
              </button>
              <button
                className={`tool-icon-btn${isRecording ? " recording" : ""}`}
                type="button"
                title="语音转文字输入"
                onClick={toggleVoice}
              >
                <IconMic />
              </button>
              <button
                className="tool-icon-btn"
                type="button"
                title="上传文本文件或图片"
                onClick={() => fileInputRef.current?.click()}
              >
                <IconPaperclip />
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.md,.csv,.json,.log,image/png,image/jpeg,image/webp,image/gif"
                hidden
                onChange={(e) => {
                  handleFilePicked(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <span className="tool-divider" />
              <button
                className="tool-icon-btn"
                type="button"
                title="清空当前对话"
                onClick={onClearCurrentChat}
              >
                <IconTrash size={14} />
              </button>
            </div>
            <div className="composer-right">
              <span className="char-counter tabular">{inputText.length}/2000</span>
              <Button
                variant="primary"
                iconOnly
                aria-label="发送"
                disabled={sending}
                onClick={() => submit()}
              >
                <IconSend />
              </Button>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}
