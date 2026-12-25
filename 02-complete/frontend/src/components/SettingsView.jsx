import React, { useEffect, useState } from "react";
import { PALETTES, api } from "../lib/api.js";
import { IconVolume } from "../lib/icons.jsx";
import { Button, ViewHeader } from "./ui.jsx";

const TTS_VOICES = [
  { id: "zh-CN-XiaoxiaoNeural", label: "晓晓（温暖自然女声）" },
  { id: "zh-CN-YunxiNeural", label: "云希（阳光清朗男声）" },
  { id: "zh-CN-XiaoyiNeural", label: "晓伊（活泼轻快女声）" },
  { id: "zh-CN-YunjianNeural", label: "云健（沉稳播音男声）" },
  { id: "zh-CN-YunyangNeural", label: "云扬（专业解说男声）" },
];

export default function SettingsView({
  settings,
  memories,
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
  onClearMemories,
  onExportMarkdown,
  onExportJson,
  onClearAllChat,
  onPreviewVoice,
  onToast,
}) {
  const [baseUrl, setBaseUrl] = useState("https://api.deepseek.com");
  const [apiKey, setApiKey] = useState("");
  const [chatModel, setChatModel] = useState("deepseek-chat");
  const [ttsVoice, setTtsVoice] = useState("zh-CN-XiaoxiaoNeural");
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!settings) return;
    setBaseUrl(settings.api_base_url || "https://api.deepseek.com");
    setApiKey("");
    setChatModel(settings.chat_model || "deepseek-chat");
    setTtsVoice(settings.tts_voice || "zh-CN-XiaoxiaoNeural");
  }, [settings]);

  async function handleSave(extra = {}) {
    setSaving(true);
    try {
      const payload = {
        api_base_url: baseUrl.trim(),
        chat_model: chatModel.trim(),
        tts_voice: ttsVoice,
        ui_glass_mode: glassMode,
        ui_palette: palette,
        ...extra,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const res = await api("/api/settings", { method: "POST", body: JSON.stringify(payload) });
      setApiKey("");
      onSettingsUpdated(res.settings, res.memories);
      onToast(extra.clear_api_key ? "已清除密钥，切换为本地演示模式" : "设置已保存并立即生效");
    } catch (err) {
      onToast(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleTestConnection() {
    setTesting(true);
    try {
      const res = await api("/api/settings/test", { method: "POST" });
      onToast(res.message || "连接成功");
    } catch (err) {
      onToast(err.message);
    } finally {
      setTesting(false);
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
      {/* 分组 1：统一模型入口 */}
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
            <span>API Base URL</span>
            <input
              type="text"
              placeholder="https://api.deepseek.com"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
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
          <label className="field">
            <span>模型名称</span>
            <input
              type="text"
              placeholder="deepseek-chat"
              value={chatModel}
              onChange={(e) => setChatModel(e.target.value)}
            />
          </label>
        </div>
      </section>

      {/* 分组 2：外观与 3 套配色方案 */}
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
            <button
              className="ghost-btn"
              type="button"
              onClick={() => onPreviewVoice(ttsVoice)}
            >
              <IconVolume size={14} />
              <span>试听</span>
            </button>
          </div>
        </div>
      </section>

      {/* 分组 4：本地数据与备份 */}
      <section className="glass-card settings-section">
        <div className="card-section-title">本地数据与备份</div>
        <div className="settings-btn-row">
          <button className="ghost-btn" type="button" onClick={onExportMarkdown}>
            导出 Markdown 手账
          </button>
          <button className="ghost-btn" type="button" onClick={onExportJson}>
            导出 JSON 全量备份
          </button>
          <button className="ghost-btn danger-outline" type="button" onClick={onClearAllChat}>
            清空团团对话历史
          </button>
        </div>
      </section>
      </div>
    </div>
  );
}
