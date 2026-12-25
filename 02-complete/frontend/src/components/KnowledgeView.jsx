import React, { useRef, useState } from "react";
import { api, shortTime } from "../lib/api.js";
import {
  IconBook,
  IconMsg,
  IconPlus,
  IconTrash,
  IconUpload,
} from "../lib/icons.jsx";
import { Button, Modal, ViewHeader } from "./ui.jsx";

export default function KnowledgeView({
  docs,
  ragStatus,
  chatCollapsed,
  onExpandSidebar,
  onOpenChat,
  onReloadKnowledge,
  onCiteDoc,
  onToast,
}) {
  const [query, setQuery] = useState("");
  const [testHits, setTestHits] = useState(null);
  const [rebuilding, setRebuilding] = useState(false);

  // 导入弹窗状态
  const [importOpen, setImportOpen] = useState(false);
  const [importTab, setImportTab] = useState("file");
  const [pendingFile, setPendingFile] = useState(null);
  const [fileTitle, setFileTitle] = useState("");
  const [textTitle, setTextTitle] = useState("");
  const [textContent, setTextContent] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [importing, setImporting] = useState(false);
  const fileInputRef = useRef(null);

  async function runRagTest() {
    const q = query.trim();
    if (!q) {
      onToast("请先输入测试问题或关键词");
      return;
    }
    try {
      const res = await api("/api/knowledge/search", {
        method: "POST",
        body: JSON.stringify({ query: q }),
      });
      setTestHits(res.hits || []);
      if (res.warning) onToast(res.warning);
    } catch (err) {
      onToast(err.message);
    }
  }

  async function handleRebuild() {
    setRebuilding(true);
    try {
      const res = await api("/api/knowledge/rebuild", { method: "POST" });
      await onReloadKnowledge();
      onToast(`索引已重建：${res.doc_count} 篇文档，${res.chunk_count} 个向量切片`);
    } catch (err) {
      onToast(err.message);
    } finally {
      setRebuilding(false);
    }
  }

  async function handleDeleteDoc(id) {
    try {
      await api(`/api/knowledge/${id}`, { method: "DELETE" });
      await onReloadKnowledge();
      onToast("已从知识库与向量索引移除");
    } catch (err) {
      onToast(err.message);
    }
  }

  function openImport() {
    setPendingFile(null);
    setFileTitle("");
    setTextTitle("");
    setTextContent("");
    setImportTab("file");
    setImportOpen(true);
  }

  async function handleSubmitImport() {
    setImporting(true);
    try {
      let res;
      if (importTab === "file") {
        if (!pendingFile) {
          onToast("请先选择或拖入本地文件");
          setImporting(false);
          return;
        }
        const fd = new FormData();
        fd.append("file", pendingFile);
        if (fileTitle.trim()) fd.append("title", fileTitle.trim());
        res = await api("/api/knowledge", { method: "POST", body: fd });
      } else {
        if (!textTitle.trim() || !textContent.trim()) {
          onToast("请填写资料标题和正文内容");
          setImporting(false);
          return;
        }
        res = await api("/api/knowledge", {
          method: "POST",
          body: JSON.stringify({ title: textTitle.trim(), content: textContent.trim() }),
        });
      }
      setImportOpen(false);
      await onReloadKnowledge();
      onToast(res?.warning || "资料已切片并写入 Chroma 知识库");
    } catch (err) {
      onToast(err.message);
    } finally {
      setImporting(false);
    }
  }

  return (
    <div className="workspace-inner view-pane">
      <ViewHeader
        title="个人知识库"
        chatCollapsed={chatCollapsed}
        onExpandSidebar={onExpandSidebar}
        onOpenChat={onOpenChat}
        actions={
          <Button variant="primary" onClick={openImport}>
            <IconPlus />
            <span>导入资料</span>
          </Button>
        }
      />

      <div className="ws-scroll">
      <section className="glass-card rag-test-card">
        <div className="rag-test-head">
          <div>
            <div className="card-section-title">双轨召回测试</div>
            <div className="card-section-sub">
              {ragStatus.embedding_ready
                ? `Chroma 向量：${ragStatus.chroma_count || 0} 条 · ${ragStatus.embedding_label}`
                : "未配置向量嵌入（当前仅关键词召回，前往「系统设置」配置）"}
            </div>
          </div>
          <Button variant="ghost" disabled={rebuilding} onClick={handleRebuild}>
            {rebuilding ? "重建中…" : "重建索引"}
          </Button>
        </div>

        <div className="rag-test-bar">
          <input
            type="text"
            className="capture-input"
            placeholder="输入关键词或问题测试召回效果…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && runRagTest()}
          />
          <Button variant="primary" onClick={runRagTest}>
            测试召回
          </Button>
        </div>

        {testHits !== null && (
          <div className="rag-test-results">
            {testHits.length === 0 ? (
              <div className="rag-hit-card">
                <div className="rag-hit-snippet">未命中高于阈值的切片（已自动防误召回）。</div>
              </div>
            ) : (
              testHits.map((h, idx) => (
                <div key={idx} className="rag-hit-card">
                  <div className="rag-hit-top">
                    <strong>{h.title} · 切片 #{(h.chunk_index || 0) + 1}</strong>
                    <span className="rag-track-badge">{h.track}</span>
                  </div>
                  <div className="rag-hit-snippet">{h.snippet}</div>
                  <div className="rag-hit-scores tabular">
                    向量相似度 {h.vec_score} · 关键词得分 {h.kw_score} · 综合分 {h.rrf_score}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </section>

      <section className="kb-cards-grid" aria-live="polite">
        {docs.length === 0 ? (
          <div className="empty-state">
            <img src="/static/img/mascot_round.jpg" alt="团团" className="empty-mascot" draggable={false} />
            <p>知识库还是空的，点击右上角「+ 导入资料」上传课程讲义或笔记吧</p>
          </div>
        ) : (
          docs.map((doc) => (
            <article key={doc.id} className="kb-doc-card">
              <div className="kb-doc-head">
                <div className="kb-doc-title">
                  <IconBook size={15} />
                  <span>{doc.title}</span>
                </div>
                <div className="kb-doc-ops">
                  <button type="button" className="op-btn" onClick={() => onCiteDoc(doc)}>
                    <IconMsg />
                    <span>引用提问</span>
                  </button>
                  <button type="button" className="op-btn danger" onClick={() => handleDeleteDoc(doc.id)}>
                    <IconTrash />
                    <span>删除</span>
                  </button>
                </div>
              </div>
              <div className="kb-doc-body">{doc.content}</div>
              <div className="kb-doc-foot">
                <div className="kb-doc-badges">
                  <span className="kb-pill-tag">{doc.chunk_count || 1} 个向量切片</span>
                  <span>{doc.char_count} 字</span>
                  <span>·</span>
                  <span>来源：{doc.source || "text"}</span>
                </div>
                <span className="tabular">{shortTime(doc.created_at)}</span>
              </div>
            </article>
          ))
        )}
      </section>
      </div>

      <Modal
        open={importOpen}
        title="导入资料"
        onClose={() => setImportOpen(false)}
        headerExtra={
          <div className="import-tabs">
            <button
              type="button"
              className={`import-tab${importTab === "file" ? " active" : ""}`}
              onClick={() => setImportTab("file")}
            >
              上传本地文件
            </button>
            <button
              type="button"
              className={`import-tab${importTab === "text" ? " active" : ""}`}
              onClick={() => setImportTab("text")}
            >
              粘贴文本笔记
            </button>
          </div>
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setImportOpen(false)}>取消</Button>
            <Button variant="primary" disabled={importing} onClick={handleSubmitImport}>
              {importing ? "导入中…" : "导入"}
            </Button>
          </>
        }
      >
        {importTab === "file" ? (
          <div>
            <div
              className={`dropzone${dragOver ? " dragover" : ""}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                const f = e.dataTransfer?.files?.[0];
                if (f) setPendingFile(f);
              }}
            >
              <IconUpload />
              <div className="dropzone-title">
                {pendingFile ? `已选择：${pendingFile.name}` : "点击选择或拖拽文件到这里"}
              </div>
              <div className="dropzone-sub">.md / .txt / .csv / .pdf / .docx</div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.md,.csv,.pdf,.docx"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setPendingFile(f);
                  e.target.value = "";
                }}
              />
            </div>
            <label className="field" style={{ marginTop: 12 }}>
              <span>资料名称（选填）</span>
              <input
                type="text"
                placeholder="默认使用文件名"
                value={fileTitle}
                onChange={(e) => setFileTitle(e.target.value)}
              />
            </label>
          </div>
        ) : (
          <div>
            <label className="field">
              <span>资料标题</span>
              <input
                type="text"
                placeholder="例如：计算机网络重点速记.md"
                maxLength={100}
                value={textTitle}
                onChange={(e) => setTextTitle(e.target.value)}
              />
            </label>
            <label className="field" style={{ marginTop: 10 }}>
              <span>正文内容</span>
              <textarea
                rows={7}
                placeholder="粘贴笔记或资料正文…"
                value={textContent}
                onChange={(e) => setTextContent(e.target.value)}
              />
            </label>
          </div>
        )}
      </Modal>
    </div>
  );
}
