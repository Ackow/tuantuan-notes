import React, { useEffect, useState } from "react";
import { PALETTES, api } from "../lib/api.js";
import { IconVolume } from "../lib/icons.jsx";
import { Button, ViewHeader } from "./ui.jsx";

const LLM_PROVIDERS = [
  {
    id: "deepseek",
    name: "DeepSeek（深度求索）",
    baseUrl: "https://api.deepseek.com",
    defaultModel: "deepseek-chat",
    models: ["deepseek-chat", "deepseek-reasoner"],
  },
  {
    id: "qwen",
    name: "通义千问（阿里云百炼）",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    defaultModel: "qwen-plus",
    models: ["qwen-plus", "qwen-turbo", "qwen-max", "qwen-vl-plus"],
  },
  {
    id: "siliconflow",
    name: "硅基流动（SiliconFlow）",
    baseUrl: "https://api.siliconflow.cn/v1",
    defaultModel: "deepseek-ai/DeepSeek-V3",
    models: ["deepseek-ai/DeepSeek-V3", "deepseek-ai/DeepSeek-R1", "Qwen/Qwen2.5-72B-Instruct"],
  },
  {
    id: "zhipu",
    name: "智谱 AI（BigModel）",
    baseUrl: "https://open.bigmodel.cn/api/paas/v4",
    defaultModel: "glm-4-flash",
    models: ["glm-4-flash", "glm-4-plus", "glm-4v-flash"],
  },
  {
    id: "moonshot",
    name: "Kimi（月之暗面）",
    baseUrl: "https://api.moonshot.cn/v1",
    defaultModel: "moonshot-v1-8k",
    models: ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
  },
  {
    id: "doubao",
    name: "豆包（火山方舟）",
    baseUrl: "https://ark.cn-beijing.volces.com/api/v3",
    defaultModel: "doubao-1-5-pro-32k-250115",
    models: ["doubao-1-5-pro-32k-250115", "doubao-1-5-lite-32k-250115"],
  },
  {
    id: "minimax",
    name: "MiniMax（海螺）",
    baseUrl: "https://api.minimax.chat/v1",
    defaultModel: "MiniMax-Text-01",
    models: ["MiniMax-Text-01", "abab6.5s-chat"],
  },
  {
    id: "custom",
    name: "自定义（OpenAI 兼容）",
    baseUrl: "",
    defaultModel: "",
    models: [],
  },
];

const SILICONFLOW_EMB_URL = "https://api.siliconflow.cn/v1/embeddings";
const SILICONFLOW_FREE_EMB_MODELS = [
  "BAAI/bge-m3",
  "BAAI/bge-large-zh-v1.5",
  "netease-youdao/bce-embedding-base_v1",
];

const TTS_VOICES = [
  { id: "zh-CN-XiaoxiaoNeural", label: "晓晓（温暖自然女声）" },
  { id: "zh-CN-YunxiNeural", label: "云希（阳光清朗男声）" },
  { id: "zh-CN-XiaoyiNeural", label: "晓伊（活泼轻快女声）" },
  { id: "zh-CN-YunjianNeural", label: "云健（沉稳播音男声）" },
  { id: "zh-CN-YunyangNeural", label: "云扬（专业解说男声）" },
];

function detectLlmProvider(url) {
  const clean = (url || "").trim().replace(/\/+$/, "");
  if (!clean) return "deepseek";
  const found = LLM_PROVIDERS.find((p) => p.baseUrl && clean === p.baseUrl);
  return found ? found.id : "custom";
}

