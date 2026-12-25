# 团团笔记 · 学生课堂起步工程（`01-student`）

用 VS Code 打开整个 `01-student` 文件夹。
**第一天刚开课时，这里只有团团图标素材（`frontend/static/img/`）和准备好的轻量后端，还没有 `frontend/index.html` 网页。**

请跟随《团团笔记_学员提示词与验收单》，先用提示词从零生成 `frontend/index.html` 双击体验，亲眼验证按 `F5` 刷新后内存记录消失，再接通本机 `5054` 后厨存入 SQLite！

## 给 AI 编程助手（Codex）看的接口约定

网页与本机后端共用 `http://127.0.0.1:5054` 同源地址，前端请直接使用相对路径：

1. **核心单表 `items`（保存在 `backend/tuantuan.db`）**：
   - 字段：`id`、`category`（默认三类：`todo` 待办 / `note` 摘录 / `review` 复盘）、`title`（核心一句话）、`detail`（补充说明/解析）、`is_done`（`0` 未完成 / `1` 已搞定）、`created_at`。
2. **增删改查接口**：
   - `GET /api/items?category=all&is_done=all&q=` → 返回 `{"items": [...], "counts": {"all": N, "pending": M, "by_category": {...}}}`
   - `POST /api/items` → JSON 提交 `{"category": "todo", "title": "...", "detail": "..."}`，成功返回 `201` 与 `{"item": {...}}`；空白输入返回 `400` 与 `{"error": "..."}`
   - `PATCH /api/items/<id>` → JSON 提交 `{"is_done": 1}` 或修改后的 `title / detail / category`，返回 `{"item": {...}}`
   - `DELETE /api/items/<id>` → 返回 `{"ok": true}`
3. **按需团团 AI 搭子接口**：
   - `GET /api/health` → 返回 `{"ok": true, "demo": true/false}`
   - `POST /api/ai/assist` → JSON 提交 `{"text": "...", "use_context": true}`，返回 `{"reply": "...", "demo": true/false, "context_count": N, "context_slip": "..."}`
   - `GET /api/ai/history` → 返回最近 20 条与团团搭子的问答历史

> **安全红线**：`backend/.env` 由学员本人私下复制 `backend/.env.example` 创建并填写 `DEEPSEEK_API_KEY`，严禁编程助手读取或打印 `.env`。
