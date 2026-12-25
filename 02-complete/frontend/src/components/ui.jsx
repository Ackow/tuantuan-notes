import React from "react";
import { IconChatExpand, IconClose, IconSidebarExpand } from "../lib/icons.jsx";

/**
 * 统一按钮组件：所有主按钮（保存、新建、导入、发送、问团团）与次按钮共享同一套视觉规范。
 * variant: "primary" | "ghost" | "danger" | "text" | "icon"
 */
export function Button({
  variant = "primary",
  iconOnly = false,
  className = "",
  type = "button",
  children,
  ...rest
}) {
  const map = {
    primary: "btn-primary",
    ghost: "ghost-btn",
    danger: "ghost-btn danger-outline",
    text: "text-btn",
    icon: "icon-btn",
  };
  const cls = [map[variant] || "btn-primary", iconOnly ? "btn-icon-square" : "", className]
    .filter(Boolean)
    .join(" ");
  return (
    <button type={type} className={cls} {...rest}>
      {children}
    </button>
  );
}

/**
 * 统一视图顶部标题栏（60px 固定高度，供记录 / 知识库 / 数据统计 / 系统设置 4 视图复用）
 */
export function ViewHeader({ title, chatCollapsed, onExpandSidebar, onOpenChat, actions }) {
  return (
    <header className="ws-header drag-region">
      <div className="ws-title-group no-drag">
        <Button
          variant="icon"
          className="expand-sidebar-btn"
          title="展开侧栏 (⌘\)"
          aria-label="展开侧栏"
          onClick={onExpandSidebar}
        >
          <IconSidebarExpand />
        </Button>
        <h1 className="ws-title">{title}</h1>
      </div>

      <div className="ws-actions no-drag">
        {actions}
        {chatCollapsed && (
          <Button variant="primary" title="展开团团搭子 (⌘J)" onClick={onOpenChat}>
            <IconChatExpand />
            <span>问团团</span>
          </Button>
        )}
      </div>
    </header>
  );
}

/**
 * 统一弹窗壳（供新建/编辑记录、导入资料、参考切片预览复用）
 */
export function Modal({ open, title, subtitle, size = "md", onClose, headerExtra, footer, footerBetween = false, children }) {
  if (!open) return null;
  return (
    <div className="modal-mask" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal-card${size === "sm" ? " modal-sm" : ""}`} role="dialog" aria-modal="true">
        <div className="modal-head">
          <div>
            <h2>{title}</h2>
            {subtitle && <p className="modal-sub">{subtitle}</p>}
          </div>
          <Button variant="icon" aria-label="关闭" onClick={onClose}>
            <IconClose size={16} />
          </Button>
        </div>
        {headerExtra}
        <div className="modal-body">{children}</div>
        {footer && (
          <div className={`modal-foot${footerBetween ? " modal-foot-between" : ""}`}>{footer}</div>
        )}
      </div>
    </div>
  );
}
