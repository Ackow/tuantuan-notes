---
name: liquid-glass
description: 为网页、个人效率工具与交互原型打造 iOS 27 风格液态玻璃（Liquid Glass）视觉质感。适用于新建高质感玻璃界面、将普通白底页面升级为通透光学玻璃风格，或统一重构卡片、导航栏与按钮的材质、镜面高光与弹性微交互。
---

# VibeCoding 液态玻璃质感设计技能（liquid-glass）

本技能包为《VibeCoding 教材》官方配套设计 Skill，帮助零基础读者用一句自然语言，稳定产出接近 iOS 27 液态玻璃（Liquid Glass）质感的网页界面，避免常见的“发灰糊成一团”“白字盖亮底看不清”等廉价毛玻璃问题。

## 一、核心设计理念：液态玻璃与普通毛玻璃的区别

普通毛玻璃只是给白底加一个 `opacity` 和 `backdrop-filter: blur()`，看起来发灰、发平；真正的液态玻璃质感由四项光学与交互特征共同构成：

1. **有景可透（Ambient Canvas）**：玻璃背后必须存在柔和的流光渐变、光斑或景深背景层；纯白背景上放透明玻璃没有任何光学质感。
2. **三层景深（Optical Hierarchy）**：全页严格控制最多两到三层材质——底景流光层 → 主玻璃容器层（`blur(20px) saturate(185%)`）→ 悬浮胶囊控件层（高亮折射边）。
3. **镜面高光边缘（Specular Rim Lighting）**：利用物理半透明外边框叠加顶部高亮内描边（`inset 0 1px 1px`）与底部微柔阴影，模拟光线扫过玻璃曲面的晶莹边线。
4. **轻盈动态响应（Dynamic Specular & Spring Motion）**：指针划过或悬停时，表面光斑随位置柔滑移动，点击具备轻微阻尼弹性回弹，同时严格遵守无障碍减动效偏好。

## 二、标准执行工作流

收到页面新建或风格升级需求时，按以下 5 步依次执行：

### 步骤 1：锁定保留内容，不误改既有功能
- 先明确页面原有的核心文案、表单、按钮功能和数据结构，**样式升级不得擅自删除或篡改既有文字与交互逻辑**（若项目目录存在 `AGENTS.md`，须优先遵守其约定）。
- 确定页面默认主题（默认采用通透亮色霜雾模式，并建议提供一键切换深空暗色模式的玻璃开关）。

### 步骤 2：搭建流光底景与三层玻璃骨架
- 参考 [references/design-tokens.md](references/design-tokens.md) 的变量体系与 [references/component-patterns.md](references/component-patterns.md) 的组件结构。
- 直接复用或内联 [assets/liquid-glass.css](assets/liquid-glass.css) 中的标准类名：
  - 页面底景容器：`.lg-ambient-canvas`
  - 主内容承载卡片：`.lg-card`（中层磨砂玻璃）
  - 顶部/底部浮层栏：`.lg-dock` 或 `.lg-nav-pill`（胶囊圆角）
  - 主操作按钮与次操作按钮：`.lg-btn-primary` / `.lg-btn-glass`

### 步骤 3：按需挂载 SVG 光学折射滤镜与降级保护
- 若页面包含重点展示卡、胶囊顶栏或浮层徽章，可在 `<body>` 顶部内联 [assets/refraction-filters.svg](assets/refraction-filters.svg) 提供的柔和折射滤镜，并在支持环境启用微妙折射层次。
- 必须保留 `@supports not (backdrop-filter: blur(1px))` 的纯色高质感降级规则，确保老旧浏览器同样清晰美观。

### 步骤 4：接入轻量动态高光与弹性反馈
- 为需要光斑随动的卡片或按钮添加 `data-lg-specular` 属性，并引入或内联 [assets/specular-motion.js](assets/specular-motion.js)。
- 禁止使用刺眼的彩虹跑马灯或高频晃动动画；所有过渡动效必须位于 `@media (prefers-reduced-motion: reduce)` 的安全兜底保护之下。

### 步骤 5：运行自检并输出专属质检回执
- 若本地已安装 Python，可运行配套自检脚本快速核查生成文件：
  ```bash
  python scripts/check_glass_quality.py <目标HTML或CSS路径>
  ```
- 完成页面生成或修改后，必须在给用户的回复末尾附上本技能专属的 **【Liquid Glass 质检回执】**，逐项标注以下 5 条检查结论（方便读者一目了然确认本 Skill 已真正生效）：
  1. **底景透射层**：已配置柔和流光底景，非纯白空白底。
  2. **光学高光描边**：已启用高饱和毛玻璃（`saturate >= 160%`）与镜面内高光边线（`inset`）。
  3. **玻璃层级节制**：玻璃容器嵌套未超过 2 层，主次层次分明。
  4. **文字可读性红线**：主标题与正文与底色保持清晰高对比，未出现亮底白字模糊现象。
  5. **降级与无障碍兜底**：已内置 `@supports` 浏览器降级与 `prefers-reduced-motion` 减动效保护。

## 三、严禁触碰的视觉反模式

- **禁止全页糊成一片**：不要把页面里每个小标签、小表格单元格都套上厚重玻璃边框。
- **禁止牺牲可读性**：正文字号不低于 `15px`（辅助说明不低于 `13px`），长段落阅读区须适当提高底面不透明度（亮色 `>= 0.58`，暗色 `>= 0.48`）。
- **禁止强依赖外部 CDN 才能看**：样式与交互必须本地自包含，离线双击 HTML 文件即可呈现完整液态玻璃质感。
- **单页项目与本机后端兼容红线**：若目标为单页 HTML（如大肥鱼 `frontend/index.html`）或后续通过 Flask 本机服务访问，**必须将用到的 CSS、SVG 滤镜与 JS 直接内联到该 HTML 中**（或复制到 `frontend/static/`），严禁用相对路径直接引用 `.agents/skills/` 目录下的文件，否则切换到 `http://127.0.0.1:5054/` 后会出现 404 样式丢失。

## 四、配套资产索引

- 设计变量与光学规范：[references/design-tokens.md](references/design-tokens.md)
- 高频组件结构手册：[references/component-patterns.md](references/component-patterns.md)
- 开箱即用样式库：[assets/liquid-glass.css](assets/liquid-glass.css)
- SVG 折射滤镜片段：[assets/refraction-filters.svg](assets/refraction-filters.svg)
- 动态高光随动脚本：[assets/specular-motion.js](assets/specular-motion.js)
- 问候页升级成品示例：[templates/greeting-card-demo.html](templates/greeting-card-demo.html)
- 质量自动核验脚本：[scripts/check_glass_quality.py](scripts/check_glass_quality.py)
