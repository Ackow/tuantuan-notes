import React from "react";
import { CAT_LABELS } from "../lib/api.js";
import { ViewHeader } from "./ui.jsx";

export default function StatsView({ stats, chatCollapsed, onExpandSidebar, onOpenChat }) {
  const total = stats?.total ?? 0;
  const done = stats?.done ?? 0;
  const pending = stats?.pending ?? 0;
  const rate = stats?.completion_rate ?? (total ? Math.round((done / total) * 100) : 0);

  const days = stats?.recent_days || [];
  const maxCnt = Math.max(1, ...days.map((d) => d.count));
  const heatDays = stats?.heatmap_days || [];
  const maxHeat = Math.max(1, ...heatDays.map((d) => d.count));
  const cats = stats?.by_category || [];
  const recentDone = stats?.recent_done || [];

  // SVG 环形进度条计算
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - rate / 100);

  function heatLevel(cnt) {
    if (!cnt) return 0;
    const ratio = cnt / maxHeat;
    if (ratio <= 0.34) return 1;
    if (ratio <= 0.67) return 2;
    return 3;
  }

  return (
    <div className="workspace-inner view-pane">
      <ViewHeader
        title="数据统计"
        chatCollapsed={chatCollapsed}
        onExpandSidebar={onExpandSidebar}
        onOpenChat={onOpenChat}
      />

      <div className="ws-scroll">
        {/* 概览卡：环形完成率 + 6 项核心指标 */}
        <section className="glass-card stats-hero-card">
          <div className="stats-hero-top">
            <div className="ring-wrap" aria-label={`总完成率 ${rate}%`}>
              <svg viewBox="0 0 84 84" width="84" height="84">
                <circle className="ring-track" cx="42" cy="42" r={radius} />
                <circle
                  className="ring-fill"
                  cx="42"
                  cy="42"
                  r={radius}
                  strokeDasharray={circumference}
                  strokeDashoffset={dashOffset}
                />
              </svg>
              <div className="ring-center tabular">
                <strong>{rate}%</strong>
                <span>完成率</span>
              </div>
            </div>

            <div className="stats-hero-info">
              <div className="stats-headline">
                {total ? `共记下 ${total} 条内容，已搞定 ${done} 条` : "还没有记录，回到手账写下第一条吧"}
              </div>
              <div className="stats-hero-tags">
                <span className="stat-pill">连续活跃 {stats?.streak_days ?? 0} 天</span>
                <span className="stat-pill">近 28 天活跃 {stats?.active_28_days ?? 0} 天</span>
                <span className="stat-pill">AI 互动 {stats?.ai_interactions ?? 0} 轮</span>
              </div>
            </div>
          </div>

          <div className="num-strip num-strip-6">
            <div className="num-item">
              <span>累计记录</span>
              <strong className="tabular">{total}</strong>
            </div>
            <div className="num-item">
              <span>进行中 / 待回顾</span>
              <strong className="tabular">{pending}</strong>
            </div>
            <div className="num-item">
              <span>已完成 / 已归档</span>
              <strong className="tabular">{done}</strong>
            </div>
            <div className="num-item">
              <span>知识库文档</span>
              <strong className="tabular">{stats?.knowledge_count ?? 0} 篇</strong>
            </div>
            <div className="num-item">
              <span>向量切片 / 字数</span>
              <strong className="tabular">
                {stats?.chunk_count ?? 0} / {stats?.kb_total_chars ?? 0}
              </strong>
            </div>
            <div className="num-item">
              <span>会话 / 长期记忆</span>
              <strong className="tabular">
                {stats?.session_count ?? 0} / {stats?.memory_count ?? 0}
              </strong>
            </div>
          </div>
        </section>

        {/* 双栏趋势卡：近 7 日柱状图 + 近 28 天活跃热力图 */}
        <div className="stats-two-col">
          <section className="glass-card">
            <div className="stats-card-head">
              <div className="card-section-title">近 7 日新增记录</div>
              <span className="stats-card-meta tabular">
                共 {days.reduce((s, d) => s + d.count, 0)} 条
              </span>
            </div>
            <div className="days-grid">
              {days.map((d) => {
                const h = d.count ? Math.max(14, Math.round((d.count / maxCnt) * 72)) : 6;
                return (
                  <div key={d.date} className={`day-col${d.count ? " has-data" : ""}`}>
                    <span className="tabular">{d.count || ""}</span>
                    <div className="day-bar" style={{ height: `${h}px` }} />
                    <span className="tabular">{d.date}</span>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="glass-card">
            <div className="stats-card-head">
              <div className="card-section-title">近 28 天活跃热力图</div>
              <span className="stats-card-meta">记录 + 对话</span>
            </div>
            <div className="heatmap-grid">
              {heatDays.map((d) => (
                <div
                  key={d.full_date}
                  className={`heat-cell lv-${heatLevel(d.count)}`}
                  title={`${d.full_date}：活跃 ${d.count} 次`}
                />
              ))}
            </div>
            <div className="heatmap-legend">
              <span>较少</span>
              <i className="heat-cell lv-0" />
              <i className="heat-cell lv-1" />
              <i className="heat-cell lv-2" />
              <i className="heat-cell lv-3" />
              <span>活跃</span>
            </div>
          </section>
        </div>

        {/* 分类占比堆叠条 + 三类内容推进进度 */}
        <section className="glass-card">
          <div className="stats-card-head">
            <div className="card-section-title">三类内容占比与推进</div>
            <span className="stats-card-meta tabular">{total} 条总计</span>
          </div>

          {total > 0 && (
            <div className="cat-stack-bar" aria-label="分类占比">
              {cats.map((c) => {
                const w = Math.round((c.total / total) * 100);
                if (!w) return null;
                return (
                  <div
                    key={c.category}
                    className={`cat-stack-seg ${c.category}`}
                    style={{ width: `${w}%` }}
                    title={`${c.label}：${c.total} 条 (${w}%)`}
                  />
                );
              })}
            </div>
          )}

          <div className="cat-rows">
            {cats.map((c) => {
              const pct = c.total ? Math.round((c.done / c.total) * 100) : 0;
              return (
                <div key={c.category} className="cat-row">
                  <div className="cat-top">
                    <span className="cat-top-label">
                      <i className={`dot dot-${c.category}`} />
                      <span>{c.label}</span>
                      <small className="tabular">待处理 {c.pending}</small>
                    </span>
                    <span className="tabular">
                      {c.done} / {c.total} 已完成 ({pct}%)
                    </span>
                  </div>
                  <div className="cat-track">
                    <div className={`cat-fill ${c.category}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* 最近完成与归档 */}
        <section className="glass-card">
          <div className="stats-card-head">
            <div className="card-section-title">最近完成与归档</div>
            <span className="stats-card-meta tabular">{recentDone.length} 条</span>
          </div>
          <div className="done-list">
            {recentDone.length === 0 ? (
              <div className="done-item">
                <span>还没有已完成或已归档的记录。</span>
              </div>
            ) : (
              recentDone.map((it) => (
                <div key={it.id} className="done-item">
                  <div className="done-item-left">
                    <span className={`split-tag ${it.category}`}>{it.category_label || CAT_LABELS[it.category] || it.category}</span>
                    <span>{it.title}</span>
                  </div>
                  <small className="tabular">{it.created_at}</small>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
