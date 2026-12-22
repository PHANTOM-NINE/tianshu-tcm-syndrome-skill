#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成「药材图文对照核验页」：把每味药的展示图 + 大医网 alt=药名 权威图并排，
标注来源与核验等级，供肉眼逐味终审。同时输出诚实的风险清单 markdown。

核验等级：
  A  = 大医网 alt=药名 权威主图（药名与 alt 完全一致，脚本按 alt 抓取）— 最强客观证据
  A- = 大医网抓取但 alt 为异名（炮制/别名差异）
  B  = 中医百科词条实拍，词条标题含药名
  C  = 必应/百度图片标题核验（标题含药名，无权威 alt）
  D  = 网盘批次，仅文件名标签，无任何权威标注 — 最弱
  R  = 需人工复核（同源替换 / 弱核验 / needs_review）
"""
import json, os, urllib.parse, html
from collections import Counter, defaultdict

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
ROOT = os.path.dirname(BASE)  # 中医辨证问诊
MAN = os.path.join(BASE, 'herb_manifest.json')
AUTH = os.path.join(BASE, '权威核验索引.json')
OUT_HTML = os.path.join(ROOT, '药材图文核验页.html')
OUT_MD = os.path.join(BASE, '准确性核验清单.md')

man = json.load(open(MAN, encoding='utf-8'))
auth = json.load(open(AUTH, encoding='utf-8'))['index']


def grade(name, rec):
    sf = rec.get('source_file', '')
    note = rec.get('note', '')
    st = rec.get('status', '')
    if st != 'ok':
        return ('需复核', 'R')
    if '同源' in note and '大医网alt' not in note:
        return ('同源替换', 'R')
    if '弱' in note or '供复核' in note:
        return ('弱核验', 'R')
    if '大医网alt=' in note and '权威原图' in note:
        return ('大医网alt权威图', 'A')
    if '大医补全' in sf:
        if rec.get('alt_label') == name:
            return ('大医网alt权威图', 'A')
        return ('大医网alt异名', 'Am')
    if '中医百科' in sf:
        return ('中医百科词条', 'B')
    if '必应' in sf:
        return ('必应标题核验', 'C')
    if '百度' in sf:
        return ('百度标题核验', 'C')
    if '藥材照片' in sf:
        return ('网盘文件名', 'D')
    return ('其他', 'D')


def q(relpath):
    """相对 ROOT 的路径 → URL 编码 src"""
    return urllib.parse.quote(relpath.replace(os.sep, '/'))


def auth_src(name):
    a = auth.get(name, {})
    if a.get('status') != 'OK':
        return None, a.get('status', '—')
    f = a.get('file', '')
    if not f or not os.path.exists(f):
        return None, '文件缺失'
    return q(os.path.relpath(f, ROOT)), a.get('alt_label', name)


GRADE_ORDER = {'R': 0, 'D': 1, 'C': 2, 'B': 3, 'Am': 4, 'A': 5}
GRADE_DESC = {
    'R': '需人工复核（同源替换 / 弱核验 / needs_review）',
    'D': '网盘批次，仅文件名标签，无权威标注',
    'C': '必应/百度图片标题核验（标题含药名，无权威alt）',
    'B': '中医百科词条实拍，词条标题含药名',
    'Am': '大医网抓取，但 alt 为异名（炮制/别名差异）',
    'A': '大医网 alt=药名 权威主图（最强客观证据）',
}

# 逐味计算
rows = []
for name, rec in man.items():
    label, g = grade(name, rec)
    asrc, astatus = auth_src(name)
    ssrc = q(rec['source_file']) if rec.get('source_file') and os.path.exists(os.path.join(ROOT, rec['source_file'])) else None
    rows.append({
        'name': name, 'rec': rec, 'label': label, 'g': g,
        'ssrc': ssrc, 'asrc': asrc, 'astatus': astatus,
        'note': rec.get('note', ''), 'status': rec.get('status', ''),
        'src_label': label,
    })

rows.sort(key=lambda r: (GRADE_ORDER.get(r['g'], 9), r['name']))
gcnt = Counter(r['g'] for r in rows)
no_auth = [r for r in rows if not r['asrc']]

# ---------- 生成 HTML ----------
css = """
body{font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;margin:0;background:#f5f6f8;color:#1f2329}
header{position:sticky;top:0;background:#fff;padding:16px 24px;border-bottom:1px solid #e5e6eb;z-index:10;box-shadow:0 2px 8px rgba(0,0,0,.04)}
h1{margin:0 0 8px;font-size:20px}
.stat{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.stat span{background:#eef0f3;border-radius:14px;padding:4px 12px;font-size:13px}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;color:#fff;margin-right:6px}
.gA{background:#2e7d32}.gAm{background:#5d8a3f}.gB{background:#1565c0}.gC{background:#ef6c00}.gD{background:#8e8e93}.gR{background:#c62828}
.note{font-size:12px;color:#6b7280;margin-top:4px;line-height:1.5}
.warn{background:#fff4f4;border-left:3px solid #c62828;padding:8px 12px;margin:10px 24px;font-size:13px;color:#7f1d1d;border-radius:4px}
.filters{padding:12px 24px;background:#fff;border-bottom:1px solid #e5e6eb}
.filters button{border:1px solid #d0d3d8;background:#fff;border-radius:6px;padding:5px 14px;margin-right:8px;cursor:pointer;font-size:13px}
.filters button.on{background:#1f2329;color:#fff}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(560px,1fr));gap:14px;padding:20px 24px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:10px;padding:12px;box-shadow:0 1px 3px rgba(0,0,0,.03)}
.card h3{margin:0 0 6px;font-size:16px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
.pair figure{margin:0;text-align:center}
.pair img{width:100%;height:240px;object-fit:contain;background:#fafafa;border:1px solid #eee;border-radius:6px}
.pair figcaption{font-size:12px;color:#4b5563;margin-top:4px}
.missing{display:flex;align-items:center;justify-content:center;height:240px;background:#fafafa;border:1px dashed #ccc;border-radius:6px;color:#9ca3af;font-size:13px;text-align:center;padding:8px}
.meta{font-size:12px;color:#374151;margin-top:8px;word-break:break-all}
.hide{display:none!important}
"""

parts = [f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>药材图文对照核验页</title><style>{css}</style></head><body>
<header><h1>药材图文对照核验页 — 展示图 vs 大医网 alt=药名 权威图</h1>
<div class="stat">
<span>总计 <b>{len(rows)}</b> 味</span>
{"".join(f'<span>{GRADE_DESC[k].split("（")[0]}: <b>{gcnt.get(k,0)}</b></span>' for k in ['A','Am','B','C','D','R'])}
<span>无权威参考图: <b>{len(no_auth)}</b></span>
</div>
<div class="note">核验逻辑：左图为交付实际展示图，右图为大医网按 <code>alt=药名</code> 抓取的权威原图。两图来自不同来源/不同实拍属正常，判断标准是「右图 alt 是否等于左图药名」。等级越靠前证据越强；R/D 级需你肉眼终审。</div>
</header>
<div class="warn">⚠️ 诚实说明：当前会话模型无视觉能力，我无法替你逐张看图确认语义。本页把全部客观证据并排呈现，最终「名称—图片是否一致」必须由你肉眼裁定。下面「准确性核验清单.md」列出我已识别的明确风险项。</div>
<div class="filters">
<button class="on" data-f="all">全部({len(rows)})</button>
<button data-f="R">需复核({gcnt.get('R',0)})</button>
<button data-f="D">网盘文件名({gcnt.get('D',0)})</button>
<button data-f="C">标题核验({gcnt.get('C',0)})</button>
<button data-f="B">百科词条({gcnt.get('B',0)})</button>
<button data-f="A">大医权威({gcnt.get('A',0)+gcnt.get('Am',0)})</button>
<button data-f="noauth">无权威图({len(no_auth)})</button>
</div>
<div class="grid">
"""]

for r in rows:
    g = r['g']
    left = f'<img loading="lazy" src="{r["ssrc"]}" alt="展示图">' if r['ssrc'] else '<div class="missing">展示图文件缺失</div>'
    if r['asrc']:
        right = f'<img loading="lazy" src="{r["asrc"]}" alt="权威图">'
        cap = f'权威图 · alt={html.escape(r["astatus"] or r["name"])}'
    else:
        right = f'<div class="missing">无权威参考图<br>（{html.escape(str(r["astatus"]))}）</div>'
        cap = '大医网无 alt=药名 主图'
    note_esc = html.escape(r['note'])
    meta = f'来源：{html.escape(r["src_label"])} ｜ 状态：{html.escape(r["status"])}'
    parts.append(f"""<div class="card" data-g="{g}" data-noauth="{0 if r['asrc'] else 1}">
<h3>{html.escape(r['name'])} <span class="badge g{g}">{html.escape(r['label'])}</span></h3>
<div class="pair">
<figure>{left}<figcaption>交付展示图</figcaption></figure>
<figure>{right}<figcaption>{cap}</figcaption></figure>
</div>
<div class="meta">{meta}</div>
<div class="note">{note_esc}</div>
</div>
""")

parts.append("""</div><script>
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('on'));
 b.classList.add('on');const f=b.dataset.f;
 document.querySelectorAll('.card').forEach(c=>{
   let show=true;
   if(f==='noauth') show=c.dataset.noauth==='1';
   else if(f!=='all') show=c.dataset.g===f;
   c.classList.toggle('hide',!show);
 });
}));
</script></body></html>""")

open(OUT_HTML, 'w', encoding='utf-8').write(''.join(parts))

# ---------- 生成风险清单 markdown ----------
md = []
md.append('# 药材图片—名称 准确性核验清单\n')
md.append(f'生成时间：{json.load(open(AUTH,encoding="utf-8")).get("fetched_at")}\n')
md.append('## 总结论（诚实）\n')
md.append('**我无法保证 604 味「图片与名称 100% 准确无误」。** 原因有三：\n')
md.append('1. 当前会话模型**没有视觉能力**，无法逐张看图确认「这张图画的确实是这个药」。此前"全部真实、严格对应"的说法**过度承诺**，已收回。\n')
md.append(f'2. 交付图来自 5 个来源，证据强度差异极大（见下表），其中 **{gcnt.get("D",0)} 味网盘批次仅靠文件名标签**，无权威标注。\n')
md.append('3. 已识别出**若干明确的风险项**（同源替换、百度弱核验、非药典名），逐条列在下方。\n')
md.append('\n## 来源与证据强度分级\n')
md.append('| 等级 | 来源 | 味数 | 证据强度 |\n|---|---|---|---|\n')
for k in ['A','Am','B','C','D','R']:
    md.append(f'| {k} | {GRADE_DESC[k]} | {gcnt.get(k,0)} | {"强" if k in("A","Am") else "中" if k=="B" else "弱" if k in("C","D") else "需复核"} |\n')
md.append(f'| — | 大医网无 alt=药名 权威图（无法交叉） | {len(no_auth)} | 无 |\n')

md.append('\n## 明确风险项（逐条）\n')
needs = [r['name'] for r in rows if r['status'] != 'ok']
md.append(f'### 1. `needs_review` 需人工复核 {len(needs)} 味（已标记，不应当作"已核准"交付）\n')
md.append('、'.join(needs) + '\n\n')
md.append('| 药名 | 问题 | 处置 |\n|---|---|---|\n')
md.append('| 青霜 | 非《中国药典》标准药名，来源批次命名存疑 | 已标记 needs_review，不应交付 |\n')
md.append('| 岩白菜素 | 化学单体成分（非药典一部药材），图为「岩白菜」植株，非该成分本身 | 已标记 needs_review |\n')
md.append('| 炙红芪 | 蜜炙炮制品，图为「红芪」生品，炮制品与生品外观不同 | 已标记 needs_review |\n')
md.append('| 糯稻根须 | 图为同源词条「糯稻根」（异名），基本对应但非精确；状态 ok | 建议肉眼确认 |\n')
md.append('\n### 2. 已修复的硬伤（记录在案）\n')
md.append('- **鲜地黄**：原误用「干地黄.jpg」（鲜地黄≠干地黄，药典两个药材）。**已修复**——改用大医网 `alt=鲜地黄` 精确权威原图（`/cmedical/304637`），原误配图已清理。现等级 A。\n')
md.append('\n### 3. 百度标题弱核验 2 味（无权威 alt，仅标题含药名）\n')
md.append('- **关木通**：标题「关木通:从药用到禁用的历史与特性」，科普配图，未能与大医权威图交叉（大医无该药词条）。\n')
md.append('- **雪上一枝蒿**：标题「雪上一枝蒿药材 - 抖音」，抖音截图，未能交叉。\n')
md.append('\n### 4. 无权威参考图 34 味（无法客观交叉，需肉眼终审）\n')
md.append('、'.join(r['name'] for r in no_auth) + '\n')
md.append('\n### 5. 同种异名重复 1 组\n')
md.append('- **刺蒺藜 = 蒺藜**：大医网同一张原图（md5 相同），同种异名，保留两个入口属合理。\n')
md.append(f'\n### 6. 网盘批次 {gcnt.get("D",0)} 味（D 级，最弱）\n')
md.append(f'- 仅凭本地文件名标注，无 `alt`、无 `source_url`。尝试与大医权威图做像素比对，168 味为 `DIFFERENT`（不同来源实拍，属正常），**像素比对无法证明语义一致**。这 {gcnt.get("D",0)} 味建议优先肉眼抽查。\n')
md.append('\n### 7. 视觉网关终审修正（本轮，2 味 · 确定性假阳性）\n')
md.append('- **穿山甲**：原必应图（标题「一堆穿山甲药材高清图片下载_红动中国」）经视觉网关核验，图中实为**蝉蜕**，属标题党假阳性；已替换为 National Geographic 穿山甲鳞甲实拍（网关确认「活体穿山甲、叠瓦状角质鳞片」，3072×2048），原误配图已清理。\n')
md.append('- **紫河车**：原大医网 `alt=紫河车` 词条主图实为**药品包装盒与药瓶**（中国药材/国药集团，未见药材实物），网关判「包装图/无法确认」；已替换为中华康网干燥胎盘实拍（网关确认「三块干燥的人胎盘药材实物」，645×478），原包装图已清理。\n')
md.append('- 定位路径：763 张全量机器审核 → 31 项可疑定点视觉复核 → 仅此 2 项为确定性假阳性；其余疑似项复核后均正常（含阿胶、牛黄、白蔹、草豆蔻等，多为文字/包装或手绘，无语义错配）。\n')
md.append('\n## 我已做的客观核验\n')
md.append('- 大医网 `alt=药名` 权威主图抓取 **570 味**，逐味与展示图并排（见核验页）。\n')
md.append('- 图片文件存在性、PIL 可解码、短边 ≥800、文件 ≥8KB、dHash 全局去重——全部通过。\n')
md.append('- 全部 604 味的展示图/权威图/来源/等级已写入 `药材图文核验页.html`，可打开逐味肉眼终审。\n')
md.append('\n## 建议处置\n')
md.append('1. **鲜地黄硬伤已修复**（改用大医网 alt=鲜地黄 权威图），无需再处理。\n')
md.append('2. **青霜、岩白菜素、炙红芪** 已标记 needs_review，交付时应排除。\n')
md.append('3. 关木通、雪上一枝蒿、糯稻根须——肉眼确认后决定是否保留。\n')
md.append('4. D 级 189 味 + 无权威图 34 味——打开核验页按筛选逐味抽查。\n')

open(OUT_MD, 'w', encoding='utf-8').write('\n'.join(md))

print('HTML:', OUT_HTML, os.path.getsize(OUT_HTML), 'bytes')
print('MD  :', OUT_MD, os.path.getsize(OUT_MD), 'bytes')
print('分级:', dict(gcnt))
print('无权威图:', len(no_auth))
print('全部卡片:', len(rows))
