#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dream-house HTML 评分卡报告渲染器

用法（Windows 用 python，macOS/Linux 用 python3）：
  python render_report.py .dream-house/score.json                          # 按 meta.report_title 自动命名
  python render_report.py .dream-house/score.json -o ".dream-house/郑州400万四代宅.html"

输入 JSON 结构见 references/templates.md。
输出为单文件 HTML（内联 CSS/SVG，图片走相对路径，可离线打开与分享）。
"""

import argparse
import base64
import datetime
import html
import json
import math
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dh_common import DEFAULT_MAX_AGE, freshness  # noqa: E402

# 哪些扩展名可以直接 base64 内联进 HTML
INLINE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

# 内联图片的目标体积上限（超过就退回相对路径，避免报告畸大）
INLINE_MAX_BYTES = 460 * 1024

DIMENSIONS = [
    ("location", "地段与通勤"),
    ("price", "价格与性价比"),
    ("quality", "小区品质"),
    ("amenities", "生活配套"),
    ("potential", "板块前景"),
    ("reputation", "开发商与物业口碑"),
    ("risk", "纠纷与交付风险"),
]

RISK_STYLES = {
    "green": ("🟢 无重大风险", "#16a34a"),
    "yellow": ("🟡 有瑕疵需知悉", "#ca8a04"),
    "red": ("🔴 高风险慎入", "#dc2626"),
    "eliminated": ("⛔ 淘汰", "#4b5563"),
}

CONFIDENCE_STYLES = {
    "高": ("✅ 置信度 高", "#16a34a"),
    "中": ("⚠️ 置信度 中", "#ca8a04"),
    "低": ("❓ 置信度 低", "#dc2626"),
}

# 文件名/标题里不允许出现的字符（跨平台安全）
UNSAFE_FILENAME = re.compile(r'[\\/:*?"<>|\n\r\t]')


def esc(s) -> str:
    return html.escape(str(s) if s is not None else "")


def sanitize_title(raw: str, fallback: str = "购房候选对比") -> str:
    """把需求标题清洗成安全的文件名主体，控制在 12 字符以内。"""
    if not raw:
        return fallback
    t = UNSAFE_FILENAME.sub("", str(raw)).strip()
    t = re.sub(r"\s+", "", t)
    t = t.replace("购房评分报告", "").replace("房价报告", "").replace("报告", "")
    return (t or fallback)[:12]


def _split_location(text: str):
    """把位置文本切成「地名短句」+「补充说明」两段。

    "惠济区 · 贾鲁河北岸，地铁 2 号线金达路站约 800 米"
      -> ("惠济区 · 贾鲁河北岸", "，地铁 2 号线金达路站约 800 米")

    地名太长的（超过 18 字还没遇到逗号）就整段作为地名，不再硬切——
    宁可按钮长一点，也不能把地名切一半导致地图搜不到。
    """
    s = (text or "").strip()
    if not s:
        return "", ""
    for sep in ("，", ",", "；", ";"):
        i = s.find(sep)
        if 0 < i <= 18:
            return s[:i].strip(), s[i:]
    return s, ""


def amap_link(name: str, city: str = "", lng=None, lat=None) -> str:
    """高德地图链接：有经纬度用标记点，没有就用关键字搜索。

    末尾的 `callnative=1` 是官方 URI API 的移动端唤起开关：
    手机浏览器/微信里会自动拉起高德 App，没装则落到 web 版，不会白屏；
    桌面端该参数被忽略，正常打开网页版。
    """
    if lng is not None and lat is not None:
        return ("https://uri.amap.com/marker?position={},{}&name={}"
                "&src=dreamhouse&coordinate=gaode&callnative=1"
                .format(lng, lat, urllib.parse.quote(str(name))))
    q = urllib.parse.quote(str(name))
    url = f"https://uri.amap.com/search?keyword={q}&src=dreamhouse&callnative=1"
    if city:
        url += f"&city={urllib.parse.quote(str(city))}"
    return url


def baidu_link(name: str, city: str = "", lng=None, lat=None) -> str:
    """百度地图链接：有经纬度用 marker 页（手机端会唤起百度地图 App）。

    - 百度 marker 的 location 是「纬度,经度」，与高德相反，别弄错；
    - 高德给的是 GCJ-02 坐标，百度需 `coord_type=gcj02`，否则会偏几百米。
    """
    if lng is not None and lat is not None:
        q = urllib.parse.quote(str(name))
        return ("https://api.map.baidu.com/marker?location={},{}&title={}&content={}"
                "&output=html&coord_type=gcj02&src=dreamhouse"
                .format(lat, lng, q, q))
    q = urllib.parse.quote(str(name))
    # 无经纬度时不要用 map.baidu.com/search——那个域名在手机上只开网页、不唤 App。
    # api.map.baidu.com/geocoder 走百度地图的唤起通道，手机能拉起 App，桌面正常落网页。
    addr = urllib.parse.quote((str(city) + str(name)) if city else str(name))
    return ("https://api.map.baidu.com/geocoder?address={}&output=html"
            "&src=dreamhouse&city={}").format(addr, urllib.parse.quote(str(city or "")))


def radar_svg(dimensions: dict, size: int = 240) -> str:
    """生成 7 维雷达图 SVG。

    标签是自由文本（「开发商与物业口碑 12」这类），用 text-anchor=start/end 从圆外起笔
    必然横向溢出 240 画布，被 SVG 视口裁掉（手机上尤其明显）。
    做法：边画边记录每段文字的实际包围盒，最后把 viewBox 扩到刚好装下所有内容。
    图形本身不缩小，CSS 里 .radar svg{max-width:100%} 让窄屏等比缩小。
    """
    cx = cy = size / 2
    radius = size / 2 - 34
    n = len(DIMENSIONS)
    axis_angles = [(-90 + i * 360 / n) * math.pi / 180 for i in range(n)]

    def point(angle, r):
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    # 字号 10px：中文按 10px/字、数字与 ASCII 按 5.6px/字估宽（偏保守，宁可多留白）
    def text_w(s: str) -> float:
        return sum(10.0 if ord(ch) > 127 else 5.6 for ch in s)

    parts = []
    for ratio in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{point(angle, radius * ratio)[0]:.1f},{point(angle, radius * ratio)[1]:.1f}"
                       for angle in axis_angles)
        parts.append(f'<polygon points="{pts}" fill="none" stroke="#e5e7eb" stroke-width="1"/>')

    # 内容边界（先按网格圆算）
    x0, x1 = cx - radius, cx + radius
    y0, y1 = cy - radius, cy + radius

    for (key, label), angle in zip(DIMENSIONS, axis_angles):
        x, y = point(angle, radius)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        lx, ly = point(angle, radius + 22)
        anchor = "middle"
        if abs(math.cos(angle)) > 0.45:
            anchor = "start" if math.cos(angle) > 0 else "end"
        dim = dimensions.get(key, {})
        txt = f'{label} {dim.get("score", "-")}'
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="10" fill="#6b7280" '
                     f'text-anchor="{anchor}" dominant-baseline="middle">{esc(txt)}</text>')

        # 把这段文字的包围盒并入整体边界
        w = text_w(txt)
        if anchor == "start":
            tx0, tx1 = lx, lx + w
        elif anchor == "end":
            tx0, tx1 = lx - w, lx
        else:
            tx0, tx1 = lx - w / 2, lx + w / 2
        x0, x1 = min(x0, tx0), max(x1, tx1)
        y0, y1 = min(y0, ly - 7), max(y1, ly + 7)

    data_pts = []
    for (key, _), angle in zip(DIMENSIONS, axis_angles):
        dim = dimensions.get(key, {})
        score, mx = dim.get("score", 0) or 0, dim.get("max", 1) or 1
        ratio = max(0.0, min(1.0, score / mx))
        x, y = point(angle, radius * ratio)
        data_pts.append(f"{x:.1f},{y:.1f}")
    parts.append(f'<polygon points="{" ".join(data_pts)}" fill="rgba(37,99,235,0.18)" '
                 f'stroke="#2563eb" stroke-width="2"/>')
    for pt in data_pts:
        x, y = pt.split(",")
        parts.append(f'<circle cx="{x}" cy="{y}" r="3" fill="#2563eb"/>')

    pad = 6
    vx, vy = x0 - pad, y0 - pad
    vw, vh = (x1 - x0) + pad * 2, (y1 - y0) + pad * 2
    return (f'<svg viewBox="{vx:.1f} {vy:.1f} {vw:.1f} {vh:.1f}"'
            f' width="{vw:.0f}" height="{vh:.0f}"'
            f' xmlns="http://www.w3.org/2000/svg" role="img" aria-label="七维评分雷达图">'
            f'{"".join(parts)}</svg>')


def score_class(total) -> str:
    if total is None:
        return "score-eliminated"
    if total >= 80:
        return "score-good"
    if total >= 65:
        return "score-mid"
    return "score-bad"


def resolve_image(path: str, base_dir: str) -> str:
    """把图片路径解析成可直接放进 <img src> 的值。

    为了让人可以把 HTML 单独发出去，图片优先 base64 内联成 data URI；
    单张超过 INLINE_MAX_BYTES 或文件不存在时，退回原本的相对路径。
    注意：只用一份 data URI（不做 href 副本），否则体积直接翻倍。
    """
    if path.startswith(("http://", "https://", "data:")):
        return path
    full = os.path.normpath(os.path.join(base_dir, path))
    ext = os.path.splitext(full)[1].lower()
    if ext in INLINE_EXT and os.path.exists(full) and os.path.getsize(full) <= INLINE_MAX_BYTES:
        try:
            with open(full, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            mime = {".png": "image/png", ".webp": "image/webp",
                    ".gif": "image/gif"}.get(ext, "image/jpeg")
            return f"data:{mime};base64,{b64}"
        except Exception:
            pass
    return path


def _dedupe_captions(images: list, proj_name: str = "") -> list:
    """让同一张卡片里的图注互相可区分。

    两个问题会同时处理：
    1. 楼盘名已经写在卡片标题里，图注再重复一遍「XX效果图」是噪音，直接去掉前缀；
    2. 同面积的不同布局（如两个 148㎡）图注完全一样，加 ①②③ 区分，
       避免读者以为同一张图被贴了两遍。
    """
    # 1) 去掉与楼盘名重复的前缀（归一化后比较，兼容「纬地·泊萃」与「纬地泊萃」）
    bare = re.sub(r"[·\s\-—_]", "", proj_name or "")
    out = []
    for img in images:
        cap = (img.get("caption") or "").strip()
        if bare and cap:
            cap_bare = re.sub(r"[·\s\-—_]", "", cap)
            if cap_bare.startswith(bare) and len(cap_bare) > len(bare):
                # 切掉原名部分（按原字符串长度估算，保留「效果图/样板间/实景图」等尾巴）
                tail = cap_bare[len(bare):]
                if tail in ("效果图", "样板间", "实景图", "户型图", "小区图", "区位图"):
                    cap = tail
                elif cap.startswith(proj_name):
                    cap = cap[len(proj_name):].lstrip("·-— ")
        out.append(dict(img, caption=cap))

    # 1.5) 只剩「效果图」时补上「小区」，与「样板间」区分开
    for img in out:
        if img.get("caption") == "效果图":
            img["caption"] = "小区效果图"

    # 2) 同名图注加序号
    counts = {}
    for img in out:
        c = img.get("caption") or ""
        counts[c] = counts.get(c, 0) + 1
    seen = {}
    for img in out:
        c = img.get("caption") or ""
        if c and counts.get(c, 0) > 1:
            seen[c] = seen.get(c, 0) + 1
            circle = "①②③④⑤⑥⑦⑧⑨⑩"
            idx = seen[c] - 1
            img["caption"] = f"{c} {circle[idx] if idx < len(circle) else idx + 1}"
    return out


def _refresh_caption_freshness(images: list, p: dict) -> list:
    """渲染时重新校验图注里得房率的时效。

    图注是 attach_images.py 阶段拼好写进 score.json 的，那一刻时效是对的。
    但报告可能在几周后重新渲染一次——如果只在生成阶段校验，
    图注会一直显示成「刚查过」的样子，又变回无声过期。
    这里按当前日期重算一遍，把旧的时效括注换成新的。

    只处理带「得房率」的图注；纯文字图注（样板间/效果图）原样返回。
    """
    out = []
    for img in images:
        cap = img.get("caption") or ""
        if "得房率" not in cap:
            out.append(img)
            continue
        # 先把尾部序号（①②③…）摘出来，最后再接回去：
        # 下面的替换会把「得房率 …」一路吃到行尾，不摘出来序号就没了
        seq_m = re.search(r"\s*([①②③④⑤⑥⑦⑧⑨⑩]|\s\d{1,2})\s*$", cap)
        seq = seq_m.group(1) if seq_m else ""
        if seq_m:
            cap = cap[:seq_m.start()].rstrip()
        # 去掉 attach 阶段拼上去的时效括注（「（…核验，距今…）」或「（未标日期）」）
        base = re.sub(r"（[^）]*核验[^）]*）|（未标[注日]*期?[^）]*）", "", cap).strip()
        base = base.rstrip("⚠️").strip()

        m = re.search(r"建面\s*([\d.]+)", base)
        if not m:
            out.append(dict(img, caption=f"{base} {seq}".strip() if seq else base))
            continue
        area = m.group(1).split(".")[0]

        ratio, state = _ratio_for_render(p, area)
        if not ratio:
            out.append(img)
            continue

        if state in ("stale", "unknowndate"):
            new_cap = re.sub(r"得房率\s.*$", f"得房率 {ratio} ⚠️", base)
        else:
            new_cap = re.sub(r"得房率\s.*$", f"得房率 {ratio}", base)
        if seq:
            new_cap = f"{new_cap} {seq}"
        out.append(dict(img, caption=new_cap))
    return out


def _ratio_for_render(p: dict, area: str):
    """渲染阶段的得房率取值，与 attach_images.ratio_for 同一套优先级。

    这里不 import attach_images，是为了让渲染器能单独运行
    （用户常常只重渲染、不重跑图片挂载）。
    """
    for key in ("ratios", "ratio_by_area"):
        table = p.get(key) or {}
        if not isinstance(table, dict):
            continue
        raw = table.get(area) or table.get(str(area))
        if raw is None:
            continue
        if isinstance(raw, dict):
            val = raw.get("v") or raw.get("value") or ""
            date = raw.get("date") or p.get("ratio_checked_at") or ""
        else:
            val, date = str(raw), p.get("ratio_checked_at") or ""
        if not val:
            continue
        state, hint = freshness(date, short=True)
        return (f"{val}{hint}" if state != "ok" else val), state

    mu = p.get("main_unit") or {}
    if isinstance(mu, dict) and mu.get("ratio"):
        mu_name = str(mu.get("name") or mu.get("area") or "")
        if area and area in mu_name:
            date = mu.get("ratio_checked_at") or p.get("ratio_checked_at") or ""
            state, hint = freshness(date, short=True)
            ratio = str(mu["ratio"])
            return (f"{ratio}{hint}" if state != "ok" else ratio), state
    return "", "none"


def render_gallery(p: dict, base_dir: str = ".") -> str:
    """户型图 / 样板间图 / 小区图，分两组排版。

    字段：images=[{path, caption, source, kind}]
    - 户型图是竖长条，单独一组，按原始比例完整显示
    - 样板间/小区图统一 4:3 裁切，视觉整齐
    - 点击任意一张，用内置灯箱放大（不额外存一份 base64）
    """
    images = p.get("images") or []
    if not images:
        return ""

    # 顺序要紧：先刷时效（此时图注还没编号），再去重编号。
    # 反过来的话，刷新用的「得房率 …$」正则会连 ①② 一起吃掉，
    # 两个不同布局的图注会变回一模一样。
    images = _refresh_caption_freshness(images, p)
    images = _dedupe_captions(images, p.get("name") or "")

    # 户型图按面积升序排列，方便读者横向对比「小面积得房率低」这个关键判断
    def _area_key(img):
        m = re.search(r"建面\s*([\d.]+)", img.get("caption") or "")
        return float(m.group(1)) if m else 9999.0
    images = sorted(images, key=_area_key)


    plans, shots = [], []
    for img in images:
        path = img.get("path") or img.get("url") or ""
        if not path:
            continue
        caption = img.get("caption") or ""
        source = img.get("source") or ""
        kind = img.get("kind") or ""
        is_plan = kind in ("户型", "plan", "huxing") or "户型" in caption

        note = ""
        if kind in ("样板间", "sample", "showroom") or "样板" in caption:
            note = '<span class="img-note">样板间为展示效果，交付以合同为准</span>'

        meta_bits = [x for x in (esc(source), note) if x]
        meta_line = ("<br><span class='img-src'>" + " · ".join(meta_bits) + "</span>") if meta_bits else ""
        src = resolve_image(path, base_dir)
        fig = (
            f'<figure class="shot{" shot-plan" if is_plan else ""}">'
            f'<img src="{esc(src)}" alt="{esc(caption or p.get("name", ""))}" '
            f'loading="lazy" onclick="dhZoom(this)" title="点击查看大图">'
            f'<figcaption>{esc(caption)}{meta_line}</figcaption>'
            f'</figure>')
        (plans if is_plan else shots).append(fig)

    parts = []
    if plans:
        parts.append(
            '<div class="gallery-block"><div class="gallery-title">户型图 '
            '<span class="gallery-hint">点击任一张看大图</span></div>'
            f'<div class="gallery gallery-plan">{"".join(plans)}</div></div>')
    if shots:
        parts.append(
            '<div class="gallery-block"><div class="gallery-title">样板间 / 小区实景</div>'
            f'<div class="gallery gallery-shot">{"".join(shots)}</div></div>')
    return "".join(parts)


def _ratio_freshness(date_str, max_age: int = DEFAULT_MAX_AGE):
    """得房率的时效判断。返回 (是否新鲜, 追加提示)。

    得房率受地方赠送政策、户型调整、开发商口径影响，会失效；
    房价是 30 天红线，得房率给到 90 天（政策本身的红线周期）。
    具体解析与文案统一放在 dh_common，避免这里和图注脚本各说一套。
    """
    state, hint = freshness(date_str, max_age=max_age)
    return state == "ok", hint


def render_card(p: dict, city: str = "", base_dir: str = ".") -> str:
    eliminated = p.get("eliminated") or p.get("risk_level") == "eliminated"
    risk_label, risk_color = RISK_STYLES.get(p.get("risk_level", "green"), RISK_STYLES["green"])
    conf_label, conf_color = CONFIDENCE_STYLES.get(p.get("confidence", "中"), CONFIDENCE_STYLES["中"])

    if eliminated:
        score_html = '<div class="score score-eliminated">⛔</div>'
    else:
        total = p.get("total_score")
        score_html = f'<div class="score {score_class(total)}">{esc(total)}<span class="score-max">/100</span></div>'

    dim_rows = []
    for key, label in DIMENSIONS:
        dim = p.get("dimensions", {}).get(key, {})
        score = dim.get("score", "-")
        mx = dim.get("max", "")
        reason = dim.get("reason", "")
        pct = ""
        if isinstance(score, (int, float)) and mx:
            width = max(0, min(100, score / mx * 100))
            pct = (f'<div class="bar"><div class="bar-fill" style="width:{width:.0f}%"></div></div>')
        dim_rows.append(
            f'<tr><td class="dim-name">{esc(label)}</td>'
            f'<td class="dim-score">{esc(score)}/{esc(mx)}</td>'
            f'<td class="dim-bar">{pct}</td>'
            f'<td class="dim-reason">{esc(reason)}</td></tr>')

    pros = "".join(f"<li>{esc(x)}</li>" for x in p.get("pros", []))
    cons = "".join(f"<li>{esc(x)}</li>" for x in p.get("cons", []))
    risk_notes = "".join(f"<li>{esc(x)}</li>" for x in p.get("risk_notes", []))
    sources = "".join(
        f'<li><a href="{esc(s.get("url", "#"))}" target="_blank" rel="noopener">{esc(s.get("title", "来源"))}</a>'
        f' <span class="src-date">{esc(s.get("date", ""))}</span></li>'
        for s in p.get("sources", []))

    if eliminated and p.get("eliminate_reason"):
        eliminate_reason_html = (f'<div class="eliminate-reason"><strong>淘汰原因：</strong>'
                                 f'{esc(p["eliminate_reason"])}</div>')
    else:
        eliminate_reason_html = ""

    radar = radar_svg(p.get("dimensions", {})) if not eliminated else ""

    # ---- 位置 + 地图 ----
    # 只把「惠济区 · 贾鲁河北岸」这个地名短句做成可点入口，
    # 逗号后的补充说明（地铁距离、商圈等）保持纯文本，避免整行变成一个大按钮。
    loc_text = p.get("location") or p.get("subtitle", "")
    a_url = p.get("amap_url") or amap_link(p.get("map_keyword") or p.get("name", ""), city,
                                           p.get("lng"), p.get("lat"))
    b_url = p.get("baidu_url") or baidu_link(p.get("map_keyword") or p.get("name", ""), city,
                                             p.get("lng"), p.get("lat"))
    if loc_text or a_url:
        loc_head, loc_rest = _split_location(loc_text)
        # 无边框、无底色的纯文字入口：定位图标在文字左侧，整段地名可点
        location_html = (
            '<div class="kv"><span class="kv-k">位置</span><span class="kv-v">'
            f'<button type="button" class="loc-btn" data-name="{esc(loc_head)}"'
            f' data-amap="{esc(a_url)}" data-baidu="{esc(b_url)}"'
            f' aria-label="在地图中查看：{esc(loc_head)}" title="点击选择高德 / 百度地图">'
            '<svg class="loc-ico" viewBox="0 0 24 24" width="12" height="12" fill="none"'
            ' stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"'
            ' aria-hidden="true">'
            '<path d="M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11z"/>'
            '<circle cx="12" cy="10" r="2.6"/></svg>'
            f'<span class="loc-text">{esc(loc_head)}</span>'
            f'</button>'
            f'{loc_rest}'
            '</span></div>'
        )
    else:
        location_html = ""

    # ---- 主力户型 ----
    # 得房率是强时效信息，渲染时校验核验日期：过期就在卡片上直接标出来，
    # 不能让一个 200 天前的数字看起来和今天核验的一样新。
    unit_html = ""
    unit_stale = False
    main_unit = p.get("main_unit") or p.get("unit_type")
    if main_unit:
        if isinstance(main_unit, dict):
            unit_title = main_unit.get("name") or main_unit.get("area") or ""
            unit_desc = main_unit.get("desc") or ""
            unit_ratio = main_unit.get("ratio") or ""
            parts = [str(unit_title)]
            if unit_desc:
                parts.append(str(unit_desc))
            if unit_ratio:
                fresh, note = _ratio_freshness(
                    main_unit.get("ratio_checked_at") or p.get("ratio_checked_at"))
                parts.append(f"得房率 {unit_ratio}")
                if note:
                    parts.append(note)
                if not fresh:
                    unit_stale = True
            unit_text = " ｜ ".join(x for x in parts if x)
        else:
            unit_text = str(main_unit)
        stale_cls = " kv-stale" if unit_stale else ""
        unit_html = (f'<div class="kv{stale_cls}"><span class="kv-k">主力户型</span>'
                     f'<span class="kv-v">{esc(unit_text)}</span></div>')

    gallery_html = render_gallery(p, base_dir)

    return f"""
