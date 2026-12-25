# 团团笔记项目协作约定（AGENTS.md）

## 1. 目录分工与技术基线
- `frontend/index.html`：原生 HTML/CSS/JS 单页主工作台（零前端构建，保留克制纸墨视觉风格，不堆砌花哨渐变与彩虹胶囊）。
- `frontend/stats.html`：纯本地记录概览页（不调用外部付费模型）。
- `frontend/static/img/`：团团 IP 图标与插画素材（`logo_squircle.png`、`mascot_round.jpg`）。
- `backend/app.py`：Flask + SQLite 本机服务（监听 `127.0.0.1:5054`，数据库存放在 `backend/tuantuan.db`）。
- 核心单表：`items(id, category, title, detail, is_done, created_at)`。

## 2. 修改红线
- 每次修改前先用简明白话说明修改方案，确认后再改代码。
- 严禁读取、打印或将 `backend/.env` 中的 `DEEPSEEK_API_KEY` 写入前端与日志。
- 任何样式或新功能拓展，必须完整保留：回车速记、空输入拦截、待办打钩、复盘折叠看解析、断网保留草稿与 390px 窄屏自适应。

## 3. 交付自检
- 每次修改后说明改动的文件清单，并提示按「五道黄金验货」验证（能打开、能点通、F5 数据不丢、390px 不变形、出错保草稿）。
