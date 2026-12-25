# 团团笔记（Tuantuan Notes）· Vibe Coding 两天实战课程配套包

本仓库是《Vibe Coding 两天实战》课程的完整配套案例包，保留「团团」IP，采用**「零代码空壳起步 → 基础版 HTML → 进阶版 React / RAG / 桌面端」**的渐进式教学结构：

## 目录清单与用途

| 路径 | 用途说明 |
| :--- | :--- |
| `01-starter/` | **学员开课极简空壳（零预置业务代码）**：只包含 `AGENTS.md`（AI 协作准则与去 AI 味审美）、`README.md`、`.agents/skills/liquid-glass/`（液态玻璃设计技能）和 2 张可选团团图标。学员按分步提示词从零搭出纯 HTML + Flask + SQLite 基础版，也不受固定表结构限制，可自由二次开发任意选题。 |
| `02-complete/` | **完整版桌面学习助手参考成品**：React + Vite 组件化前端、Flask + SQLite 后端、3 套主题配色与液态玻璃/实底切换、可拉伸对话栏、SSE 流式输出与动态追问、EdgeTTS 神经朗读、粘贴/拖拽图片识图与 `<save_item>` 自动写入错题集、滑动窗口压缩与跨会话记忆、ChromaDB + 硅基流动免费嵌入 + BM25 双轨 RAG 知识库，以及 Electron 一键打包 `.dmg` / `.exe`。 |
| `团团笔记_学员提示词与验收单.md` | **分功能实操提示词手册**：基础版 8 个功能（纯 HTML 起步）+ 进阶版 6 个升级模块（含纯 HTML → React 升级、液态玻璃、SSE/EdgeTTS、识图自动落库、ChromaDB 双轨 RAG、Electron 打包）。 |
| `学生1.5天二次开发改造指南.md` | **独立作品裂变模板**：提供 4 套高人气选题样板与「采访定方案」提示词，帮助学员把通用底座改造成属于自己的独立作品。 |
| `skill/liquid-glass/` | **液态玻璃设计技能包**：同时已内置于 `01-starter/.agents/skills/liquid-glass/` 供学员在课堂随时调用。 |

## 快速体验完整版（`02-complete/`）

```bash
cd 02-complete
npm install
npm run dev      # 一键拉起 Flask 后端 + Electron 桌面端
```
