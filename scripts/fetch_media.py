#!/usr/bin/env python3
"""按仓库内四份 manifest 从可选媒体包拉取大体积图片/视频。

用法：
    TIANSHU_MEDIA_BASE="https://example.com/tianshu-media" python3 scripts/fetch_media.py --all
    python3 scripts/fetch_media.py --base https://example.com/tianshu-media --group herb,food,v3

媒体包目录结构须与仓库内清单的相对路径一致（URL 拼接规则：BASE/<相对路径>）。
不设置 BASE 时给出清单统计并退出，不产生任何网络请求。
"""
import argparse
import fnmatch
import glob
import json
import os
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def targets():
    """返回 [(group, repo_relative_path), ...]，去重且保序。"""
    out, seen = [], set()

    def add(group, rel):
        rel = rel.replace("\\", "/").lstrip("/")
        if not rel or rel in seen:
            return
        seen.add(rel)
        out.append((group, rel))

    # 1) 药材图
    hp = os.path.join(BASE, "100本愺照片", "herb_manifest.json")
    if os.path.isfile(hp):
        herbs = json.load(open(hp, encoding="utf-8"))
        for entry in herbs.values():
            for key in ("source_file",):
                if entry.get(key):
                    add("herb", entry[key])
            for extra in entry.get("additional_images") or []:
                p = extra if isinstance(extra, str) else (extra.get("path") or extra.get("source_file"))
                if p:
                    add("herb", p)

    # 2) 食材图 / 食疗成品图
    fp = os.path.join(BASE, "养生功法", "media", "food_manifest.json")
    if os.path.isfile(fp):
        food = json.load(open(fp, encoding="utf-8"))
        for group, key in (("food", "foods"), ("food", "recipes")):
            for entry in food.get(key) or []:
                if entry.get("image"):
                    add(group, os.path.join("养生功法", "media", entry["image"]))

    # 3) 功法视频 + 抽帧
    vp = os.path.join(BASE, "养生功法", "media", "v3_manifest.json")
    if os.path.isfile(vp):
        for entry in json.load(open(vp, encoding="utf-8")):
            if entry.get("file"):
                add("v3", os.path.join("养生功法", entry["file"]))
            pat = entry.get("frames_glob")
            if pat:
                for f in sorted(glob.glob(os.path.join(BASE, "养生功法", pat))):
                    add("v3", os.path.relpath(f, BASE))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=os.environ.get("TIANSHU_MEDIA_BASE", ""),
                    help="媒体包根 URL（也可用环境变量 TIANSHU_MEDIA_BASE）")
    ap.add_argument("--all", action="store_true", help="拉取全部分组（等价 --group all）")
    ap.add_argument("--group", default="all", help="要拉取的组：all 或 herb,food,v3 逗号分隔")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    groups = {"herb", "food", "v3"} if args.group == "all" else set(args.group.split(","))
    items = [(g, r) for g, r in targets() if g in groups]
    by_group = {}
    for g, r in items:
        by_group[g] = by_group.get(g, 0) + 1
    print("清单统计:", by_group, "合计", len(items))

    if args.dry_run or not args.base:
        if not args.base:
            print("未设置 --base / TIANSHU_MEDIA_BASE，仅列出清单；示例：")
            print('  TIANSHU_MEDIA_BASE="https://example.com/tianshu-media" python3 scripts/fetch_media.py --all')
        for g, r in items[:10]:
            print(" ", g, r)
        return 0

    base = args.base.rstrip("/")
    ok, skip, fail = 0, 0, []

    def fetch(item):
        g, rel = item
        dst = os.path.join(BASE, rel)
        if os.path.isfile(dst) and os.path.getsize(dst) > 0:
            return ("skip", rel, "")
        url = base + "/" + urllib.parse.quote(rel, safe="/")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": "tianshu-fetch-media/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            os.replace(tmp, dst)
            return ("ok", rel, "")
        except Exception as e:
            if os.path.exists(tmp):
                os.remove(tmp)
            return ("fail", rel, str(e))

    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        futs = {ex.submit(fetch, it): it for it in items}
        for i, fut in enumerate(as_completed(futs), 1):
            status, rel, err = fut.result()
            if status == "ok":
                ok += 1
            elif status == "skip":
                skip += 1
            else:
                fail.append((rel, err))
            if i % 50 == 0 or i == len(items):
                print(f"进度 {i}/{len(items)} ok={ok} skip={skip} fail={len(fail)}", flush=True)

    for rel, err in fail[:20]:
        print("FAIL", rel, err, file=sys.stderr)
    print(f"完成：新增 {ok}，已存在跳过 {skip}，失败 {len(fail)}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
