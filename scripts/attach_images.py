#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 images/manifest.json 里的图片挂到 score.json 的 properties 上。

**本脚本不存任何得房率数据**。得房率是强时效信息（政策口径、赠送面积认定、
开发商宣传话术都会变），必须由调研环节实时获取后写进 score.json，
这里只做「图片 → 卡片」的机械挂载和图注拼接。

得房率的来源与写法见 SKILL.md「得房率数据规范」。简要说：

- score.json 里每个楼盘可带 `ratios` 字段：{"110": {"v": "约 106%", "src": "...", "date": "2026-12-11"}}
- 也可只给楼盘级 `ratio_checked_at`（整盘统一的核验日期）
- 图注只拼接「已核验且在有效期内」的值；过期或缺失就只写面积，并标注「待核验」

用法：
  python attach_images.py .dream-house/score.json .dream-house/images/manifest.json

可选参数：
  --max-age 90   得房率超过多少天视为过期（默认 90 天，得房率随政策/户型调整）
  --strict       过期就直接不显示（默认过期仍显示但标注「数据超过 N 天」）
"""

import argparse
import datetime
import json
import re
import sys

ROOMS = re.compile(r"(\d室\d厅\d卫)")
AREA = re.compile(r"建面\s*(\d+)\s*㎡")

# 得房率的有效窗口：四代宅的赠送口径受地方政策影响，政策一变数字就失效。
# 90 天是个保守值——比房价的 30 天宽松（得房率不会天天变），
# 但比政策本身的 90 天同步，避免拿旧口径当现行标准。
DEFAULT_MAX_AGE = 90


def norm(s: str) -> str:
    """去掉间隔号/空格/横线，便于「纬地·泊萃」和「纬地泊萃」互相匹配。"""
    return re.sub(r"[·\s\-—_]", "", s or "")


def _parse_date(s: str):
    """宽松解析 YYYY-MM-DD / YYYY/MM/DD / YYYY-MM。失败返回 None。"""
    if not s:
        return None
    s = str(s).strip().replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def ratio_for(prop: dict, area: str, today=None, max_age: int = DEFAULT_MAX_AGE):
    """取该户型的得房率及其时效状态。

    返回 (文本, 状态)，状态取值：
      - "ok"      在有效期内，正常展示
      - "stale"   超过 max_age 天，展示但明确标注
      - "none"    没有数据

    数据来源优先级：
      1. prop["ratios"][面积]["v"]      —— 最精确，逐户型
      2. prop["ratio_by_area"][面积]    —— 简写形式，值为字符串
      3. prop["main_unit"]["ratio"]     —— 兜底，但只在面积与主力户型一致时用，
                                          否则会把「128㎡ 的 154%」错标到 110㎡ 上
    """
    today = today or datetime.date.today()

    # ---- 1/2. 逐户型数据 ----
    for key in ("ratios", "ratio_by_area"):
        table = prop.get(key) or {}
        if not isinstance(table, dict):
            continue
        raw = table.get(area) or table.get(str(area))
        if raw is None:
            continue
        if isinstance(raw, dict):
            val = raw.get("v") or raw.get("value") or ""
            src = raw.get("src") or raw.get("source") or ""
            date = raw.get("date") or prop.get("ratio_checked_at") or ""
        else:
            val, src, date = str(raw), "", prop.get("ratio_checked_at") or ""
        if not val:
            continue
        d = _parse_date(date)
        if d is None:
            # 有值但没日期 —— 无法判断时效，按「待核验」处理，不假装可信
            return f"{val}（未标注核验日期）", "unknowndate"
        age = (today - d).days
        if age > max_age:
            return f"{val}（{d.isoformat()} 核验，已 {age} 天）", "stale"
        return val, "ok"

    # ---- 3. 主力户型兜底：只有面积对得上才敢用 ----
    mu = prop.get("main_unit") or {}
    if isinstance(mu, dict) and mu.get("ratio"):
        mu_name = str(mu.get("name") or mu.get("area") or "")
        if area and area in mu_name:
            d = _parse_date(mu.get("ratio_checked_at") or prop.get("ratio_checked_at") or "")
            if d is None:
                return f'{mu["ratio"]}（未标注核验日期）', "unknowndate"
            age = (today - d).days
            if age > max_age:
                return f'{mu["ratio"]}（{d.isoformat()} 核验，已 {age} 天）', "stale"
            return str(mu["ratio"]), "ok"

    return "", "none"


def build_caption(prop: dict, raw: str, today=None, max_age: int = DEFAULT_MAX_AGE):
    """生成图注：「4室2厅2卫 · 建面 128㎡　得房率 130%-154%」。

    拿不到有效得房率时，只写面积并标注「得房率待核验」——
    宁可留白，也不能拿别的面积段的数字顶上。
    """
    name = prop.get("name", "")
    rooms = ROOMS.search(raw)
    area = AREA.search(raw)
    if not area:
        area = re.search(r"(\d+)\s*m", raw)
    if not (rooms and area):
        return raw

    a = area.group(1)
    cap = f"{rooms.group(1)} · 建面 {a}㎡"

    ratio, state = ratio_for(prop, a, today=today, max_age=max_age)
    if ratio:
        cap += f"　得房率 {ratio}"
        if state in ("stale", "unknowndate"):
            cap += " ⚠️"
    else:
        cap += "　得房率待核验"

    return cap


def main():
    ap = argparse.ArgumentParser(description="把图片清单挂到 score.json")
    ap.add_argument("score", nargs="?", default=".dream-house/score.json")
    ap.add_argument("manifest", nargs="?", default=".dream-house/images/manifest.json")
    ap.add_argument("--max-age", type=int, default=DEFAULT_MAX_AGE,
                    help=f"得房率有效天数，超过则标注为过期（默认 {DEFAULT_MAX_AGE}）")
    args = ap.parse_args()

    score = json.load(open(args.score, encoding="utf-8"))
    man = json.load(open(args.manifest, encoding="utf-8"))
    by_norm = {norm(k): v for k, v in man.items()}
    today = datetime.date.today()

    matched, missing = 0, []
    stale_notes = []

    for p in score["properties"]:
        name = p["name"]
        imgs = by_norm.get(norm(name))
        if imgs is None:
            for k, v in by_norm.items():
                if norm(name) in k or k in norm(name):
                    imgs = v
                    break
        if imgs is None:
            missing.append(name)
            continue

        fixed = []
        for i in imgs:
            if i["kind"] == "户型":
                i = dict(i, caption=build_caption(p, i["caption"], today=today,
                                                  max_age=args.max_age))
                if "待核验" in i["caption"]:
                    stale_notes.append(f"{name}: {i['caption']}")
                elif "⚠️" in i["caption"]:
                    stale_notes.append(f"{name}: {i['caption']}")
            fixed.append(i)
        p["images"] = fixed
        matched += 1

    json.dump(score, open(args.score, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"已挂图 {matched}/{len(score['properties'])} 个楼盘")
    if missing:
        print("未匹配:", missing)

    for p in score["properties"]:
        n = len(p.get("images", []))
        kinds = {}
        for i in p.get("images", []):
            kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
        print(f"  {p['name']}: {n} 张 {kinds}")

    if stale_notes:
        print(f"\n⚠️  以下户型得房率缺少有效数据（报告中已如实标注，未用其他面积段顶替）：")
        for s in stale_notes:
            print("   ", s)


if __name__ == "__main__":
    main()
