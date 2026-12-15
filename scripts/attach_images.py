#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 images/manifest.json 里的图片挂到 score.json 的 properties 上。

户型图会自动带上**该户型自身的得房率**（来自 RATIO 表），这是四代宅最关键的决策信息——
项目宣传的「最高得房率」往往只对应某一两个大户型，主力小户型差距很大。

用法：
  python attach_images.py .dream-house/score.json .dream-house/images/manifest.json
"""

import json
import os
import re
import sys

# 各项目不同面积段的得房率口径（来源见 .dream-house/research.md 与贝壳楼盘页）
RATIO = {
    "纬地泊萃":          {"110": "约 106%", "128": "130%-154%", "143": "约 154%"},
    "台隆龙湖九曲云璟":  {"103": "约 145%", "110": "约 145%", "128": "约 145%",
                          "129": "约 145%", "139": "约 145%", "176": "约 145%"},
    "金投豫发璞园":      {"149": "约 120%-140%", "175": "约 120%-140%",
                          "176": "约 120%-140%", "230": "最高 160%", "236": "最高 160%"},
    "华瑞珑樾天境":      {"143": "约 120%（赠送 45㎡，其中约 36㎡ 在室内）",
                          "168": "约 120%", "180": "约 120%"},
    "越秀金水云启":      {"108": "约 105%", "129": "127%", "149": "122%", "189": "最高 130%"},
    "中海峯境叁號院":    {"173": "约 130%-135%", "177": "约 130%-135%", "186": "约 130%-135%",
                          "205": "约 130%-135%", "249": "约 130%-135%"},
    "保利山水和颂":      {"108": "约 121%", "124": "121%-127%", "125": "121%-127%",
                          "143": "111%-113%", "148": "111%-127%", "165": "最高 133%"},
    "通派龙湖御潮云上":  {"126": "约 130%（最高 136%）", "139": "约 140%", "176": "约 140%"},
    "金茂璞逸缦湖":      {"143": "约 130%", "169": "约 130%", "199": "约 130%"},
    "万祥紫境":          {"139": "120%-136%", "159": "120%-136%", "179": "120%-136%"},
}

ROOMS = re.compile(r"(\d室\d厅\d卫)")
AREA = re.compile(r"建面\s*(\d+)\s*㎡")


def norm(s: str) -> str:
    """去掉间隔号/空格/横线，便于「纬地·泊萃」和「纬地泊萃」互相匹配。"""
    return re.sub(r"[·\s\-—_]", "", s or "")


def build_caption(name: str, raw: str) -> str:
    """生成「4室2厅2卫 · 建面 128㎡　得房率 130%-154%」这种图注。"""
    rooms = ROOMS.search(raw)
    area = AREA.search(raw)
    if not area:
        # 有些 caption 只有面积，如「建面 128m²」
        area = re.search(r"(\d+)\s*m", raw)
    if not (rooms and area):
        return raw

    a = area.group(1)
    cap = f"{rooms.group(1)} · 建面 {a}㎡"
    ratio = RATIO.get(name, {}).get(a)
    if ratio:
        cap += f"　得房率 {ratio}"
    return cap


def main():
    score_path = sys.argv[1] if len(sys.argv) > 1 else ".dream-house/score.json"
    man_path = sys.argv[2] if len(sys.argv) > 2 else ".dream-house/images/manifest.json"

    score = json.load(open(score_path, encoding="utf-8"))
    man = json.load(open(man_path, encoding="utf-8"))
    by_norm = {norm(k): v for k, v in man.items()}

    matched, missing = 0, []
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
                i = dict(i, caption=build_caption(name, i["caption"]))
            fixed.append(i)
        p["images"] = fixed
        matched += 1

    json.dump(score, open(score_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"已挂图 {matched}/{len(score['properties'])} 个楼盘")
    if missing:
        print("未匹配:", missing)
    for p in score["properties"]:
        n = len(p.get("images", []))
        kinds = {}
        for i in p.get("images", []):
            kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
        print(f"  {p['name']}: {n} 张 {kinds}")


if __name__ == "__main__":
    main()
