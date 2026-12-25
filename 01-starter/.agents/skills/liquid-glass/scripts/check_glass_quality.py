#!/usr/bin/env python3
"""
VibeCoding Liquid Glass 技能包质量自检脚本
用法：python scripts/check_glass_quality.py <HTML或CSS文件路径> [附加CSS路径...]
检查目标页面或样式表是否满足液态玻璃质感的 6 项核心要求，并输出中文质检回执。
"""

import os
import re
import sys
from pathlib import Path


def read_combined_content(paths):
    combined = []
    loaded_files = []
    for raw_path in paths:
        p = Path(raw_path).resolve()
        if not p.exists():
            print(f"[警告] 未找到文件：{p}")
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        combined.append(text)
        loaded_files.append(str(p))

        # 若为 HTML 且引用了本地相对路径 CSS，自动一并纳入核查
        if p.suffix.lower() in {".html", ".htm"}:
            for href in re.findall(r'<link[^>]+href=["\']([^"\']+\.css)["\']', text, flags=re.I):
                if not href.startswith(("http://", "https://", "//")):
                    css_path = (p.parent / href).resolve()
                    if css_path.exists() and str(css_path) not in loaded_files:
                        combined.append(css_path.read_text(encoding="utf-8", errors="ignore"))
                        loaded_files.append(str(css_path))
    return "\n".join(combined), loaded_files


def run_checks(content):
    checks = []

    # 1. 底景透射层
    has_ambient = bool(
        re.search(r"radial-gradient|linear-gradient|lg-ambient-canvas", content, flags=re.I)
    )
    checks.append((
        "底景透射层",
        has_ambient,
        "已检测到流光或渐变底景，玻璃材质有景可透" if has_ambient else "未检测到渐变或流光底景，玻璃易发灰发平"
    ))

    # 2. 高饱和毛玻璃
    has_blur = bool(re.search(r"backdrop-filter\s*:[^;]*blur\(", content, flags=re.I))
    sat_match = re.search(r"saturate\(\s*(\d+)%", content, flags=re.I)
    sat_ok = has_blur and (sat_match is not None and int(sat_match.group(1)) >= 160)
    checks.append((
        "高饱和毛玻璃",
        sat_ok,
        f"已启用 backdrop-filter 模糊并搭配 saturate({sat_match.group(1)}%)" if sat_ok
        else "建议同时启用 backdrop-filter: blur() 与 saturate(>=160%) 以提升通透感"
    ))

    # 3. 镜面高光内描边
    has_rim = bool(re.search(r"inset\s+0\s+1(?:\.\d+)?px", content, flags=re.I))
    checks.append((
        "镜面高光描边",
        has_rim,
        "已包含顶部镜面内高光描边（inset）" if has_rim else "缺少顶部镜面内高光（inset），建议补充以体现玻璃厚度"
    ))

    # 4. 浏览器降级保护
    has_fallback = bool(re.search(r"@supports\s+not\s*\([^)]*backdrop-filter", content, flags=re.I))
    checks.append((
        "降级兜底保护",
        has_fallback,
        "已内置 @supports not (backdrop-filter) 降级样式" if has_fallback else "缺少 @supports 降级保护，老旧浏览器可能显示透明过头"
    ))

    # 5. 无障碍减动效保护
    has_reduced_motion = bool(re.search(r"prefers-reduced-motion", content, flags=re.I))
    checks.append((
        "无障碍减动效",
        has_reduced_motion,
        "已尊重系统 prefers-reduced-motion 偏好" if has_reduced_motion else "缺少 prefers-reduced-motion 保护规则"
    ))

    # 6. 动态高光或明暗自适应支持
    has_adaptive = bool(re.search(r"data-lg-specular|data-theme|prefers-color-scheme", content, flags=re.I))
    checks.append((
        "动态高光/明暗适配",
        has_adaptive,
        "已支持指针高光随动或明暗主题自适应" if has_adaptive else "建议增加动态高光属性或深浅主题变量"
    ))

    return checks


def main():
    if len(sys.argv) < 2:
        print("用法：python check_glass_quality.py <HTML或CSS路径>")
        sys.exit(2)

    content, loaded = read_combined_content(sys.argv[1:])
    if not loaded:
        print("[错误] 未能读取任何目标文件。")
        sys.exit(1)

    checks = run_checks(content)
    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)

    print("========== 【Liquid Glass 质检回执】 ==========")
    print(f"核查文件数：{len(loaded)}")
    for name, ok, detail in checks:
        tag = "[通过]" if ok else "[待补]"
        print(f"  {tag} {name}：{detail}")
    print(f"综合结论：{passed}/{total} 项通过")
    print("==============================================")

    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
