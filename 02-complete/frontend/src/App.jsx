import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CAT_LABELS,
  IS_STATIC,
  api,
  cleanTextForSpeech,
  downloadTextFile,
  pickNaturalVoice,
} from "./lib/api.js";
import { Modal } from "./components/ui.jsx";
import Sidebar from "./components/Sidebar.jsx";
import NotesView from "./components/NotesView.jsx";
import NoteModal from "./components/NoteModal.jsx";
import KnowledgeView from "./components/KnowledgeView.jsx";
import StatsView from "./components/StatsView.jsx";
import SettingsView from "./components/SettingsView.jsx";
import ChatPanel from "./components/ChatPanel.jsx";

function createWelcomeMessage() {
  return {
    role: "assistant",
    welcome: true,
    text: "你好，我是团团。有什么想梳理的待办、错题或知识库资料，直接问我即可。",
  };
}

export default function App() {
  const [activeView, setActiveView] = useState("notes");
  const [activeCat, setActiveCat] = useState("all");
  const [activeStatus, setActiveStatus] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [chatWidth, setChatWidth] = useState(() => {
    const saved = Number(localStorage.getItem("tt_chat_width"));
    return Number.isFinite(saved) && saved >= 300 && saved <= 720 ? saved : 368;
  });
  const [resizingChat, setResizingChat] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [mobileChatOpen, setMobileChatOpen] = useState(false);

  const [theme, setTheme] = useState(() => localStorage.getItem("tt_theme") || "light");
  const [palette, setPalette] = useState(() => localStorage.getItem("tt_palette") || "forest");
  const [glassMode, setGlassMode] = useState(() => localStorage.getItem("tt_glass") || "standard");

  const [offline, setOffline] = useState(false);
  const [isDemo, setIsDemo] = useState(true);
  const [settings, setSettings] = useState(null);
  const [memories, setMemories] = useState([]);

  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState({ all: 0, todo: 0, note: 0, review: 0, done: 0, pending: 0 });
  const [kbDocs, setKbDocs] = useState([]);
  const [ragStatus, setRagStatus] = useState({ chroma_count: 0, doc_count: 0, chunk_count: 0 });
  const [stats, setStats] = useState(null);

  const [noteModalOpen, setNoteModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState(null);
  const [snippetModal, setSnippetModal] = useState(null);

  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([createWelcomeMessage()]);
  const [refItemIds, setRefItemIds] = useState(() => new Set());
  const [refKbIds, setRefKbIds] = useState(() => new Set());

  const [speakingKey, setSpeakingKey] = useState(null);
  const [toast, setToast] = useState("");

  const toastTimerRef = useRef(null);
  const audioRef = useRef(null);
  const audioUrlRef = useRef(null);
  const ttsAbortRef = useRef(null);
  const searchInputRef = useRef(null);
  const chatInputRef = useRef(null);

  const showToast = useCallback((msg) => {
    setToast(msg);
    clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToast(""), 2400);
  }, []);

  // 同步主题、3 套配色、液态玻璃通透度到根节点
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("tt_theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.palette = palette;
    localStorage.setItem("tt_palette", palette);
  }, [palette]);

  useEffect(() => {
    document.documentElement.dataset.glass = glassMode;
    localStorage.setItem("tt_glass", glassMode);
  }, [glassMode]);

  const loadItems = useCallback(async () => {
    if (IS_STATIC) return;
    try {
      const p = new URLSearchParams();
      if (activeCat !== "all") p.set("category", activeCat);
      if (activeStatus === "pending") p.set("is_done", "0");
      else if (activeStatus === "done") p.set("is_done", "1");
      if (searchQuery.trim()) p.set("q", searchQuery.trim());
      const data = await api(`/api/items?${p.toString()}`);
      setItems(data.items || []);
      setCounts(data.counts || { all: 0, done: 0, pending: 0, by_category: {} });
    } catch (err) {
      showToast(err.message);
    }
  }, [activeCat, activeStatus, searchQuery, showToast]);

  const loadKnowledge = useCallback(async () => {
    if (IS_STATIC) return;
    try {
      const data = await api("/api/knowledge");
      setKbDocs(data.docs || data.documents || []);
      if (data.status) setRagStatus(data.status);
    } catch (_) {}
  }, []);

  const loadSettings = useCallback(async () => {
    if (IS_STATIC) return;
    try {
      const data = await api("/api/settings");
      if (data.settings) {
        setSettings(data.settings);
        setIsDemo(Boolean(data.settings.demo_mode));
        if (data.settings.ui_glass_mode) setGlassMode(data.settings.ui_glass_mode);
        if (data.settings.ui_palette) setPalette(data.settings.ui_palette);
      }
      if (data.rag) setRagStatus(data.rag);
      if (data.memories) setMemories(data.memories);
    } catch (_) {}
  }, []);

  const loadStats = useCallback(async () => {
    if (IS_STATIC) return;
    try {
      const d = await api("/api/stats");
      setStats(d);
    } catch (err) {
      showToast(err.message);
    }
  }, [showToast]);

  const loadSessions = useCallback(async () => {
    if (IS_STATIC) return;
    try {
      const data = await api("/api/ai/sessions");
      setSessions(data.sessions || []);
    } catch (_) {}
  }, []);

  const loadChatHistory = useCallback(async (sessionId = null) => {
    if (IS_STATIC) return;
    try {
      const q = sessionId ? `?session_id=${sessionId}` : "";
      const data = await api(`/api/ai/history${q}`);
      setActiveSessionId(data.session_id || null);
      const recs = data.records || [];
      if (!recs.length) {
        setMessages([createWelcomeMessage()]);
      } else {
        const list = [createWelcomeMessage()];
        recs.forEach((r) => {
          list.push({ role: "user", text: r.question, imageUrl: r.image_data_url || "" });
          list.push({
            role: "assistant",
            text: r.reply,
            kbHits: r.kb_hits || [],
            actions: r.actions || [],
          });
        });
        setMessages(list);
      }
      loadSessions();
    } catch (_) {
      setMessages([createWelcomeMessage()]);
    }
  }, [loadSessions]);

  // 启动加载
  useEffect(() => {
    if (IS_STATIC) return;
    api("/api/health")
      .then((d) => {
        setOffline(false);
        setIsDemo(Boolean(d.demo));
        if (d.rag) setRagStatus(d.rag);
      })
      .catch(() => setOffline(true));
    loadSettings();
    loadKnowledge();
    loadChatHistory();
  }, [loadSettings, loadKnowledge, loadChatHistory]);

  // 搜索 / 分类 / 状态防抖加载
  useEffect(() => {
    const timer = setTimeout(() => {
      loadItems();
    }, searchQuery ? 160 : 0);
    return () => clearTimeout(timer);
  }, [loadItems, searchQuery]);

  // 切换视图时刷新对应数据
  useEffect(() => {
    if (activeView === "stats") loadStats();
    else if (activeView === "settings") loadSettings();
    else if (activeView === "knowledge") loadKnowledge();
  }, [activeView, loadStats, loadSettings, loadKnowledge]);

  // 全局快捷键 ⌘K / ⌘\ / ⌘J / Escape
  useEffect(() => {
    const onKeyDown = (e) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setActiveView("notes");
        setTimeout(() => {
          searchInputRef.current?.focus();
          searchInputRef.current?.select();
        }, 20);
      } else if (mod && e.key === "\\") {
        e.preventDefault();
        if (window.innerWidth <= 920) setMobileSidebarOpen((v) => !v);
        else setSidebarCollapsed((v) => !v);
      } else if (mod && e.key.toLowerCase() === "j") {
        e.preventDefault();
        if (window.innerWidth <= 920) setMobileChatOpen((v) => !v);
        else setChatCollapsed((v) => !v);
      } else if (e.key === "Escape") {
        setNoteModalOpen(false);
        setSnippetModal(null);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, []);

  const stopSpeech = useCallback(() => {
    if (ttsAbortRef.current) {
      ttsAbortRef.current.abort();
      ttsAbortRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeakingKey(null);
  }, []);

  // EdgeTTS 自然神经语音朗读（离线时自动降级浏览器朗读）
  const handleSpeak = useCallback(async (text, key, isEnglish = false, customVoice = null) => {
    if (speakingKey === key) {
      stopSpeech();
      return;
    }
    stopSpeech();
    const cleaned = cleanTextForSpeech(text);
    if (!cleaned) return;

    setSpeakingKey(key);
    if (!IS_STATIC) {
      const controller = new AbortController();
      ttsAbortRef.current = controller;
      try {
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: cleaned,
            lang: isEnglish ? "en" : "zh",
            voice: customVoice || settings?.tts_voice || undefined,
          }),
          signal: controller.signal,
        });
        if (!res.ok) throw new Error("EdgeTTS 暂不可用");
        const blob = await res.blob();
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(blob);
        audioUrlRef.current = url;
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => stopSpeech();
        audio.onerror = () => stopSpeech();
        await audio.play();
        return;
      } catch (err) {
        if (err.name === "AbortError") return;
      }
    }

    // 降级兜底：系统内置语音
    if (!("speechSynthesis" in window)) {
      stopSpeech();
      showToast("语音合成暂不可用");
      return;
    }
    const u = new SpeechSynthesisUtterance(cleaned);
    u.lang = isEnglish ? "en-US" : "zh-CN";
    u.rate = isEnglish ? 0.94 : 1.02;
    const voice = pickNaturalVoice(isEnglish);
    if (voice) u.voice = voice;
    u.onend = () => setSpeakingKey((prev) => (prev === key ? null : prev));
    u.onerror = () => setSpeakingKey((prev) => (prev === key ? null : prev));
    window.speechSynthesis.speak(u);
  }, [speakingKey, settings?.tts_voice, showToast, stopSpeech]);

  function handleChangePalette(nextPalette) {
    setPalette(nextPalette);
    if (!IS_STATIC) {
      api("/api/settings", { method: "POST", body: JSON.stringify({ ui_palette: nextPalette }) }).catch(() => {});
    }
  }

  function handleToggleTheme() {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }

  function openChat() {
    if (window.innerWidth <= 920) setMobileChatOpen(true);
    else setChatCollapsed(false);
  }

  async function handleToggleDone(item) {
    try {
      await api(`/api/items/${item.id}`, { method: "PATCH", body: JSON.stringify({ is_done: !item.is_done }) });
      loadItems();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleDeleteItem(id) {
    try {
      await api(`/api/items/${id}`, { method: "DELETE" });
      setRefItemIds((prev) => {
        const n = new Set(prev);
        n.delete(id);
        return n;
      });
      loadItems();
      showToast("已删除");
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleSendChat({ text, attachedFile, attachedImage }) {
    const tags = [];
    refItemIds.forEach((id) => {
      const it = items.find((x) => x.id === id);
      if (it) tags.push(`@${it.title.slice(0, 14)}`);
    });
    refKbIds.forEach((id) => {
      const doc = kbDocs.find((x) => x.id === id);
      if (doc) tags.push(`@知识库:${doc.title.slice(0, 12)}`);
    });
    if (attachedFile) tags.push(`文件:${attachedFile.name}`);
    if (attachedImage) tags.push(`图片:${attachedImage.name}`);

    const userMsg = {
      role: "user",
      text: text || (attachedImage ? "帮我识别并整理这张图片里的重点" : `帮我提炼《${attachedFile.name}》重点`),
      tags,
      imageUrl: attachedImage?.dataUrl || null,
    };

    const reqBody = {
      action: "chat",
      text,
      use_context: true,
      session_id: activeSessionId,
      ref_item_ids: Array.from(refItemIds),
      ref_kb_ids: Array.from(refKbIds),
      attached_name: attachedFile?.name || "",
      attached_text: attachedFile?.content || "",
      image_data_url: attachedImage?.dataUrl || null,
    };

    setRefItemIds(new Set());
    setRefKbIds(new Set());
    setMessages((prev) => [...prev, userMsg, { role: "assistant", text: "团团正在整理思路…", streaming: true }]);

    try {
      const res = await fetch("/api/ai/assist/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reqBody),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.error || `请求失败（HTTP ${res.status}）`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let streamedText = "";

      const applyEvent = (eventName, payload) => {
        if (eventName === "meta") {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last && last.role === "assistant") {
              next[next.length - 1] = {
                ...last,
                kbHits: payload.kb_hits || [],
                memoryMeta: payload.memory_meta || null,
              };
            }
            return next;
          });
        } else if (eventName === "delta") {
          streamedText += payload.text || "";
          const snap = streamedText;
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last && last.role === "assistant") {
              next[next.length - 1] = { ...last, text: snap, streaming: true };
            }
            return next;
          });
        } else if (eventName === "done") {
          if (payload.session_id) setActiveSessionId(payload.session_id);
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last && last.role === "assistant") {
              next[next.length - 1] = {
                ...last,
                text: payload.reply || streamedText,
                kbHits: payload.kb_hits || last.kbHits || [],
                actions: payload.actions || [],
                memoryMeta: payload.memory_meta || last.memoryMeta || null,
                streaming: false,
              };
            }
            return next;
          });
          loadSessions();
          if (payload.saved_items?.length > 0) {
            loadItems();
            const first = payload.saved_items[0];
            const catName = CAT_LABELS[first.category] || "记录";
            showToast(
              payload.saved_items.length === 1
                ? `已自动写入${catName}：${first.title}`
                : `已自动写入 ${payload.saved_items.length} 条记录`
            );
          }
        } else if (eventName === "error") {
          throw new Error(payload.error || "流式输出中断");
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";
        for (const frame of frames) {
          if (!frame.trim()) continue;
          let evName = "message";
          let dataStr = "";
          for (const line of frame.split("\n")) {
            if (line.startsWith("event:")) evName = line.slice(6).trim();
            else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
          }
          if (!dataStr) continue;
          let parsed = {};
          try {
            parsed = JSON.parse(dataStr);
          } catch (_) {
            continue;
          }
          applyEvent(evName, parsed);
        }
      }
    } catch (err) {
      setMessages((prev) => {
        const next = prev.slice(0, -1);
        next.push({ role: "assistant", text: `团团刚刚走神了：${err.message}`, streaming: false });
        return next;
      });
    }
  }

  async function handleAiAction(msgIdx, actIdx, act) {
    if (act.type === "save_item" && act.payload) {
      try {
        await api("/api/items", { method: "POST", body: JSON.stringify(act.payload) });
        await loadItems();
        setMessages((prev) =>
          prev.map((m, mi) =>
            mi !== msgIdx
              ? m
              : { ...m, actions: m.actions.map((a, ai) => (ai === actIdx ? { ...a, _done: true } : a)) }
          )
        );
        showToast("已一键存入左侧记录");
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    if (act.type === "save_kb" && act.payload) {
      try {
        await api("/api/knowledge", { method: "POST", body: JSON.stringify(act.payload) });
        await loadKnowledge();
        setMessages((prev) =>
          prev.map((m, mi) =>
            mi !== msgIdx
              ? m
              : { ...m, actions: m.actions.map((a, ai) => (ai === actIdx ? { ...a, _done: true } : a)) }
          )
        );
        showToast("已切片并写入 Chroma 知识库");
      } catch (err) {
        showToast(err.message);
      }
    }
  }

  async function handleExportMarkdown() {
    const res = await api("/api/items").catch(() => ({ items }));
    const list = res.items || [];
    const lines = ["# 团团笔记手账导出", ""];
    ["todo", "note", "review"].forEach((cat) => {
      const part = list.filter((i) => i.category === cat);
      if (!part.length) return;
      lines.push(`## ${CAT_LABELS[cat]}（${part.length} 条）`, "");
      part.forEach((i) => {
        lines.push(`- [${i.is_done ? "x" : " "}] **${i.title}** _(${i.created_at})_`);
        if (i.detail) lines.push(`  - ${i.detail.replace(/\n/g, "\n  - ")}`);
      });
      lines.push("");
    });
    downloadTextFile(`团团笔记_${new Date().toISOString().slice(0, 10)}.md`, lines.join("\n"), "text/markdown;charset=utf-8");
    showToast("已导出 Markdown 手账");
  }

  async function handleExportJson() {
    try {
      const data = await api("/api/export/json");
      downloadTextFile(`团团笔记_全量备份_${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(data, null, 2), "application/json");
      showToast("已导出 JSON 全量备份");
    } catch (err) {
      showToast(err.message);
    }
  }

  const handleStartResizeChat = useCallback((e) => {
    if (window.innerWidth <= 920) return;
    e.preventDefault();
    setResizingChat(true);
    let latest = chatWidth;
    const onMove = (ev) => {
      const minW = 310;
      const maxW = Math.max(minW, Math.min(700, window.innerWidth - (sidebarCollapsed ? 320 : 520)));
      latest = Math.round(Math.min(maxW, Math.max(minW, window.innerWidth - ev.clientX)));
      setChatWidth(latest);
    };
    const onUp = () => {
      setResizingChat(false);
      localStorage.setItem("tt_chat_width", String(latest));
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }, [chatWidth, sidebarCollapsed]);

  const handleResetChatWidth = useCallback(() => {
    setChatWidth(368);
    localStorage.setItem("tt_chat_width", "368");
  }, []);

  const shellClass = [
    "app-shell",
    sidebarCollapsed ? "sidebar-collapsed" : "",
    chatCollapsed ? "chat-collapsed" : "",
    resizingChat ? "resizing-chat" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <>
      <div className={shellClass} style={{ "--chat-width": `${chatWidth}px` }}>
        <Sidebar
          activeView={activeView}
          activeCat={activeCat}
          counts={counts}
          kbCount={kbDocs.length}
          theme={theme}
          mobileOpen={mobileSidebarOpen}
          onSelectView={(view, cat = null) => {
            setActiveView(view);
            if (cat) setActiveCat(cat);
            setMobileSidebarOpen(false);
          }}
          onCollapseSidebar={() => {
            if (window.innerWidth <= 920) setMobileSidebarOpen(false);
            else setSidebarCollapsed(true);
          }}
          onToggleTheme={handleToggleTheme}
          onExportMarkdown={handleExportMarkdown}
        />

        <main className="workspace" aria-label="主工作区">
          {activeView === "notes" && (
            <NotesView
              items={items}
              activeCat={activeCat}
              activeStatus={activeStatus}
              searchQuery={searchQuery}
              searchInputRef={searchInputRef}
              chatCollapsed={chatCollapsed}
              speakingKey={speakingKey}
              onExpandSidebar={() => {
                if (window.innerWidth <= 920) setMobileSidebarOpen(true);
                else setSidebarCollapsed(false);
              }}
              onOpenChat={openChat}
              onSearchChange={setSearchQuery}
              onStatusChange={setActiveStatus}
              onOpenCreateModal={() => {
                setEditingItem(null);
                setNoteModalOpen(true);
              }}
              onOpenEditModal={(item) => {
                setEditingItem(item);
                setNoteModalOpen(true);
              }}
              onToggleDone={handleToggleDone}
              onDeleteItem={handleDeleteItem}
              onAskAboutItem={(item) => {
                setRefItemIds((prev) => new Set(prev).add(item.id));
                openChat();
                setTimeout(() => chatInputRef.current?.focus(), 40);
              }}
              onSpeak={handleSpeak}
            />
          )}

          {activeView === "knowledge" && (
            <KnowledgeView
              docs={kbDocs}
              ragStatus={ragStatus}
              chatCollapsed={chatCollapsed}
              onExpandSidebar={() => {
                if (window.innerWidth <= 920) setMobileSidebarOpen(true);
                else setSidebarCollapsed(false);
              }}
              onOpenChat={openChat}
              onReloadKnowledge={loadKnowledge}
              onCiteDoc={(doc) => {
                setRefKbIds((prev) => new Set(prev).add(doc.id));
                openChat();
                setTimeout(() => chatInputRef.current?.focus(), 40);
              }}
              onToast={showToast}
            />
          )}

          {activeView === "stats" && (
            <StatsView
              stats={stats}
              chatCollapsed={chatCollapsed}
              onExpandSidebar={() => {
                if (window.innerWidth <= 920) setMobileSidebarOpen(true);
                else setSidebarCollapsed(false);
              }}
              onOpenChat={openChat}
            />
          )}

          {activeView === "settings" && (
            <SettingsView
              settings={settings}
              memories={memories}
              palette={palette}
              theme={theme}
              glassMode={glassMode}
              chatCollapsed={chatCollapsed}
              onExpandSidebar={() => {
                if (window.innerWidth <= 920) setMobileSidebarOpen(true);
                else setSidebarCollapsed(false);
              }}
              onOpenChat={openChat}
              onChangePalette={handleChangePalette}
              onChangeTheme={setTheme}
              onChangeGlassMode={setGlassMode}
              onSettingsUpdated={(s, mems, rag) => {
                if (s) {
                  setSettings(s);
                  setIsDemo(Boolean(s.demo_mode));
                }
                if (mems) setMemories(mems);
                if (rag) setRagStatus(rag);
              }}
              onRagRebuilt={loadKnowledge}
              onClearMemories={async () => {
                await api("/api/memories", { method: "DELETE" }).catch(() => {});
                setMemories([]);
                showToast("已清空跨会话长期记忆与会话摘要");
              }}
              onExportMarkdown={handleExportMarkdown}
              onExportJson={handleExportJson}
              onClearAllChat={async () => {
                stopSpeech();
                await api("/api/ai/history", { method: "DELETE" }).catch(() => {});
                setActiveSessionId(null);
                setMessages([createWelcomeMessage()]);
                loadSessions();
                showToast("已清空团团对话历史");
              }}
              onPreviewVoice={(voiceId) => handleSpeak("你好，我是你的学习搭子团团，很高兴陪你一起整理笔记。", `preview-${voiceId}`, false, voiceId)}
              onToast={showToast}
            />
          )}
        </main>

        <ChatPanel
          mobileOpen={mobileChatOpen}
          offline={offline}
          isDemo={isDemo}
          modelName={settings?.chat_model}
          resizing={resizingChat}
          onStartResize={handleStartResizeChat}
          onResetWidth={handleResetChatWidth}
          items={items}
          kbDocs={kbDocs}
          sessions={sessions}
          activeSessionId={activeSessionId}
          messages={messages}
          refItemIds={refItemIds}
          refKbIds={refKbIds}
          speakingKey={speakingKey}
          chatInputRef={chatInputRef}
          onCollapseChat={() => {
            if (window.innerWidth <= 920) setMobileChatOpen(false);
            else setChatCollapsed(true);
          }}
          onNewChat={() => {
            stopSpeech();
            setActiveSessionId(null);
            setMessages([createWelcomeMessage()]);
            chatInputRef.current?.focus();
            showToast("已开启新对话");
          }}
          onSelectSession={(sid) => {
            stopSpeech();
            loadChatHistory(sid);
          }}
          onDeleteSession={async (sid) => {
            await api(`/api/ai/sessions/${sid}`, { method: "DELETE" }).catch(() => {});
            if (activeSessionId === sid) {
              setActiveSessionId(null);
              setMessages([createWelcomeMessage()]);
            }
            loadSessions();
            showToast("已删除该对话");
          }}
          onClearCurrentChat={async () => {
            stopSpeech();
            if (activeSessionId) {
              await api(`/api/ai/sessions/${activeSessionId}`, { method: "DELETE" }).catch(() => {});
            }
            setActiveSessionId(null);
            setMessages([createWelcomeMessage()]);
            loadSessions();
            showToast("已清空当前对话");
          }}
          onToggleRefItem={(id) =>
            setRefItemIds((prev) => {
              const n = new Set(prev);
              if (n.has(id)) n.delete(id);
              else n.add(id);
              return n;
            })
          }
          onToggleRefKb={(id) =>
            setRefKbIds((prev) => {
              const n = new Set(prev);
              if (n.has(id)) n.delete(id);
              else n.add(id);
              return n;
            })
          }
          onSendChat={handleSendChat}
          onHandleAction={handleAiAction}
          onSaveAttachmentToKb={async (file) => {
            try {
              await api("/api/knowledge", {
                method: "POST",
                body: JSON.stringify({ title: file.name, content: file.content }),
              });
              await loadKnowledge();
              showToast(`已将《${file.name}》写入 Chroma 知识库`);
            } catch (err) {
              showToast(err.message);
            }
          }}
          onOpenSnippet={(h) => setSnippetModal(h)}
          onSpeak={handleSpeak}
          onToast={showToast}
        />
      </div>

      {(mobileSidebarOpen || mobileChatOpen) && (
        <div
          className="drawer-backdrop"
          onClick={() => {
            setMobileSidebarOpen(false);
            setMobileChatOpen(false);
          }}
        />
      )}

      <NoteModal
        open={noteModalOpen}
        editingItem={editingItem}
        defaultCategory={activeCat}
        onClose={() => setNoteModalOpen(false)}
        onSaved={loadItems}
        onToast={showToast}
      />

      <Modal
        open={Boolean(snippetModal)}
        size="sm"
        title={snippetModal ? `${snippetModal.title}（切片 #${(snippetModal.chunk_index || 0) + 1}）` : ""}
        subtitle={
          snippetModal
            ? `${snippetModal.track} · 向量相似度 ${snippetModal.vec_score || 0} · 关键词得分 ${snippetModal.kw_score || 0}`
            : ""
        }
        onClose={() => setSnippetModal(null)}
      >
        <div className="snippet-body">{snippetModal?.snippet}</div>
      </Modal>

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </>
  );
}