<section class="card {'card-eliminated' if eliminated else ''}">
  <div class="card-head">
    <div>
      <h2>{esc(p.get('name', ''))}</h2>
      <div class="subtitle">{esc(p.get('subtitle', ''))}</div>
    </div>
    {score_html}
  </div>
  <div class="badges">
    <span class="badge" style="color:{risk_color};border-color:{risk_color}">{risk_label}</span>
    <span class="badge" style="color:{conf_color};border-color:{conf_color}">{conf_label}</span>
    <span class="badge badge-plain">{esc(p.get('price', ''))}</span>
  </div>
  <p class="one-liner">{esc(p.get('one_liner', ''))}</p>
  {location_html}
  {unit_html}
  {gallery_html}
  {eliminate_reason_html}
  <div class="card-body">
    <div class="radar">{radar}</div>
    <table class="dim-table">
      <thead><tr><th>维度</th><th>得分</th><th></th><th>打分理由</th></tr></thead>
      <tbody>{''.join(dim_rows)}</tbody>
    </table>
  </div>
  <div class="cols">
    <div><h3>优点</h3><ul class="pros">{pros}</ul></div>
    <div><h3>缺点</h3><ul class="cons">{cons}</ul></div>
    <div><h3>风险排查</h3><ul>{risk_notes}</ul></div>
  </div>
  <details><summary>数据来源（{len(p.get('sources', []))} 条）</summary><ul class="sources">{sources}</ul></details>
