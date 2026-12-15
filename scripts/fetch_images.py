#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从贝壳新房详情页抓取户型图 / 样板间图 / 效果图（小区图）。

只读公开页面，不需要登录。贝壳的「相册」子页需要登录，但**详情页本身**
已经内嵌了户型图与样板间缩略图，足够用于决策参考。

用法：
  python fetch_images.py --city zz --out .dream-house/images \
      "纬地泊萃=https://zz.fang.ke.com/loupan/p_xxxx/" ...

或者传一个项目名→URL 的映射文件（每行 `名称 URL`）。
"""

import argparse
import json
import os
import re
import sys
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 贝壳图片 CDN 的缩放参数：!m_fill,w_1000,l_fbk  →  换成更大的宽度
SIZE_FIX = re.compile(r"!m_fill,[^\"']*$")


def http_get(url: str, timeout: int = 25, referer: str = "") -> bytes:
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def big(url: str, width: int = 800) -> str:
    """把贝壳 CDN 的图片参数换成分辨率更高的一档。

    宽度说明（贝壳 CDN 只认 690 / 800 / 1000 等几档）：
    - 690  ：户型图默认档，25-60KB，卡片内看布局足够
    - 800  ：实景/样板间用，200-300KB，内联进 HTML 后仍可接受
    - 1000 ：最清晰，但单张可达 600KB，全部内联会让报告膨胀到 13MB+
    为了「单文件可直接发出去」，默认取 800；需要印刷级清晰度再手动调 1000。
    """
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    return SIZE_FIX.sub(f"!m_fill,w_{width},l_fbk", url)


def parse_detail(html: str) -> dict:
    """从楼盘详情页抽出三类图：户型图 / 样板间 / 效果图（当小区图用）。"""
    out = {"huxing": [], "sample": [], "render": [], "name": ""}

    t = re.search(r"<title>【([^】]+)】", html)
    if t:
        out["name"] = t.group(1).strip()

    # ---- 户型图：<img alt="XX3室2厅2卫户型图" title="XX--建面 103m²" src="...hdic-frame/..."> ----
    for m in re.finditer(
            r'<img[^>]*?alt="([^"]*?户型图)"[^>]*?title="([^"]*?)"[^>]*?src="([^"]+)"', html):
        alt, title, src = m.group(1), m.group(2), m.group(3)
        area = ""
        am = re.search(r"建面\s*([\d.]+)\s*m", title)
        if am:
            area = am.group(1)
        rooms = ""
        rm = re.search(r"(\d室\d厅\d卫)", alt)
        if rm:
            rooms = rm.group(1)
        out["huxing"].append({
            "url": big(src),
            "caption": " ".join(x for x in (rooms, f"建面 {area}㎡" if area else "") if x),
            "kind": "户型",
        })

    # ---- 样板间 / 效果图：<div title="样板间" ...></div><img ... src="..."> ----
    for m in re.finditer(
            r'title="(样板间|效果图|实景图|区位)"[^>]*>\s*</div>\s*<img[^>]*?(?:data-img|src)="([^"]+)"', html):
        kind_raw, src = m.group(1), m.group(2)
        if kind_raw == "区位":
            continue
        kind = "样板间" if kind_raw == "样板间" else "小区"
        out["sample" if kind == "样板间" else "render"].append({
            "url": big(src),
            "caption": f"{out['name']}{kind_raw}" if out["name"] else kind_raw,
            "kind": kind,
        })

    # ---- 兜底：ld+json 里的 image 列表常含样板间/效果图 ----
    if not out["sample"] and not out["render"]:
        for m in re.finditer(r'"image":"([^"]+)"', html):
            for u in m.group(1).split(","):
                u = u.strip()
                if u.startswith("http"):
                    out["render"].append({"url": big(u), "caption": f"{out['name']}效果图", "kind": "小区"})

    # 去重
    for k in ("huxing", "sample", "render"):
        seen, uniq = set(), []
        for it in out[k]:
            if it["url"] in seen:
                continue
            seen.add(it["url"])
            uniq.append(it)
        out[k] = uniq
    return out


def download(url: str, dest: str, referer: str = "") -> bool:
    try:
        data = http_get(url, timeout=40, referer=referer)
        if len(data) < 2000:          # 太小基本是错误页/占位图
            return False
        with open(dest, "wb") as f:
            f.write(data)
        return True
    except Exception as e:
        print(f"    [下载失败] {e}", file=sys.stderr)
        return False


def main():
    ap = argparse.ArgumentParser(description="抓取贝壳新房户型图/样板间图/效果图")
    ap.add_argument("--out", default=".dream-house/images", help="图片输出根目录")
    ap.add_argument("--max-huxing", type=int, default=3, help="每个楼盘最多存几张户型图")
    ap.add_argument("--max-other", type=int, default=2, help="每个楼盘最多存几张样板间/效果图")
    ap.add_argument("pairs", nargs="+", help="名称=URL，例如 纬地泊萃=https://zz.fang.ke.com/loupan/p_xxx/")
    args = ap.parse_args()

    manifest = {}
    for pair in args.pairs:
        if "=" not in pair:
            print(f"跳过无法解析的入参: {pair}", file=sys.stderr)
            continue
        name, url = pair.split("=", 1)
        name, url = name.strip(), url.strip()
        print(f"\n=== {name} ===")
        try:
            html = http_get(url).decode("utf-8", errors="ignore")
        except Exception as e:
            print(f"  [抓取失败] {e}", file=sys.stderr)
            continue

        info = parse_detail(html)
        real_name = info["name"] or name
        safe_dir = re.sub(r'[\\/:*?"<>|\s]', "", real_name)
        folder = os.path.join(args.out, safe_dir)
        os.makedirs(folder, exist_ok=True)

        picked = info["huxing"][:args.max_huxing] + info["sample"][:args.max_other] + \
                 info["render"][:args.max_other]
        if not picked:
            print("  未找到可用图片（可能是页面结构变化）")
            continue

        records = []
        for idx, it in enumerate(picked, 1):
            ext = ".png" if ".png" in it["url"].lower() else ".jpg"
            fn = f"{'huxing' if it['kind']=='户型' else ('sample' if it['kind']=='样板间' else 'render')}-{idx}{ext}"
            dest = os.path.join(folder, fn)
            # 贝壳图片 CDN 校验 Referer，必须带上详情页地址，否则 403
            ok = download(it["url"], dest, referer=url)
            print(f"  {'✓' if ok else '✗'} {fn}  {it['caption']}")
            if ok:
                records.append({
                    "path": os.path.relpath(dest, ".dream-house").replace("\\", "/"),
                    "caption": it["caption"] or it["kind"],
                    "source": "贝壳新房",
                    "kind": it["kind"],
                })
        manifest[real_name] = records

    out_json = os.path.join(args.out, "manifest.json")
    # 合并写入：分批抓取时不覆盖已有结果
    if os.path.exists(out_json):
        try:
            with open(out_json, encoding="utf-8") as f:
                existing = json.load(f)
            existing.update(manifest)
            manifest = existing
        except Exception:
            pass
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    total = sum(len(v) for v in manifest.values())
    print(f"\n共下载 {total} 张图，清单: {out_json}")


if __name__ == "__main__":
    main()
