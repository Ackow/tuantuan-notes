import React from "react";
import {
  IconBook,
  IconExport,
  IconMoon,
  IconNotes,
  IconSettings,
  IconSidebarCollapse,
  IconStats,
  IconSun,
} from "../lib/icons.jsx";

export default function Sidebar({
  activeView,
  activeCat,
  counts,
  kbCount,
  theme,
  mobileOpen,
  onSelectView,
  onCollapseSidebar,
  onToggleTheme,
  onExportMarkdown,
}) {
  const total = counts.all || 0;
  const done = counts.done || 0;
  const byCat = counts.by_category || {};
  const pct = total ? Math.round((done / total) * 100) : 0;

  return (
    <aside className={`sidebar${mobileOpen ? " mobile-open" : ""}`} aria-label="侧边导航">
      <div className="sidebar-top drag-region">
        <div className="brand no-drag">
          <img src="/static/img/logo_squircle.png" alt="团团笔记" className="brand-logo" draggable={false} />
          <span className="brand-name">团团笔记</span>
        </div>
        <div className="sidebar-tools no-drag">
          <button
            className="icon-btn"
            type="button"
            title="收起左侧栏 (⌘\)"
            aria-label="收起左侧栏"
            onClick={onCollapseSidebar}
          >
            <IconSidebarCollapse />
          </button>
        </div>
      </div>

      <nav className="nav-group" aria-label="记录视图">
        <button
          className={`nav-item${activeView === "notes" && activeCat === "all" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("notes", "all")}
        >
          <span className="nav-left"><IconNotes />全部记录</span>
          <span className="nav-count tabular">{total}</span>
        </button>
        <button
          className={`nav-item${activeView === "notes" && activeCat === "todo" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("notes", "todo")}
        >
          <span className="nav-left"><i className="dot dot-todo" />待办</span>
          <span className="nav-count tabular">{byCat.todo || 0}</span>
        </button>
        <button
          className={`nav-item${activeView === "notes" && activeCat === "note" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("notes", "note")}
        >
          <span className="nav-left"><i className="dot dot-note" />摘录</span>
          <span className="nav-count tabular">{byCat.note || 0}</span>
        </button>
        <button
          className={`nav-item${activeView === "notes" && activeCat === "review" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("notes", "review")}
        >
          <span className="nav-left"><i className="dot dot-review" />复盘</span>
          <span className="nav-count tabular">{byCat.review || 0}</span>
        </button>
      </nav>

      <div className="nav-divider" />

      <nav className="nav-group" aria-label="功能视图">
        <button
          className={`nav-item${activeView === "knowledge" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("knowledge")}
        >
          <span className="nav-left"><IconBook />知识库</span>
          <span className="nav-count tabular">{kbCount}</span>
        </button>
        <button
          className={`nav-item${activeView === "stats" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("stats")}
        >
          <span className="nav-left"><IconStats />数据统计</span>
        </button>
        <button
          className={`nav-item${activeView === "settings" ? " active" : ""}`}
          type="button"
          onClick={() => onSelectView("settings")}
        >
          <span className="nav-left"><IconSettings />系统设置</span>
        </button>
      </nav>

      <div className="sidebar-footer">
        <button
          className="nav-item"
          type="button"
          title={theme === "dark" ? "切换浅色模式" : "切换深色模式"}
          onClick={onToggleTheme}
        >
          <span className="nav-left">
            {theme === "dark" ? <IconSun size={15} /> : <IconMoon size={15} />}
            <span>{theme === "dark" ? "浅色模式" : "深色模式"}</span>
          </span>
        </button>

        <button className="nav-item" type="button" onClick={onExportMarkdown}>
          <span className="nav-left"><IconExport />导出手账</span>
        </button>

        <div className="progress-card">
          <div className="progress-head">
            <span>记录进度</span>
            <span className="tabular">{done}/{total}</span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>
      </div>
    </aside>
  );
}