</section>"""


def render(data: dict, template: str, base_dir: str = ".") -> str:
    meta = data.get("meta", {})
    props = data.get("properties", [])
    city = meta.get("city", "")
    title = sanitize_title(meta.get("report_title") or "", fallback=f"{city}购房候选对比" if city else "购房候选对比")

    props_sorted = sorted(props, key=lambda x: (x.get("eliminated") or x.get("risk_level") == "eliminated",
                                                -(x.get("total_score") or 0)))
    cards = "\n".join(render_card(p, city, base_dir) for p in props_sorted)

    out = template
    out = out.replace("{{report_title}}", esc(title))
    out = out.replace("{{city}}", esc(city))
    out = out.replace("{{generated_at}}", esc(meta.get("generated_at", "")))
    out = out.replace("{{buyer_summary}}", esc(meta.get("buyer_summary", "")))
    out = out.replace("{{data_coverage}}", esc(meta.get("data_coverage", "")))
    out = out.replace("{{total_count}}", str(len(props)))
    out = out.replace("{{cards}}", cards)
    return out


def default_output_path(data: dict, base_dir: str = "") -> str:
    """默认输出到输入文件所在目录（通常就是 .dream-house/）。

    早期版本写死 ".dream-house/<标题>.html"，在 .dream-house 目录里运行时
    会产出 .dream-house/.dream-house/xxx.html 的嵌套目录，这里改成跟随输入位置。
    """
    meta = data.get("meta", {})
    city = meta.get("city", "")
    title = sanitize_title(meta.get("report_title") or "", fallback=f"{city}购房候选对比" if city else "购房候选对比")
    folder = base_dir or ".dream-house"
    return os.path.join(folder, f"{title}.html")


def main():
    parser = argparse.ArgumentParser(description="dream-house HTML 评分卡报告渲染器")
    parser.add_argument("input", help="评分数据 JSON 文件路径（建议 .dream-house/score.json）")
    parser.add_argument("--output", "-o",
                        help="输出 HTML 路径；不传则按 meta.report_title 自动命名为 .dream-house/<标题>.html")
    parser.add_argument("--template", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                           "..", "assets", "report_template.html"),
                        help="HTML 模板路径（默认 assets/report_template.html）")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    with open(args.template, encoding="utf-8") as f:
        template = f.read()

    # 缺省补时间戳
    meta = data.setdefault("meta", {})
    meta.setdefault("generated_at", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))

    # 图片路径（如 images/XX/huxing-1.jpg）相对输入 JSON 所在目录解析，
    # 这样无论 HTML 输出到哪，都能找到源图并内联进去。
    base_dir = os.path.dirname(os.path.abspath(args.input))

    output = args.output or default_output_path(data, base_dir)
    out = render(data, template, base_dir)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        f.write(out)
    inlined = out.count("data:image/")
    size_mb = os.path.getsize(output) / 1024 / 1024
    print(f"报告已生成: {os.path.abspath(output)}")
    print(f"内联图片 {inlined} 张，文件 {size_mb:.1f} MB（单文件可直接发出去）")


if __name__ == "__main__":
    main()
