# 团团笔记 · 完整桌面版（02-complete）

本目录是两天 Vibe Coding 课程的**纯 HTML + Flask + SQLite + ChromaDB 双轨 RAG + Electron 桌面版完整成品**，采用暖纸点阵手账 + 液态玻璃质感 + 可收起三栏「团团搭子」设计。

## 1. 一键启动前后端

### 方式 A：命令行一键启动（推荐）

首次使用先安装 Python 依赖：

```bash
pip3 install -r backend/requirements.txt
```

之后在 `02-complete` 目录直接运行：

```bash
npm run dev          # 自动拉起 Python 后端 + 启动 Electron 桌面端
# 或
./start.sh           # 同上（若未安装 Electron 会自动打开浏览器）
```

常用参数：
- `npm run dev:restart` / `./start.sh --restart`：重启旧的 Python 后端进程后再拉起前后端
- `npm run dev:web` / `./start.sh --web`：自动拉起 Python 后端并直接在浏览器打开 `http://127.0.0.1:5054`

### 方式 B：双击一键启动

- **macOS**：在访达（Finder）中直接双击 [一键启动团团笔记.command](一键启动团团笔记.command)
- **Windows**：双击 [start.bat](start.bat)

> 默认处于 `本地演示模式`，无需 API Key 即可体验全部界面、知识库双轨 RAG 与演示回复。
> 如需开启 **DeepSeek 真实对话与真实识图**：直接在左侧「系统设置」面板填入 `DEEPSEEK_API_KEY`、关闭「本地演示模式」并点击「保存设置」即可实时生效（也支持编辑 `backend/.env`）。

## 2. 目录结构

```text
02-complete/
├── start.sh                    # macOS / Linux 一键启动脚本（自动拉起 Python + Electron/浏览器）
├── 一键启动团团笔记.command      # macOS 双击一键启动入口
├── start.bat                   # Windows 双击一键启动入口
├── electron-main.cjs           # Electron 桌面壳（内置自动拉起与健康检查）
├── package.json                # 桌面运行与打包配置
├── frontend/
│   ├── index.html              # 4 视图桌面 App Shell（记录手账 / 知识库 / 数据统计 / 系统设置）
│   ├── style.css               # 暖纸点阵底 + 液态玻璃质感 + 深浅色主题变量
│   ├── app.js                  # 集中状态管理 + 多会话历史 + 双轨检索 + 语音/文件/图片拓展
│   └── static/img/             # 团团 IP 视觉素材
└── backend/
    ├── app.py                  # Flask 路由与 SQLite 初始化（items / messages / kb_documents / kb_chunks）
    ├── requirements.txt        # flask / requests / python-dotenv / chromadb / pypdf / python-docx
    ├── .env.example            # DeepSeek 文本/识图与可选嵌入模型插槽配置
    └── services/
        ├── config_store.py     # .env 与运行时 settings.json 配置合并
        ├── rag_service.py      # ChromaDB 向量库 + SQLite BM25 双轨混合召回（RRF 融合）
        ├── client.py           # DeepSeek 文本 (deepseek-chat) & 识图 (deepseek-flash)
        └── llm_service.py      # 多会话上下文组装、双轨知识库注入、智能拆条与行动建议
```

## 3. 打包桌面安装包

```bash
npm run build:mac   # 打包 macOS .dmg
npm run build:win   # 打包 Windows 安装包
```
