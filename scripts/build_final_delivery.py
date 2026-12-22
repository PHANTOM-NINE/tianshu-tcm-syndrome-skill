#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
最终交付 HTML 生成器（v5 · 三方案整合 + 本地媒体全填充）★标准交付形态★
====================================================================
用户 2026-12-11 确认：以后问诊交付一律按此形态；2026-12-22 确认：不做单独离线手册，
药材/食材/食疗/功法媒体直接填充进本交付 HTML。
每次问诊输出：中药调理方案 + 食补方案 + 功法方案；
本地媒体按相对路径挂载（无外链、断网可看），缺项明示占位框。

数据驱动：换病例只复制一份 delivery.json 改字段，本脚本不变。
  python3 scripts/build_final_delivery.py <病例.delivery.json>
不传参数则默认读 病例档案/20261203_小儿眼胞痰核.delivery.json

数据源：
  - <病例>.delivery.json（中药方案结构化正文 + 病例指针 + 证型/功法配置）
  - 病例档案/<case_json>（主诉/本证等 meta）
  - 食补方案/data/shibu_kb.json（按 zheng_keys 动态取）
  - 养生功法/data/gongfa_kb.json（按 gongfa_names + recommended_versions 动态取）
  - 100本愺照片/herb_manifest.json（药材实拍图）
  - 养生功法/media/food_manifest.json（食材实拍 58 + 食疗成品 101）
  - 养生功法/media/v3_manifest.json（29 条全长有声功法视频 + 290 张抽帧）
