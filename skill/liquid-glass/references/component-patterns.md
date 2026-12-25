# 液态玻璃高频组件结构手册（Component Patterns）

本手册提供 5 类常见组件的精简语义骨架，供 AI 在编写页面时直接套用，减少重复试错。

## 1. 悬浮胶囊导航栏（Floating Capsule Nav）
```html
<header class="lg-nav-pill" data-lg-specular>
  <div class="lg-brand">
    <span class="lg-brand-dot" aria-hidden="true"></span>
    <span>页面名称</span>
  </div>
  <nav class="lg-nav-actions">
    <button type="button" class="lg-btn-glass">次要操作</button>
    <button type="button" class="lg-btn-primary">主要操作</button>
  </nav>
</header>
```

## 2. 主液态玻璃卡片（Hero Liquid Card）
```html
<section class="lg-card" data-lg-specular>
  <span class="lg-badge">状态小标签</span>
  <h1 class="lg-title">清晰醒目的主标题</h1>
  <p class="lg-subtitle">简洁易读的正文说明，保持充足行高与高对比度。</p>
  <div class="lg-actions">
    <button type="button" class="lg-btn-primary">主按钮</button>
    <button type="button" class="lg-btn-glass">玻璃次按钮</button>
  </div>
</section>
```

## 3. 内部子信息块（切忌重复套重玻璃）
在 `.lg-card` 内部如需分区展示统计项或列表，请使用轻盈的 `.lg-subpanel`（半透明柔底 + 细描边，不再叠加第二层强 `backdrop-filter`），避免视觉浑浊与性能损耗。

## 4. 液态切换开关（Theme / Filter Switch）
```html
<button type="button" class="lg-toggle" role="switch" aria-checked="false">
  <span class="lg-toggle-thumb"></span>
  <span class="lg-toggle-label">深色玻璃</span>
</button>
```

## 5. 玻璃输入框与即时校验反馈
输入框使用 `.lg-input`（胶囊或 `16px` 圆角、聚焦时出现柔和液态蓝外光圈），校验报错时添加 `.is-error` 类并在框下方展示清晰高对比红字提示。
