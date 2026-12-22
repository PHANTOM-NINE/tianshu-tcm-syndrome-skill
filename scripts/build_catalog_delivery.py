#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""药食同源目录102项 · 最终交付生成器
- 从 catalog_map.json（102项图源+元数据）把图集中复制到 食补方案/data/药食同源图片/102项/
- 生成 yaoshi_tongyuan_delivery.json（102项最终数据+视觉终审结论）
- 生成 药食同源目录图片核验.html（自包含核验页）
不重跑任何补图脚本，只做集中固化。
"""
import os, json, shutil, html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "食补方案/data/yaoshi_tongyuan_catalog.json")
MAP = os.path.join(ROOT, "scripts/catalog_map.json")
OUTDIR = os.path.join(ROOT, "食补方案/data/药食同源图片/102项")
DATA_OUT = os.path.join(ROOT, "食补方案/data/yaoshi_tongyuan_delivery.json")
HTML_OUT = os.path.join(ROOT, "食补方案/data/药食同源目录图片核验.html")

# 本轮视觉终审结论（16项关注→8项修正 + 8项复核正常）
FIXED = {"杏仁", "桃仁", "黄精", "黑胡椒", "铁皮石斛", "莱菔子", "蝮蛇", "菊苣"}
RECHECKED_OK = {"当归", "槐花", "白芷", "荷叶", "藿香", "郁李仁", "青果", "高良姜"}
FLAG_ALL = FIXED | RECHECKED_OK

SRC_LABEL = {
    "authority_ref": ("A", "权威参考图", "#2e7d32"),
    "new_fixed": ("A", "核验后替换图", "#1565c0"),
    "new": ("A", "核验新抓图", "#1565c0"),
    "herb": ("B", "药材库图", "#ef6c00"),
    "food": ("B", "食补库图", "#ef6c00"),
}

def verify_status(name):
    if name in FIXED:
        return ("已修正", "#c62828")
    if name in RECHECKED_OK:
        return ("已复核正常", "#2e7d32")
    return ("机器审核通过", "#616161")

def esc(s):
    return html.escape(str(s or ""))

def main():
    cat = json.load(open(CAT, encoding="utf-8"))
    mp = json.load(open(MAP, encoding="utf-8"))
    items = cat["items"]
    os.makedirs(OUTDIR, exist_ok=True)

    rows = []
    for i, name in enumerate(items, 1):
        src = mp[name]
        sp = src["path"]
        ext = os.path.splitext(sp)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".jpg"
        fname = f"{i:03d}_{name}{ext}"
        dest = os.path.join(OUTDIR, fname)
        if os.path.abspath(sp) != os.path.abspath(dest):
            shutil.copy2(sp, dest)
        grade, srclab, color = SRC_LABEL.get(src.get("src", ""), ("B", "库内图", "#ef6c00"))
        vstat, vcolor = verify_status(name)
        rows.append({
            "no": i,
            "name": name,
            "image": f"药食同源图片/102项/{fname}",
            "w": src.get("w", 0), "h": src.get("h", 0), "bytes": src.get("bytes", 0),
            "src": src.get("src", ""), "src_label": srclab, "grade": grade,
            "verify": vstat,
            "title": src.get("title", ""), "source_url": src.get("source", ""),
        })

    delivery = {
        "source": cat.get("source", ""),
        "source_url": cat.get("source_url", ""),
        "note": cat.get("note", ""),
        "count": len(rows),
        "batches": cat.get("batches", {}),
        "audit": {
            "date": "2026-12-14",
            "method": "视觉网关逐张定向核验（102项）+ 16项关注二次复核",
            "machine_scan": len(rows),
            "flagged": len(FLAG_ALL),
            "fixed": len(FIXED),
            "rechecked_ok": len(RECHECKED_OK),
            "fixed_items": sorted(FIXED),
            "rechecked_ok_items": sorted(RECHECKED_OK),
        },
        "items": rows,
    }
    json.dump(delivery, open(DATA_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ---- HTML ----
    cards = []
    for r in rows:
        g, glab, gcolor = SRC_LABEL.get(r["src"], ("B", "库内图", "#ef6c00"))
        vstat, vcolor = verify_status(r["name"])
        cards.append(f'''<div class="card" data-v="{vstat}" data-g="{r['src']}">
  <div class="pic"><img loading="lazy" src="{esc(r['image'])}" alt="{esc(r['name'])}"></div>
  <div class="meta">
    <div class="nm">{r['no']:03d}. {esc(r['name'])}</div>
    <div class="tags"><span class="badge" style="background:{gcolor}">{g}·{glab}</span><span class="badge" style="background:{vcolor}">{vstat}</span></div>
    <div class="sub">{r['w']}×{r['h']} · {r['bytes']//1024}KB</div>
    <div class="src">{esc(r['title'])}</div>
  </div>
</div>''')
    cards_html = "\n".join(cards)

    tpl = '''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>药食同源目录 102 项 · 图片终审交付</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#222}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #e3e5e8;padding:16px 24px;z-index:10;box-shadow:0 1px 4px rgba(0,0,0,.04)}
h1{margin:0 0 6px;font-size:20px} .stats{color:#555;font-size:13px} .stats b{color:#111}
.note{color:#777;font-size:12px;margin-top:6px;max-width:900px}
.bar{padding:14px 24px;display:flex;gap:8px;flex-wrap:wrap}
.bar button{border:1px solid #d5d8dc;background:#fff;border-radius:18px;padding:6px 14px;cursor:pointer;font-size:13px}
.bar button.on{background:#1a73e8;color:#fff;border-color:#1a73e8}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px;padding:0 24px 40px}
.card{background:#fff;border:1px solid #e6e8eb;border-radius:10px;overflow:hidden;transition:.15s}
.card:hover{box-shadow:0 4px 16px rgba(0,0,0,.1);transform:translateY(-2px)}
.pic{height:160px;background:#eef0f2;display:flex;align-items:center;justify-content:center;overflow:hidden}
.pic img{max-width:100%;max-height:100%;object-fit:contain}
.meta{padding:10px 12px}.nm{font-weight:600;font-size:14px;margin-bottom:6px}
.tags{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:5px}
.badge{color:#fff;font-size:11px;padding:2px 7px;border-radius:10px;white-space:nowrap}
.sub{color:#888;font-size:12px}.src{color:#aaa;font-size:11px;margin-top:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hide{display:none!important}
</style></head><body>
<header>
  <h1>药食同源目录 · 102 项图片终审交付</h1>
  <div class="stats">共 <b>102</b> 项 · 视觉网关逐张核验 · 关注 <b>16</b> 项 → 修正 <b>8</b> 项 · 复核正常 <b>8</b> 项 · 来源：__SOURCE__</div>
  <div class="note">__NOTE__</div>
</header>
<div class="bar">
  <button class="on" data-f="all">全部 102</button>
  <button data-f="已修正">已修正 8</button>
  <button data-f="已复核正常">复核正常 8</button>
  <button data-f="机器审核通过">审核通过 86</button>
</div>
<div class="grid" id="g">__CARDS__</div>
<script>
document.querySelectorAll('.bar button').forEach(function(b){
  b.onclick=function(){
    document.querySelectorAll('.bar button').forEach(function(x){x.classList.remove('on')});
    b.classList.add('on');
    var f=b.dataset.f;
    document.querySelectorAll('#g .card').forEach(function(c){
      c.classList.toggle('hide', f!=='all' && c.dataset.v!==f);
    });
  };
});
</script></body></html>'''

    tpl = tpl.replace("__CARDS__", cards_html)
    tpl = tpl.replace("__SOURCE__", esc(cat.get("source", "")))
    tpl = tpl.replace("__NOTE__", esc(cat.get("note", "")) + "；本页图源经视觉网关逐张核验，8 项语义错配已修正（原图已备份），其余经抽检正常。")
    open(HTML_OUT, "w", encoding="utf-8").write(tpl)

    print(f"交付数据: {DATA_OUT}")
    print(f"核验页: {HTML_OUT} ({os.path.getsize(HTML_OUT)} bytes)")
    print(f"图片目录: {OUTDIR} ({len(os.listdir(OUTDIR))} 张)")
    print(f"修正8项: {sorted(FIXED)}")
    print(f"复核正常8项: {sorted(RECHECKED_OK)}")

if __name__ == "__main__":
    main()