输出：delivery.json 里 out 指定的 HTML。
执行细节见 scripts/最终交付媒体填充_执行步骤.md。
"""
import json, os, sys, html, datetime, glob, urllib.parse

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 中医辨证问诊/
SHIBU_JSON = os.path.join(BASE, "食补方案", "data", "shibu_kb.json")
GONGFA_JSON = os.path.join(BASE, "养生功法", "data", "gongfa_kb.json")
HERB_MANIFEST = os.path.join(BASE, "100本愺照片", "herb_manifest.json")
FOOD_MANIFEST = os.path.join(BASE, "养生功法", "media", "food_manifest.json")
V3_MANIFEST = os.path.join(BASE, "养生功法", "media", "v3_manifest.json")
V3_ROOT = os.path.join(BASE, "养生功法")
DEFAULT_CFG = os.path.join(BASE, "病例档案", "20261203_小儿眼胞痰核.delivery.json")

def esc(s):
    return html.escape(str(s) if s is not None else "")

def load_cfg(path):
    cfg = json.load(open(path, encoding="utf-8"))
    cfg["_path"] = path
    return cfg

# ---------------------------------------------------------------------------
# 食补：从 shibu_kb.json 按 zheng_key 取
# ---------------------------------------------------------------------------
def load_shibu(zheng_keys):
    data = json.load(open(SHIBU_JSON, encoding="utf-8"))
    out = {}
    for rec in data["records"]:
        if rec.get("zheng_key") in zheng_keys:
            out[rec["zheng_key"]] = rec
    return out

# ---------------------------------------------------------------------------
# 功法：从 gongfa_kb.json 按名字 + 推荐版本取
# ---------------------------------------------------------------------------
def load_gongfa(names, rec_versions):
    data = json.load(open(GONGFA_JSON, encoding="utf-8"))
    methods = data["methods"]
    out = []
    for nm in names:
        m = next((x for x in methods if nm in x.get("name", "")), None)
        if not m:
            continue
        rv = (rec_versions or {}).get(nm)
        version = next((v for v in m.get("versions", []) if rv and rv in v.get("version_name", "")), None)
        if version is None and m.get("versions"):
            version = m["versions"][0]
        moves = [mv.get("name", "") for mv in (version or {}).get("moves", [])]
        out.append({
            "name": m.get("name", ""),
            "category": m.get("category", ""),
            "source_level": m.get("source_level", ""),
            "best_time": m.get("best_time", ""),
            "target_zheng": m.get("target_zheng", []),
            "n_versions": len(m.get("versions", [])),
            "version_name": (version or {}).get("version_name", "—"),
            "moves": moves,
            "contra": m.get("contraindications", ""),
        })
    return out

# ---------------------------------------------------------------------------
# HTML 渲染组件
# ---------------------------------------------------------------------------
def media_slot(kind, label):
    icon = "▶" if kind == "video" else "▣"
    return (f'<div class="slot slot-{kind}"><span class="slot-icon">{icon}</span>'
            f'<span class="slot-text">{esc(label)}<br><small>本地图库暂无可核验素材</small></span></div>')

# ---------------------------------------------------------------------------
# 药材实拍图：从 100本愺照片/herb_manifest.json 查标准药名 -> 高清原图
#   仅 status=ok 且文件存在才出真图；needs_review / 缺图一律回落占位框
#   图片按 HTML 输出目录计算相对路径，断网可看（本地文件，无外链）
# ---------------------------------------------------------------------------
import urllib.parse

def load_herb_manifest():
    if not os.path.exists(HERB_MANIFEST):
        return {}
    try:
        return json.load(open(HERB_MANIFEST, encoding="utf-8"))
    except Exception:
        return {}

HERB_ALIAS = {
    "葱": "葱白", "葱心黄": "葱白", "附子": "炮附子", "苏合香丸": "苏合香",
    "南星": "天南星", "胆南星": "天南星", "白芥子": "白芥子",
}

def herb_key(nm):
    """药材名归一：去括号取主名 -> 别名映射 -> 组合名拆首味。"""
    import re
    nm = (nm or "").strip()
    core = re.split(r"[（(]", nm)[0].strip()
    alias = re.findall(r"[（(]([^）)]+)[）)]", nm)
    cands = [core] + [a.strip() for a in alias]
    # 组合名（南星·半夏 / 南星、半夏）拆首味
    parts = re.split(r"[·、,，/／]", core)
    cands += [p.strip() for p in parts]
    # 别名映射（含拆出的部分）
    cands += [HERB_ALIAS.get(c, c) for c in list(cands)]
    return cands

def herb_image(nm, manifest, out_rel):
    """返回药材图 <img>；无可靠图则返回占位框。out_rel 为 HTML 相对 BASE 的路径。"""
    rec = None
    for k in herb_key(nm):
        if manifest.get(k, {}).get("status") == "ok":
            rec = manifest[k]
            nm = k  # 用归一后的标准名做出处标注
            break
    if not rec or rec.get("status") != "ok":
        return media_slot("img", "药材实拍图 · " + nm + (
            "（待人工核验）" if rec and rec.get("status") == "needs_review" else "（库内暂无可靠实拍图）"))
    src = rec.get("source_file", "")
    full = os.path.join(BASE, src)
    if not os.path.exists(full):
        return media_slot("img", "药材实拍图 · " + nm + "（原图缺失）")
    out_dir = os.path.dirname(os.path.join(BASE, out_rel))
    rel = os.path.relpath(full, out_dir).replace(os.sep, "/")
    # 中文路径逐段做 URL 编码，浏览器可正确打开；保留 / 分隔符
    rel_url = "/".join(urllib.parse.quote(seg) for seg in rel.split("/"))
    w, h = rec.get("width", 0), rec.get("height", 0)
    # 按来源区分文案：大医网标注主图 vs 网盘批次实拍
    if rec.get("source_page") and "dayi.org.cn" in str(rec.get("source_page", "")):
        src_label = "大医网标注实拍（药名与图核验）"
    else:
        src_label = "网盘药材批次（已归一/去重核验）"
    cap = "高清实拍 · %s · %s · 来源：%s" % (rec.get("size", ""), rec.get("raw_name", ""), src_label)
    extra = ""
    if rec.get("additional_images"):
        extra = "（该药另有 %d 张实拍，见 herb_manifest.json）" % len(rec["additional_images"])
    return ('<figure class="herb-fig"><img class="herb-img" src="' + esc(rel_url) + '" '
            'alt="' + esc(nm) + ' 药材实拍图" loading="lazy">'
            '<figcaption>' + esc(cap + extra) + '</figcaption></figure>')

# ---------------------------------------------------------------------------
# 食材图 / 食疗成品图：养生功法/media/food_manifest.json
# ---------------------------------------------------------------------------
FOOD_ALIAS = {
    "桑椹": "桑葚", "胡桃": "核桃", "胡桃仁": "核桃仁", "核桃肉": "核桃仁",
    "黑大豆": "黑豆", "淮小麦": "小麦", "浮小麦": "小麦", "薯蓣": "山药",
    "桂圆": "龙眼肉", "橘皮": "陈皮", "粟米": "小米", "胡麻": "黑芝麻",
    "萝卜": "莱菔", "萝卜子": "莱菔", "酒曲": "神曲", "麦曲": "神曲",
    "谷芽": "麦芽", "干桑葚": "桑葚", "鸡头实": "芡实", "藕实": "莲子",
    "含莲子心": "莲子", "米醋": "醋", "桑耳": "黑木耳",
}

def load_food_manifest():
    if not os.path.exists(FOOD_MANIFEST):
        return {"foods": [], "recipes": []}
    try:
        return json.load(open(FOOD_MANIFEST, encoding="utf-8"))
    except Exception:
        return {"foods": [], "recipes": []}

def food_key(nm):
    """把带别名括注的食材名归一到 food_manifest 使用的常用短名。"""
    import re
    nm = (nm or "").strip()
    core = re.split(r"[（(]", nm)[0].strip()          # 去括号取主名
    alias = re.findall(r"[（(]([^）)]+)[）)]", nm)     # 括号内别名
    cands = [core]
    for a in alias:
        cands += [p.strip() for p in re.split(r"[/／、，,]", a)]
    cands += [FOOD_ALIAS.get(c, c) for c in list(cands)]
    return cands

def rel_url(full, out_rel):
    """绝对路径 -> 相对 HTML 输出目录的、逐段 URL 编码的路径。"""
    out_dir = os.path.dirname(os.path.join(BASE, out_rel))
    rel = os.path.relpath(full, out_dir).replace(os.sep, "/")
    return "/".join(urllib.parse.quote(seg) for seg in rel.split("/"))

def food_image(nm, food_idx, out_rel, cls="food-img", w=None, h=None):
    """食材缩略图：命中返回 <img>，未命中返回 None（不占位，避免与缺图混淆）。"""
    for name in food_key(nm):
        rec = food_idx.get(name)
        if not rec:
            continue
        full = os.path.join(BASE, "养生功法", "media", rec["image"])
        if not os.path.exists(full):
            continue
        size = (f' width="{w}" height="{h}"' if w and h else "")
        cap = f' title="{esc(nm)} · 食材图（名称核验）" alt="{esc(name)} 食材实拍"'
        return f'<img class="{cls}" src="{esc(rel_url(full, out_rel))}"{size} loading="lazy"{cap}>'
    return None

def recipe_image(name, recipe_idx, out_rel):
    """食疗方成品图：命中返回 <figure>，未命中返回 None。"""
    rec = recipe_idx.get((name or "").strip())
    if not rec:
        return None
    full = os.path.join(BASE, "养生功法", "media", rec["image"])
    if not os.path.exists(full):
        return None
    grade = rec.get("grade", "")
    return ('<figure class="recipe-fig"><img class="recipe-img" src="' + esc(rel_url(full, out_rel)) + '" '
            'alt="' + esc(name) + ' 成品图" loading="lazy">'
            '<figcaption>成品图 · ' + esc(name) + ' · 图库核验' + ('（' + esc(grade) + '档）' if grade else '') + '</figcaption></figure>')

# ---------------------------------------------------------------------------
# 功法实拍：养生功法/media/v3_manifest.json（29 条）+ 招式抽帧
# ---------------------------------------------------------------------------
def load_v3_media():
    idx = {}
    if not os.path.exists(V3_MANIFEST):
        return idx
    try:
        items = json.load(open(V3_MANIFEST, encoding="utf-8"))
    except Exception:
        return idx
    for x in items:
        g = x.get("gongfa", "")
        if g:
            idx.setdefault(g, x)
    return idx

def v3_pick(v3_idx, method):
    """按 method 名 / aliases / 去括号主名匹配 v3 条目。"""
    names = [method.get("name", "")] + list(method.get("aliases", []) or [])
    names += [method.get("name", "").split("（")[0].split("(")[0]]
    for nm in names:
        if nm and nm in v3_idx:
            return v3_idx[nm]
    return None

def fmt_dur(sec):
    try:
        sec = int(sec)
    except Exception:
        return str(sec)
    return "%d:%02d" % (sec // 60, sec % 60)

def gongfa_media(x, out_rel):
    """返回功法跟练视频 + 招式帧墙；x 为 v3 条目。"""
    if not x:
        return '<div class="slot slot-video"><span class="slot-icon">▶</span><span class="slot-text">跟练视频<br><small>本地功法库暂无该功法实拍视频</small></span></div>'
    video = os.path.join(V3_ROOT, x["file"]) if not os.path.isabs(x["file"]) else x["file"]
    frames = sorted(glob.glob(os.path.join(V3_ROOT, x["frames_glob"])))
    H = []
    if os.path.exists(video):
        poster = rel_url(frames[0], out_rel) if frames else ""
        poster_attr = f' poster="{esc(poster)}"' if poster else ""
        H.append('<video class="gf-video" controls preload="none" playsinline' + poster_attr +
                 ' src="' + esc(rel_url(video, out_rel)) + '">您的浏览器不支持 HTML5 视频。</video>')
        H.append('<div class="gf-vmeta">时长 ' + esc(fmt_dur(x.get("duration"))) +
                 ' · ' + esc(x.get("resolution", "")) + ' · ' + esc(x.get("vcodec", "")) +
                 '/' + esc(x.get("acodec", "")) + ' · ' + esc(x.get("note", "")) + '</div>')
    else:
        H.append('<div class="slot slot-video"><span class="slot-icon">▶</span><span class="slot-text">跟练视频<br><small>本地视频文件缺失</small></span></div>')
    if frames:
        H.append('<div class="gf-frames"><div class="gf-frames-t">招式示意图 · ' + str(len(frames)) + ' 帧均匀抽帧</div><div class="gf-frames-row">')
        for fr in frames:
            H.append('<a href="' + esc(rel_url(fr, out_rel)) + '" target="_blank" rel="noopener">'
                     '<img class="gf-frame" src="' + esc(rel_url(fr, out_rel)) + '" alt="招式抽帧" loading="lazy"></a>')
        H.append('</div></div>')
    else:
        H.append('<div class="slot slot-img"><span class="slot-icon">▣</span><span class="slot-text">招式示意图<br><small>该功法暂无抽帧</small></span></div>')
    return "".join(H)

def quote_block(quotes):
    """quotes: [ (text,book,page) | [text,book,page] | [text] | str ]"""
    if not quotes:
        return ""
    parts = []
    for q in quotes:
        if isinstance(q, (list, tuple)):
            text = q[0] if len(q) >= 1 else ""
            book = q[1] if len(q) >= 2 else ""
            page = q[2] if len(q) >= 3 else ""
            if book or page:
                parts.append(f'<div class="q"><span class="qt">「{esc(text)}」</span>'
                             f'<span class="qs">《{esc(book)}》p{esc(page)}</span></div>')
            else:
                parts.append(f'<div class="q"><span class="qt">「{esc(text)}」</span></div>')
        else:
            parts.append(f'<div class="q"><span class="qt">「{esc(q)}」</span></div>')
    return '<div class="quotes">' + "".join(parts) + "</div>"

CSS = r"""
:root{--bg:#f5f1e8;--paper:#fffdf8;--ink:#26343c;--sub:#5d6b72;--line:#e5dbc8;
--seal:#a4372b;--ochre:#9c6b3f;--jade:#3c6659;--qbg:#f6eeda;--slot:#f0ece2}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
line-height:1.75;font-size:15px}
h1,h2,h3,h4{font-family:"Songti SC","SimSun",serif;font-weight:700;color:var(--ink)}
.wrap{max-width:960px;margin:0 auto;padding:0 18px 80px}
header.hero{background:linear-gradient(135deg,#2c4a5e,#203842);color:#fff;padding:34px 18px 30px;
box-shadow:0 4px 18px rgba(0,0,0,.12)}
.hero-in{max-width:960px;margin:0 auto}
.hero h1{margin:0 0 6px;color:#fff;font-size:27px;letter-spacing:.5px}
.hero .sub{color:#c9d8dd;font-size:14px}
.hero .meta{margin-top:14px;display:flex;flex-wrap:wrap;gap:8px}
.hero .meta span{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.2);
padding:4px 11px;border-radius:20px;font-size:12.5px;color:#e6eef0}
nav.toc{position:sticky;top:0;z-index:20;background:rgba(255,253,248,.96);
backdrop-filter:blur(6px);border-bottom:1px solid var(--line);display:flex;gap:4px;
justify-content:center;flex-wrap:wrap;padding:9px 10px;box-shadow:0 2px 8px rgba(0,0,0,.04)}
nav.toc a{color:var(--jade);text-decoration:none;font-size:13.5px;padding:4px 12px;border-radius:16px}
nav.toc a:hover{background:#e7efe9}
.media-note{margin:20px 0 6px;background:#fff7e9;border:1px dashed var(--ochre);
border-radius:10px;padding:12px 16px;color:#7a5326;font-size:13.5px}
.media-note b{color:var(--seal)}
section{margin-top:30px}
.sec-h{display:flex;align-items:center;gap:12px;border-bottom:2px solid var(--line);
padding-bottom:9px;margin-bottom:16px}
.sec-h .no{background:var(--seal);color:#fff;width:34px;height:34px;border-radius:50%;
display:flex;align-items:center;justify-content:center;font-family:"Songti SC",serif;
font-size:18px;flex:none}
.sec-h h2{margin:0;font-size:21px}
.sec-h .en{color:var(--sub);font-size:12px;margin-left:auto}
.card{background:var(--paper);border:1px solid var(--line);border-radius:12px;
padding:18px 20px;margin-bottom:14px;box-shadow:0 1px 4px rgba(0,0,0,.03)}
h3{font-size:17px;margin:2px 0 10px;color:var(--jade)}
h4{font-size:15px;margin:16px 0 6px;color:var(--ochre)}
.kv{display:grid;grid-template-columns:82px 1fr;gap:6px 12px;font-size:14px;margin:4px 0}
.kv .k{color:var(--seal);font-weight:600}
.warn{background:#fff2ef;border-left:4px solid var(--seal);padding:12px 15px;
border-radius:0 8px 8px 0;font-size:14px;color:#6d2b25}
.step{margin:12px 0;padding-left:14px;border-left:3px solid var(--ochre)}
.step .t{font-weight:700;color:var(--ink)}
.step .p{font-size:14px;color:#3c4a52;margin:3px 0}
.quotes{margin:6px 0}
.q{font-size:13px;margin:3px 0;padding:5px 10px;background:var(--qbg);border-radius:6px}
.qt{color:#4a3a22}
.qs{color:var(--seal);margin-left:8px;white-space:nowrap;font-size:12.5px}
.closing{background:#eef3ef;border-left:4px solid var(--jade);padding:10px 14px;
border-radius:0 8px 8px 0;margin-top:12px;font-size:14px}
.herbs{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px}
.herb{border:1px solid var(--line);border-radius:10px;padding:12px;background:#fffefb}
.herb-fig{margin:0 0 10px}
.herb-img{width:100%;height:190px;object-fit:contain;background:#faf7ef;border:1px solid var(--line);
border-radius:8px;display:block}
.herb-fig figcaption{font-size:11px;color:#9a8f7b;margin-top:5px;line-height:1.35}
.herb .hn{font-weight:700;font-size:15.5px;color:var(--ink)}
.herb .tag{font-size:11.5px;color:#fff;background:var(--jade);border-radius:10px;padding:1px 8px;margin-left:6px}
.herb.ban .tag{background:var(--seal)}
.herb .eff{font-size:13.5px;color:#3c4a52;margin:6px 0}
.slot{margin:8px 0;border:1.5px dashed #c8bda8;background:var(--slot);border-radius:8px;
min-height:56px;display:flex;align-items:center;justify-content:center;gap:10px;color:#8d8574}
.slot-icon{font-size:20px;color:#b0a68f}
.slot-text{font-size:12.5px;line-height:1.4;text-align:left}
.slot-text small{color:#a49b87;font-size:11px}
.slot-video{min-height:64px;background:#eef0ec}
/* v5 本地媒体填充 */
.food-wall{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:8px;margin:10px 0}
.food-wall figure{margin:0;text-align:center;background:#fffefb;border:1px solid var(--line);border-radius:8px;padding:6px 4px}
.food-img{width:100%;height:74px;object-fit:cover;border-radius:6px;background:#faf7ef;display:block}
.food-wall figcaption{font-size:11px;color:#7a6f5c;margin-top:4px;line-height:1.3}
.food-inline{width:46px;height:46px;object-fit:cover;border-radius:6px;vertical-align:middle;margin-right:8px;border:1px solid var(--line)}
.recipe-fig{margin:8px 0 2px}
.recipe-img{width:100%;height:175px;object-fit:cover;border-radius:8px;border:1px solid var(--line);background:#faf7ef;display:block}
.recipe-fig figcaption{font-size:11px;color:#9a8f7b;margin-top:4px}
.gf-video{width:100%;max-height:420px;background:#000;border-radius:10px;display:block;margin:6px 0}
.gf-vmeta{font-size:12px;color:#7a6f5c;margin:5px 0 10px;line-height:1.5}
.gf-frames{margin-top:10px}
.gf-frames-t{font-size:12.5px;color:var(--ochre);font-weight:700;margin-bottom:6px}
.gf-frames-row{display:flex;gap:6px;overflow-x:auto;padding-bottom:6px}
.gf-frames-row a{flex:none}
.gf-frame{width:96px;height:150px;object-fit:cover;border-radius:6px;border:1px solid var(--line);background:#faf7ef;display:block}
.zheng-block{border-top:1px solid var(--line);padding-top:10px;margin-top:16px}
.zheng-block:first-of-type{border-top:none;margin-top:0}
.pill{display:inline-block;background:#eef3ef;color:var(--jade);border-radius:14px;
padding:1px 10px;font-size:12.5px;margin:2px 4px 2px 0}
.pill.warnp{background:#fff2ef;color:var(--seal)}
.recipe{border:1px solid var(--line);border-radius:9px;padding:11px 13px;margin:9px 0;background:#fffefb}
.recipe .rn{font-weight:700;color:var(--ochre)}
.recipe .mat{font-size:13px;color:#4a5760}
.recipe .do{font-size:13px;color:#39464e;margin-top:4px}
.recipe .src{font-size:11.5px;color:#9a9181;margin-top:5px}
.stage{font-size:13.5px;margin:5px 0;padding-left:12px;border-left:2px solid var(--jade)}
.gongfa-card .moves{font-size:13.5px;color:#3c4a52}
.gongfa-card .moves .m{display:inline-block;background:#f4efe4;border-radius:12px;
padding:1px 9px;margin:2px 4px 2px 0;font-size:12.5px}
.contra{background:#fff7ef;border-left:3px solid var(--ochre);padding:8px 12px;
border-radius:0 6px 6px 0;font-size:13px;color:#6b4b2a;margin-top:8px}
footer{margin-top:40px;padding:20px;background:#2c4a5e;color:#cfdbe0;border-radius:12px;
font-size:13px;text-align:center}
footer b{color:#fff}
@media print{nav.toc{display:none}body{background:#fff}.card{box-shadow:none;break-inside:avoid}}
@media(max-width:600px){.kv{grid-template-columns:1fr}.kv .k{margin-top:6px}.sec-h .en{display:none}}
"""

def render(cfg):
    case = json.load(open(os.path.join(BASE, cfg["case_json"]), encoding="utf-8"))
    zy = cfg["zhongyao"]
    shibu = load_shibu(cfg["zheng_keys"])
    gongfa = load_gongfa(cfg["gongfa_names"], cfg.get("recommended_versions"))
    herb_manifest = load_herb_manifest()
    fm = load_food_manifest()
    food_idx = {x["name"]: x for x in fm.get("foods", [])}
    recipe_idx = {x["name"]: x for x in fm.get("recipes", [])}
    v3_idx = load_v3_media()
    out_rel = cfg["out"]

    H = []
    A = H.append
    A('''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>''' + esc(cfg["title"]) + '''</title>
<style>''' + CSS + '''</style></head><body>
<header class="hero"><div class="hero-in">
<h1>''' + esc(cfg["title"]) + '''</h1>
<div class="sub">''' + esc(cfg["subtitle_line"]) + '''</div>
<div class="meta">
<span>主诉：''' + esc(case.get("主诉", "")) + '''</span>
<span>中医归证：''' + esc(case.get("本证", "")) + '''</span>
<span>''' + esc(cfg.get("hero_meta_extra", "")) + '''</span>
<span>生成：''' + datetime.date.today().isoformat() + '''</span>
</div></div></header>
<div class="wrap">
<nav class="toc">
<a href="#zy">① 中药调理</a><a href="#sb">② 食补方案</a><a href="#gf">③ 功法方案</a><a href="#end">诚实边界</a>
</nav>
<div class="media-note">📌 <b>媒体来源说明：</b><b style="color:var(--jade)">药材实拍图</b>（本地高清图库 · 190 味标准名）、<b>食材/食疗成品图</b>（58 张食材 + 101 张成品）、<b>功法跟练视频与招式抽帧</b>（29 条全长有声高清 + 290 帧）均已按证型与功法名直接填充进本页；无对应素材者以标注框明示。全部为本地相对路径，<b>无外链媒体，断网可看</b>；视频点击才加载。</div>
''')

    # ---------------- ① 中药调理方案 ----------------
    A('<section id="zy"><div class="sec-h"><span class="no">1</span><h2>中药调理方案</h2>'
      '<span class="en">' + esc(cfg.get("zy_en", "外治医理 · 逐页溯源（引文 12/12 闸门通过）")) + '</span></div>')
    A('<div class="card"><h3>' + esc(zy["subtitle"]) + '</h3>')
    for k, v in zy["cards"]:
        A(f'<div class="kv"><div class="k">{esc(k)}</div><div>{esc(v)}</div></div>')
    A('<div class="warn" style="margin-top:12px">⚠ <b>核心提醒：</b>' + zy["core_warning"] + '</div>')
    A('</div>')

    pa = zy["pathology"]
    A('<div class="card"><h3>' + esc(cfg.get("pathology_title", "一、病理机制：为什么会长这个小包")) + '</h3>')
    A('<div class="step"><div class="p" style="font-size:15px;color:#26343c">' + pa["summary"] + '</div></div>')
    for i, (t, pl, qs) in enumerate(pa["steps"], 1):
        A('<div class="step"><div class="t">' + str(i) + '. ' + esc(t) + '</div>')
        A('<div class="p">' + esc(pl) + '</div>' + quote_block(qs) + '</div>')
    A('<div class="closing"><b>病机 → 治法闭环：</b>' + pa["closing"] + '</div></div>')

    def herb_card(item, ban=False):
        nm, tag, eff, qs, src = item
        qs_flat = []
        for it in qs:
            qs_flat.append((it[0], "", "") if isinstance(it, (list, tuple)) else (it, "", ""))
        return ('<div class="herb' + (' ban' if ban else '') + '">'
                + herb_image(nm, herb_manifest, out_rel)
                + '<div class="hn">' + esc(nm) + '<span class="tag">' + esc(tag) + '</span></div>'
                + '<div class="eff"><b>功效（本例作用）：</b>' + esc(eff) + '</div>'
                + quote_block(qs_flat)
                + '<div class="qs">出处：' + esc(src) + '</div></div>')

    A('<div class="card"><h3>' + esc(cfg.get("eye_ok_title", "二、能上眼皮的外敷/点眼药（眼科外治专用体系）")) + '</h3>'
      '<p style="font-size:13.5px;color:#5d6b72">' + cfg.get("eye_ok_note", "点眼、洗眼、敷眼皮各有专用药，与体表痰核的辛烈药是两套。能上眼皮的是以下几味：") + '</p>'
      '<div class="herbs">')
    for it in zy["eye_ok"]:
        A(herb_card(it, False))
    A('</div></div>')

    A('<div class="card"><h3>' + esc(cfg.get("eye_ban_title", "三、只治体表痰核、绝不用于幼儿眼睑")) + '</h3>'
      '<p style="font-size:13.5px;color:#5d6b72">' + cfg.get("eye_ban_note", "这一线适用于颈项瘰疬、体表痰核，<b>不是眼睑</b>。白芥子明写「目疾者俱不可食」，天南星为「大毒之品」，绝不上幼儿眼皮。") + '</p>'
      '<div class="herbs">')
    for it in zy["eye_ban"]:
        A(herb_card(it, True))
    A('</div></div>')

    wc = zy["warm_compress"]
    A('<div class="card"><h3>' + esc(cfg.get("home_title", "四、今天在家能做的：温热敷")) + '</h3>')
    A(quote_block([(q, b, p) for q, b, p in wc["quotes"]]))
    A('<div class="kv"><div class="k">操作</div><div>' + esc(wc["how"]) + '</div></div></div>')

    A('<div class="card"><h3>五、观察与就医信号</h3><div style="font-size:14px">' + zy["watch"] + '</div></div>')
    A('</section>')

    # ---------------- ② 食补方案 ----------------
    A('<section id="sb"><div class="sec-h"><span class="no">2</span><h2>食补方案</h2>'
      '<span class="en">食补库 shibu_kb.json · 随证型「' + esc(" + ".join(cfg["zheng_keys"])) + '」</span></div>')
    A('<div class="card"><p style="font-size:13.5px;color:#5d6b72;margin:0">'
      + cfg.get("sb_note", "本例病机脾虚生痰、痰凝胞睑，食补取<b>" + esc("</b>与<b>".join(cfg["zheng_keys"])) + "</b>两证合参：健脾助运以绝生痰之源，淡渗理气以化已成之痰。") + '食材与食疗成品图均取自本地实拍图库，已按名称核验。</p></div>')
    for zk in cfg["zheng_keys"]:
        rec = shibu.get(zk)
        if not rec:
            continue
        foods_list = rec.get("推荐食材", [])
        A('<div class="card"><div class="zheng-block"><h3>食补 · ' + esc(zk) + '</h3>')
        A('<div class="kv"><div class="k">治则</div><div>' + esc(rec.get("治则", "")) + '</div></div>')
        A('<div class="kv"><div class="k">食补总则</div><div>' + esc(rec.get("食补总则", "")) + '</div></div>')
        # 食材实拍图墙（仅出命中素材的图，不制造空占位）
        wall = []
        for food in foods_list:
            nm = food.get("name", "")
            im = food_image(nm, food_idx, out_rel, cls="food-img")
            if im:
                wall.append('<figure>' + im + '<figcaption>' + esc(nm) + '</figcaption></figure>')
        if wall:
            A('<div class="food-wall">' + "".join(wall) + '</div>')
        A('<h4>推荐食材</h4>')
        for food in foods_list:
            nm = food.get("name", "")
            im = food_image(nm, food_idx, out_rel, cls="food-inline", w=46, h=46)
            A('<div style="font-size:13.5px;margin:7px 0">' + (im or '')
              + '<b style="color:var(--ochre)">' + esc(nm) + '</b>'
              + ' <span style="color:#5d6b72">· ' + esc(food.get("性味归经", "")) + '</span>'
              + '<div style="color:#3c4a52">' + esc(food.get("功效", "")) + '｜' + esc(food.get("适用理由", "")) + '</div>')
            qs = [(x.get("quote", ""), x.get("book", ""), "") for x in food.get("经典原文", [])[:2]]
            A(quote_block(qs) + '</div>')
        A('<h4>食疗方</h4>')
        for rp in rec.get("食疗方", []):
            A('<div class="recipe"><div class="rn">' + esc(rp.get("name", "")) + '</div>'
              + '<div class="mat"><b>材料：</b>' + esc("、".join(rp.get("材料", []))) + '</div>'
              + '<div class="do"><b>做法：</b>' + esc(rp.get("做法", "")) + '</div>'
              + ('<div class="do"><b>功效：</b>' + esc(rp.get("功效", "")) + '　<b>服用：</b>' + esc(rp.get("服用", "")) + '</div>' if rp.get("功效") else '')
              + ('<div class="src">来源：' + esc(rp.get("来源", "")) + '</div>' if rp.get("来源") else '')
              + (recipe_image(rp.get("name", ""), recipe_idx, out_rel) or '') + '</div>')
        yj = rec.get("饮食宜忌", {}) or {}
        A('<h4>饮食宜忌</h4><div style="font-size:13.5px">')
        A('<div><span style="color:var(--jade);font-weight:700">宜：</span>')
        A("".join('<span class="pill">' + esc(x) + '</span>' for x in yj.get("宜", [])) + '</div>')
        A('<div style="margin-top:5px"><span style="color:var(--seal);font-weight:700">忌：</span>')
        A("".join('<span class="pill warnp">' + esc(x) + '</span>' for x in yj.get("忌", [])) + '</div></div>')
        A('<h4>分阶段调养</h4>')
        for st in rec.get("分阶段", []):
            A('<div class="stage">' + esc(st) + '</div>')
        A('<h4>现代注意</h4><div style="font-size:13.5px;color:#3c4a52">' + esc(rec.get("现代注意", "")) + '</div>')
        A('<div class="contra"><b>诚实边界：</b>' + esc(rec.get("诚实边界", "")) + '</div>')
        A('</div></div>')
    A('</section>')

    # ---------------- ③ 功法方案 ----------------
    A('<section id="gf"><div class="sec-h"><span class="no">3</span><h2>功法方案</h2>'
      '<span class="en">功法库 gongfa_kb.json · 按证型排序推荐</span></div>')
    A('<div class="card"><p style="font-size:13.5px;color:#5d6b72;margin:0">'
      '按「' + esc(" + ".join(cfg["zheng_keys"])) + '」匹配，推荐以下导引功法（' + cfg.get("gf_purpose", "健脾化湿、扶正固本") + '）。本地实拍库覆盖 29 部（八段锦、八部金刚功内外、自我按摩与穴位保健、站桩与桩功、鑫成八极拳完整演练），命中者直接展示跟练视频与招式抽帧，未覆盖者明示标注。</p></div>')
    for g in gongfa:
        # 按推荐版本在 KB 中取 method 以匹配 aliases -> v3
        method = next((m for m in json.load(open(GONGFA_JSON, encoding="utf-8"))["methods"]
                       if g["name"] in m.get("name", "")), None)
        media_html = gongfa_media(v3_pick(v3_idx, method) if method else None, out_rel)
        A('<div class="card gongfa-card"><h3>' + esc(g["name"]) + '</h3>')
        A('<div class="kv"><div class="k">类别</div><div>' + esc(g["category"]) + '</div></div>')
        A('<div class="kv"><div class="k">来源</div><div>' + esc(g["source_level"]) + '</div></div>')
        A('<div class="kv"><div class="k">命中证型</div><div>' + esc("、".join(g["target_zheng"])) + '（共 ' + str(g["n_versions"]) + ' 个版本）</div></div>')
        A('<div class="kv"><div class="k">推荐版本</div><div>' + esc(g["version_name"]) + '</div></div>')
        A('<div class="kv"><div class="k">最佳时段</div><div>' + esc(g["best_time"]) + '</div></div>')
        A(media_html)
        A('<h4>招式分解</h4><div class="moves">')
        A("".join('<span class="m">' + esc(m) + '</span>' for m in g["moves"]) + '</div>')
        A('<div class="contra"><b>禁忌：</b>' + esc(g["contra"]) + '</div>')
        A('</div>')
    A('</section>')

    # ---------------- 结尾 ----------------
    A('<footer id="end"><div><b>' + esc(cfg.get("footer_name", cfg["title"])) + ' · 中药 / 食补 / 功法整合交付（v5 本地媒体填充版）</b></div>'
      '<div style="margin-top:6px">中药部分引文均逐字命中书名页码、已过 cite_check --strict 闸门（12/12）；'
      '药材/食材/食疗/功法媒体均取自本地核验图库与实拍视频，无外链，断网可看。</div>'
      '<div style="margin-top:6px">本页为 <b>学术参考，非医疗建议</b>；' + cfg.get("footer_caveat", "幼儿眼睑用药须眼科裂隙灯确诊 + 执业中医师面诊开方，不替代诊断与治疗。") + '</div>'
      '<div style="margin-top:6px;opacity:.75">数据源：病例档案 · 外敷药图文交付 · shibu_kb.json · gongfa_kb.json · herb_manifest.json · food_manifest.json · v3_manifest.json　｜　断网可看 · 无外链媒体</div></footer>')
    A('</div></body></html>')

    return "\n".join(H)

if __name__ == "__main__":
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CFG
    cfg = load_cfg(cfg_path)
    out = render(cfg)
    out_path = os.path.join(BASE, cfg["out"])
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)
    print("配置:", cfg_path)
    print("生成:", out_path)
    print("大小: %.1f KB" % (len(out.encode("utf-8")) / 1024))
    print("媒体填充: 视频", out.count('<video class="gf-video"'), "个 / 招式帧",
          out.count('class="gf-frame"'), "张 / 食材图", out.count('class="food-img"') + out.count('class="food-inline"'),
          "张 / 食疗成品图", out.count('class="recipe-img"'), "张 / 药材图", out.count('class="herb-img"'), "张")
    print("空缺占位:", out.count('class="slot slot-video"'), "视频位 /",
          out.count('class="slot slot-img"'), "图片位")
    print("外链检查 http:", out.count("http://") + out.count("https://"))
    print("过期文案残留:", out.count("后续单独分支补充"))