export default function SettingsView({
  settings,
  palette,
  theme,
  glassMode,
  chatCollapsed,
  onExpandSidebar,
  onOpenChat,
  onChangePalette,
  onChangeTheme,
  onChangeGlassMode,
  onSettingsUpdated,
  onRagRebuilt,
  onExportMarkdown,
  onExportJson,
  onClearAllChat,
  onPreviewVoice,
  onToast,
}) {
  // 对话大模型状态
  const [llmProvider, setLlmProvider] = useState("deepseek");
  const [baseUrl, setBaseUrl] = useState("https://api.deepseek.com");
  const [apiKey, setApiKey] = useState("");
  const [chatModel, setChatModel] = useState("deepseek-chat");
  const [chatModels, setChatModels] = useState(LLM_PROVIDERS[0].models);
  const [customChatModel, setCustomChatModel] = useState(false);
  const [fetchingChatModels, setFetchingChatModels] = useState(false);

  // 知识库向量嵌入状态（固定硅基流动免费嵌入通道）
  const [embKey, setEmbKey] = useState("");
  const [embModel, setEmbModel] = useState("BAAI/bge-m3");
  const [embModels, setEmbModels] = useState(SILICONFLOW_FREE_EMB_MODELS);
  const [fetchingEmbModels, setFetchingEmbModels] = useState(false);

  const [ttsVoice, setTtsVoice] = useState("zh-CN-XiaoxiaoNeural");
  const [testing, setTesting] = useState(false);
  const [testingEmb, setTestingEmb] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!settings) return;
    const savedBase = settings.api_base_url || "https://api.deepseek.com";
    const lp = detectLlmProvider(savedBase);
    const lpObj = LLM_PROVIDERS.find((p) => p.id === lp) || LLM_PROVIDERS[0];
    const savedModel = settings.chat_model || lpObj.defaultModel || "deepseek-chat";
    setLlmProvider(lp);
    setBaseUrl(savedBase);
    setApiKey("");
    setChatModel(savedModel);
    const mergedChat = lpObj.models.includes(savedModel) || !savedModel
      ? lpObj.models
      : [savedModel, ...lpObj.models];
    setChatModels(mergedChat);
    setCustomChatModel(lp === "custom" && mergedChat.length === 0);

    const savedEmbModel = settings.embedding_model || "BAAI/bge-m3";
    setEmbKey("");
    setEmbModel(savedEmbModel);
    const mergedEmb = SILICONFLOW_FREE_EMB_MODELS.includes(savedEmbModel)
      ? SILICONFLOW_FREE_EMB_MODELS
      : [savedEmbModel, ...SILICONFLOW_FREE_EMB_MODELS];
    setEmbModels(mergedEmb);

    setTtsVoice(settings.tts_voice || "zh-CN-XiaoxiaoNeural");
  }, [settings]);

  function handleSelectLlmProvider(id) {
    setLlmProvider(id);
    const p = LLM_PROVIDERS.find((x) => x.id === id);
    if (!p) return;
    if (p.baseUrl) setBaseUrl(p.baseUrl);
    setChatModels(p.models);
    if (p.defaultModel) setChatModel(p.defaultModel);
    setCustomChatModel(id === "custom");
  }

  async function handleFetchModels(kind) {
    const isEmb = kind === "embedding";
    if (isEmb) setFetchingEmbModels(true);
    else setFetchingChatModels(true);
    try {
      const res = await api("/api/settings/models", {
        method: "POST",
        body: JSON.stringify({
          kind,
          api_base_url: isEmb ? SILICONFLOW_EMB_URL : baseUrl.trim(),
          api_key: isEmb ? embKey.trim() : apiKey.trim(),
        }),
      });
      const list = res.models || [];
      if (isEmb) {
        setEmbModels(list);
        if (list.length && !list.includes(embModel)) setEmbModel(list[0]);
      } else {
        setChatModels(list);
        setCustomChatModel(false);
        if (list.length && !list.includes(chatModel)) setChatModel(list[0]);
      }
      onToast(`已获取 ${list.length} 个可用模型`);
    } catch (err) {
      onToast(err.message);
    } finally {
      if (isEmb) setFetchingEmbModels(false);
      else setFetchingChatModels(false);
    }
  }

  async function handleSave(extra = {}) {
    setSaving(true);
    try {
      const prevEmbModel = settings?.embedding_model || "BAAI/bge-m3";
      const hadEmbKey = Boolean(settings?.has_embedding_key);
      const effectiveEmbKey = embKey.trim();
      const payload = {
        api_base_url: baseUrl.trim(),
        chat_model: chatModel.trim(),
        embedding_provider: "openai_compat",
        embedding_api_url: SILICONFLOW_EMB_URL,
        embedding_model: embModel.trim(),
        tts_voice: ttsVoice,
        ui_glass_mode: glassMode,
        ui_palette: palette,
        ...extra,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      if (effectiveEmbKey) payload.embedding_api_key = effectiveEmbKey;
      const res = await api("/api/settings", { method: "POST", body: JSON.stringify(payload) });
      setApiKey("");
      setEmbKey("");
      onSettingsUpdated(res.settings, res.memories, res.rag);

      const embChanged =
        (res.settings?.embedding_model || "BAAI/bge-m3") !== prevEmbModel ||
        Boolean(payload.embedding_api_key) ||
        hadEmbKey !== Boolean(res.settings?.has_embedding_key);

      if (embChanged && res.settings?.has_embedding_config) {
        await api("/api/knowledge/rebuild", { method: "POST" });
        await onRagRebuilt?.();
        onToast("设置已保存，并已重建知识库向量索引");
      } else if (extra.clear_api_key) {
        onToast("已清除对话密钥，切换为本地演示模式");
      } else if (extra.clear_embedding_key) {
        onToast("已清除向量嵌入密钥");
      } else {
        onToast("设置已保存并立即生效");
      }
    } catch (err) {
      onToast(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleTestConnection() {
    setTesting(true);
    try {
      const res = await api("/api/settings/test", {
        method: "POST",
        body: JSON.stringify({
          api_base_url: baseUrl.trim(),
          api_key: apiKey.trim(),
          chat_model: chatModel.trim(),
        }),
      });
      onToast(res.message || "连接成功");
    } catch (err) {
      onToast(err.message);
    } finally {
      setTesting(false);
    }
  }

  async function handleTestEmbedding() {
    setTestingEmb(true);
    try {
      const res = await api("/api/settings/test-embedding", {
        method: "POST",
        body: JSON.stringify({
          embedding_api_url: SILICONFLOW_EMB_URL,
          embedding_api_key: embKey.trim(),
          embedding_model: embModel.trim(),
        }),
      });
      onToast(res.message || "嵌入服务可用");
    } catch (err) {
      onToast(err.message);
    } finally {
      setTestingEmb(false);
    }
  }

  async function handleRebuildIndex() {
    setRebuilding(true);
    try {
      const res = await api("/api/knowledge/rebuild", { method: "POST" });
      await onRagRebuilt?.();
      onToast(`索引已重建：${res.doc_count} 篇文档 · ${res.chunk_count} 条向量`);
    } catch (err) {
      onToast(err.message);
    } finally {
      setRebuilding(false);
    }
  }

  return (
    <div className="workspace-inner view-pane">
      <ViewHeader
        title="系统设置"
        chatCollapsed={chatCollapsed}
        onExpandSidebar={onExpandSidebar}
        onOpenChat={onOpenChat}
        actions={
          <Button variant="primary" disabled={saving} onClick={() => handleSave()}>
            {saving ? "保存中…" : "保存设置"}
          </Button>
        }
      />

      <div className="ws-scroll">
        {/* 分组 1：对话大模型配置 */}
        <section className="glass-card settings-section">
          <div className="settings-sec-head">
            <div className="card-section-title">模型配置</div>
            <div className="settings-btn-row">
              {settings?.has_api_key && (
                <Button variant="ghost" onClick={() => handleSave({ clear_api_key: true })}>
                  清除密钥
                </Button>
              )}
              <Button variant="ghost" disabled={testing} onClick={handleTestConnection}>
                {testing ? "测试中…" : "测试连接"}
              </Button>
            </div>
          </div>

          <div className="setting-grid">
            <label className="field">
              <span>模型服务商</span>
              <select value={llmProvider} onChange={(e) => handleSelectLlmProvider(e.target.value)}>
                {LLM_PROVIDERS.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>API Key（留空即本地演示模式）</span>
              <input
                type="password"
                placeholder={settings?.has_api_key ? `已配置 (${settings.api_key_masked})` : "sk-..."}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
            </label>
            {llmProvider === "custom" && (
              <label className="field">
                <span>API Base URL</span>
                <input
                  type="text"
                  placeholder="https://api.example.com/v1"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                />
              </label>
            )}
          </div>

          <div className="field">
            <span>选择模型</span>
            <div className="voice-select-row">
              {customChatModel || chatModels.length === 0 ? (
                <input
                  type="text"
                  placeholder="输入模型名称（如 deepseek-chat）"
                  value={chatModel}
                  onChange={(e) => setChatModel(e.target.value)}
                />
              ) : (
                <select
                  value={chatModels.includes(chatModel) ? chatModel : "__custom__"}
                  onChange={(e) => {
                    if (e.target.value === "__custom__") setCustomChatModel(true);
                    else setChatModel(e.target.value);
                  }}
                >
                  {chatModels.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                  <option value="__custom__">手动输入模型名…</option>
                </select>
              )}
              <Button
                variant="ghost"
                disabled={fetchingChatModels}
                onClick={() => handleFetchModels("chat")}
              >
                {fetchingChatModels ? "获取中…" : "获取模型"}
              </Button>
            </div>
          </div>
        </section>

        {/* 分组 2：知识库向量嵌入（硅基流动免费模型） */}
        <section className="glass-card settings-section">
          <div className="settings-sec-head">
            <div className="card-section-title">知识库向量嵌入（硅基流动）</div>
            <div className="settings-btn-row">
              {settings?.has_embedding_key && (
                <Button variant="ghost" onClick={() => handleSave({ clear_embedding_key: true })}>
                  清除密钥
                </Button>
              )}
              <Button variant="ghost" disabled={testingEmb} onClick={handleTestEmbedding}>
                {testingEmb ? "测试中…" : "测试嵌入"}
              </Button>
              <Button variant="ghost" disabled={rebuilding} onClick={handleRebuildIndex}>
                {rebuilding ? "重建中…" : "重建索引"}
              </Button>
            </div>
          </div>

          <div className="setting-grid">
            <label className="field">
              <span>硅基流动 API Key（未配则仅关键词检索）</span>
              <input
                type="password"
                placeholder={settings?.has_embedding_key ? `已配置 (${settings.embedding_key_masked})` : "sk-..."}
                value={embKey}
                onChange={(e) => setEmbKey(e.target.value)}
              />
            </label>
            <div className="field">
              <span>免费嵌入模型</span>
              <div className="voice-select-row">
                <select value={embModel} onChange={(e) => setEmbModel(e.target.value)}>
                  {embModels.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
                <Button
                  variant="ghost"
                  disabled={fetchingEmbModels}
                  onClick={() => handleFetchModels("embedding")}
                >
                  {fetchingEmbModels ? "获取中…" : "获取模型"}
                </Button>
              </div>
            </div>
          </div>
        </section>

        {/* 分组 3：外观与配色 */}
        <section className="glass-card settings-section">
          <div className="card-section-title">外观与配色</div>

          <div className="field">
            <span>主题配色</span>
            <div className="palette-picker-grid">
              {PALETTES.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className={`palette-card-btn${palette === p.id ? " active" : ""}`}
                  onClick={() => onChangePalette(p.id)}
                >
                  <span className="palette-swatch-mini" style={{ backgroundColor: p.swatch }} />
                  <span>{p.name}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="setting-grid">
            <label className="field">
              <span>显示模式</span>
              <select value={theme} onChange={(e) => onChangeTheme(e.target.value)}>
                <option value="light">浅色模式</option>
                <option value="dark">深色模式</option>
              </select>
            </label>
            <label className="field">
              <span>界面材质</span>
              <select
                value={glassMode === "solid" ? "solid" : "standard"}
                onChange={(e) => onChangeGlassMode(e.target.value)}
              >
                <option value="standard">液态玻璃</option>
                <option value="solid">纯净实底</option>
              </select>
            </label>
          </div>

          <div className="field">
            <span>朗读音色</span>
            <div className="voice-select-row">
              <select value={ttsVoice} onChange={(e) => setTtsVoice(e.target.value)}>
                {TTS_VOICES.map((v) => (
                  <option key={v.id} value={v.id}>{v.label}</option>
                ))}
              </select>
              <Button variant="ghost" onClick={() => onPreviewVoice(ttsVoice)}>
                <IconVolume size={14} />
                <span>试听</span>
              </Button>
            </div>
          </div>
        </section>

        {/* 分组 4：本地数据与备份 */}
        <section className="glass-card settings-section">
          <div className="card-section-title">本地数据与备份</div>
          <div className="settings-btn-row">
            <Button variant="ghost" onClick={onExportMarkdown}>
              导出 Markdown 手账
            </Button>
            <Button variant="ghost" onClick={onExportJson}>
              导出 JSON 全量备份
            </Button>
            <Button variant="danger" onClick={onClearAllChat}>
              清空团团对话历史
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
}
