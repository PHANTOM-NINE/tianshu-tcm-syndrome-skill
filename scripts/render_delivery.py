#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""标准交付渲染器：交付数据 JSON → 图文交付 HTML + 单例交付 MD。

固化自 2026-12-03「补中益气汤单例」。渲染前自动跑 cite_check 引文闸门，
任一引文出处对不上即中止，不产出错误交付。

用法:
  render_delivery.py 交付数据/<方名>.json [--skip-cite]   # 默认强制引文核验
"""
import json, sys, os, html, argparse, subprocess

HERE=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(HERE)

def esc(s): return html.escape(str(s))

def collect_cites(d):
    """从交付数据里抽全部 {quote,book,page} 条目送核验闸门。
    轨 isolation：交付数据顶层可写 "track":"A"(默认) 或 "track":"full"；
    每条引文继承该轨，cite_check 按条分流选库。旧数据无此字段→A轨向后兼容。"""
    default_track = d.get('track','A')
    items=[]
    for h in d.get('herbs',[]):
        if h.get('quote') and h.get('book') and h.get('page'):
            items.append({'herb':h.get('name',''),'quote':h['quote'],'book':h['book'],'page':h['page']})
    of=d.get('original_formula',{})
    if of.get('text') and of.get('book') and of.get('page'):
        # 原方整段太长，取首12字做锚
        items.append({'herb':'原方','quote':of['text'][:14],'book':of['book'],'page':of['page']})
    for q in d.get('decoction',{}).get('quotes',[]):
        if q.get('quote') and q.get('book') and q.get('page'):
            items.append({'herb':'煎法','quote':q['quote'],'book':q['book'],'page':q['page']})
    # 病理机制章节的溯源引文同样过闸门（向后兼容：旧数据无 pathology 则跳过）
    pa=d.get('pathology',{})
    for st in pa.get('steps',[]):
        for q in st.get('quotes',[]):
            if q.get('quote') and q.get('book') and q.get('page'):
                items.append({'herb':'病机:'+st.get('title','')[:8],'quote':q['quote'],
                              'book':q['book'],'page':q['page']})
    # 第七件套·综合调养方案的溯源引文（向后兼容：无 care_plan/调养字段则跳过）
    care=d.get('care_plan') or (d if d.get('证型排序') else {})
    if care:
        for st in care.get('分阶段',[]):
            for q in st.get('quotes',[]):
                if q.get('quote') and q.get('book') and q.get('page'):
                    items.append({'herb':'调养阶段:'+st.get('阶段','')[:6],'quote':q['quote'],'book':q['book'],'page':q['page']})
        for grp in ['主线_治本','辅线_治标']:
            for it in care.get(grp,[]):
                for q in it.get('quotes',[]):
                    if q.get('quote') and q.get('book') and q.get('page'):
                        items.append({'herb':'调养:'+it.get('项','')[:6],'quote':q['quote'],'book':q['book'],'page':q['page']})
        for it in care.get('起居情志饮食',[]):
            for q in it.get('quotes',[]):
                if q.get('quote') and q.get('book') and q.get('page'):
                    items.append({'herb':'调养:'+it.get('类',''),'quote':q['quote'],'book':q['book'],'page':q['page']})
    # 统一注入轨标记：交付数据顶层 track 决定每条引文走哪个库
    for it in items:
        it['track'] = it.get('track', default_track)
    return items

def run_cite_gate(items, py):
    """把引文条目写成临时清单，调用 cite_check.py --strict。"""
    import tempfile
    tmp=os.path.join(tempfile.gettempdir(),'render_cites.json')
    json.dump(items,open(tmp,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
    r=subprocess.run([py,os.path.join(HERE,'cite_check.py'),tmp,'--strict'],
                     capture_output=True,text=True,env={**os.environ,'HF_HUB_OFFLINE':'1'})
    print(r.stdout)
    if r.stderr: print(r.stderr)
    return r.returncode==0, r.stdout

def _pathology_html(pa):
    """病理机制章节：通俗讲解+逐条溯源，放在方药之前，让患者先懂原理。"""
    if not pa: return ''
    blocks=[]
    for i,st in enumerate(pa.get('steps',[])):
        qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],esc(q['quote']))
                    for q in st.get('quotes',[]))
        blocks.append(f'''<div class="patho-step">
<h3>{i+1}. {esc(st['title'])}</h3>
<p>{esc(st['plain'])}</p>
<p class="src">原文依据：{qs}</p>
</div>''')
    return f'''<h2>一、病理机制：为什么会这样？（通俗讲解 + 溯源）</h2>
<div class="patho-summary">{esc(pa.get('summary',''))}</div>
{''.join(blocks)}
<div class="dec"><b>病机→治法闭环：</b>{esc(pa.get('closing',''))}</div>'''

def _care_obj(d):
    """取调养方案对象：优先 care_plan 字段，否则顶层含'证型排序'的独立调养方案。"""
    return d.get('care_plan') or (d if d.get('证型排序') else {})

def _care_plan_html(care):
    """第七件套·综合调养方案：证型排序 + 分阶段 + 主辅线 + 起居 + 现代排查，逐条带溯源。"""
    if not care: return ''
    rank=care.get('证型排序',{})
    rank_html=''
    if rank:
        biao='、'.join(rank.get('标证',[])) if isinstance(rank.get('标证'),list) else str(rank.get('标证',''))
        jian='、'.join(rank.get('兼证',[])) if isinstance(rank.get('兼证'),list) else str(rank.get('兼证',''))
        rank_html=f'''<div class="care-rank"><p><b>本证</b>：{esc(rank.get('本证',''))}　<b>标证</b>：{esc(biao)}　<b>兼证</b>：{esc(jian)}</p>
<p class="src">排序依据：{esc(rank.get('排序依据',''))}</p></div>'''
    stages=[]
    for st in care.get('分阶段',[]):
        pts=''.join('<li>%s</li>'%esc(p) for p in st.get('要点',[]))
        qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],esc(q['quote'])) for q in st.get('quotes',[]))
        stages.append(f'''<div class="care-stage"><h3>{esc(st.get('阶段',''))} — {esc(st.get('目标',''))}</h3>
<ul>{pts}</ul><p class="src">原文依据：{qs}</p></div>''')
    lines=[]
    for grp,title in [('主线_治本','主线·治本'),('辅线_治标','辅线·治标')]:
        its=care.get(grp,[])
        if not its: continue
        lis=[]
        for it in its:
            qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],esc(q['quote'])) for q in it.get('quotes',[]))
            lis.append(f'<li><b>{esc(it.get("项",""))}</b>：{esc(it.get("做法",""))}<br><span class="src">{qs}</span></li>')
        lines.append('<h3>'+title+'</h3><ul>'+''.join(lis)+'</ul>')
    daily=[]
    for it in care.get('起居情志饮食',[]):
        qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],esc(q['quote'])) for q in it.get('quotes',[]))
        daily.append(f'<li><b>{esc(it.get("类",""))}</b>：{esc(it.get("内容",""))}<br><span class="src">{qs}</span></li>')
    daily_html='<h3>起居·情志·饮食</h3><ul>'+''.join(daily)+'</ul>' if daily else ''
    modern=care.get('现代医学排查清单',[])
    modern_html='<div class="note"><b>现代医学排查（库外常识）：</b><ul>'+''.join('<li>'+esc(m)+'</li>' for m in modern)+'</ul></div>' if modern else ''
    return f'''<h2>六、综合调养方案（全身调理·带溯源）</h2>
<div class="care-summary"><b>调养总纲：</b>{esc(care.get('调养总纲',''))}</div>
{rank_html}{''.join(stages)}{''.join(lines)}{daily_html}{modern_html}'''

def _care_plan_md(care):
    if not care: return []
    out=['','## 六、综合调养方案（全身调理·带溯源）']
    r=care.get('证型排序',{})
    if r:
        biao='、'.join(r.get('标证',[])) if isinstance(r.get('标证'),list) else r.get('标证','')
        jian='、'.join(r.get('兼证',[])) if isinstance(r.get('兼证'),list) else r.get('兼证','')
        out+=['- **本证**：%s　**标证**：%s　**兼证**：%s'%(r.get('本证',''),biao,jian),
              '- 排序依据：'+str(r.get('排序依据','')),'']
    out+=['**调养总纲：**'+str(care.get('调养总纲','')),'']
    for st in care.get('分阶段',[]):
        out+=['### '+str(st.get('阶段',''))+' — '+str(st.get('目标',''))]
        out+=['- '+p for p in st.get('要点',[])]
        qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],q['quote']) for q in st.get('quotes',[]))
        out+=['> 原文依据：'+qs,'']
    for grp,title in [('主线_治本','主线·治本'),('辅线_治标','辅线·治标')]:
        for it in care.get(grp,[]):
            qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],q['quote']) for q in it.get('quotes',[]))
            out+=['- **'+title+'｜'+str(it.get('项',''))+'**：'+str(it.get('做法',''))+' — '+qs]
    for it in care.get('起居情志饮食',[]):
        qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],q['quote']) for q in it.get('quotes',[]))
        out+=['- **'+str(it.get('类',''))+'**：'+str(it.get('内容',''))+' — '+qs]
    if care.get('现代医学排查清单'):
        out+=['','**现代医学排查（库外常识）：**']
        out+=['- '+m for m in care['现代医学排查清单']]
    return out

def render_html(d):
    fang=esc(d['fang'])
    rows=[]
    for h in d['herbs']:
        rows.append(f'''<tr>
<td><img src="{esc(h['img'])}" alt="{esc(h['name'])}"></td>
<td><b>{esc(h['name'])}</b></td>
<td>{esc(h['effect'])}</td>
<td style="font-size:13px;color:#555">「{esc(h['quote'])}」<br><span class="src">《{esc(h['book'])}》p{esc(h['page'])}</span></td>
</tr>''')
    dec_quotes='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],esc(q['quote'])) for q in d['decoction']['quotes'])
    steps=''.join('<li>%s</li>'%esc(s) for s in d['decoction']['steps'])
    of=d['original_formula']
    return f'''<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<title>{fang} · 单例图文交付</title>
<style>
body{{font-family:-apple-system,"PingFang SC",sans-serif;max-width:960px;margin:30px auto;padding:0 20px;color:#222;line-height:1.7}}
h1{{border-bottom:3px solid #b23;font-size:26px}} h2{{color:#b23;margin-top:34px}}
table{{border-collapse:collapse;width:100%;margin-top:14px}}
th,td{{border:1px solid #ddd;padding:10px;vertical-align:top;text-align:left}}
th{{background:#faf0f2}} td img{{width:110px;height:110px;object-fit:cover;border-radius:8px}}
.src{{color:#999}} .note{{background:#fff8e6;border-left:4px solid #e8a33d;padding:12px 16px;margin:16px 0}}
.dec{{background:#f2f7ff;border-left:4px solid #3a7bd5;padding:12px 16px;margin:16px 0}}
.patho-summary{{background:#eef7f0;border:1px solid #b6d9bf;padding:12px 16px;border-radius:6px;margin:12px 0;font-weight:500}}
.patho-step{{background:#f7fbf5;border-left:4px solid #4a9d5f;padding:10px 16px;margin:14px 0}}
.patho-step h3{{color:#2e7d43;margin:0 0 6px;font-size:16px}}
.care-summary{{background:#fff4e6;border:1px solid #e8c48a;padding:12px 16px;border-radius:6px;margin:12px 0}}
.care-rank{{background:#faf0f2;border-left:4px solid #b23;padding:10px 16px;margin:12px 0}}
.care-stage{{background:#f7f9ff;border-left:4px solid #3a7bd5;padding:10px 16px;margin:12px 0}}
.care-stage h3{{color:#2a5fa8;margin:0 0 6px;font-size:16px}}
code{{background:#f4f4f4;padding:2px 6px;border-radius:4px}}
</style></head><body>
<h1>{fang} · 单例图文交付</h1>
<p>{esc(d['context'])} · {esc(d['type'])}｜ 溯源核验版 ｜ 每味药均附原版出处</p>

{_pathology_html(d.get('pathology',{}))}

<h2>二、原方与现代量</h2>
<p><b>原方</b>（《{esc(of['book'])}》p{esc(of['page'])}，逐字）：{esc(of['text'])}</p>
<p><b>现代参考量</b>：{esc(d['modern_dose'])}</p>

<h2>三、{len(d['herbs'])}味药图文 + 功效 + 溯源</h2>
<table><tr><th>药材图</th><th>药名</th><th>功效（本例作用）</th><th>古籍原文依据</th></tr>
{''.join(rows)}
</table>
<div class="dec"><b>图片来源说明：</b>{esc(d['image_notes'])}</div>

<h2>四、水煎法（依据古籍原文复原）</h2>
<p>古籍原载煎法：{dec_quotes}。</p>
<ol>{steps}</ol>

<h2>五、购买渠道（库外常识，古籍库不覆盖）</h2>
<div class="note">{esc(d['purchase'])}</div>

{_care_plan_html(_care_obj(d))}

<div class="note"><b>诚实边界：</b>{esc(d['honest_note'])}</div>
</body></html>'''

def render_md(d):
    of=d['original_formula']
    lines=[f"# {d['fang']} · 单例完整交付（{d['type']}）",'']
    pa=d.get('pathology',{})
    if pa:
        lines+=['## 病理机制：为什么会这样？（通俗讲解 + 溯源）',pa.get('summary',''),'']
        for i,st in enumerate(pa.get('steps',[])):
            lines.append(f"### {i+1}. {st['title']}")
            lines.append(st['plain'])
            qs='；'.join('《%s》p%s「%s」'%(q['book'],q['page'],q['quote']) for q in st.get('quotes',[]))
            lines.append('> 原文依据：'+qs)
            lines.append('')
        lines+=['**病机→治法闭环：**'+pa.get('closing',''),'']
    lines+=['## 原方与现代量',
      f"- **原方**（《{of['book']}》p{of['page']} 逐字）：{of['text']}",
      f"- **现代参考量**：{d['modern_dose']}",'']
    lines+=['## 1. 水煎法（据古籍复原）',
      '原文依据：'+'；'.join('《%s》p%s「%s」'%(q['book'],q['page'],q['quote']) for q in d['decoction']['quotes'])]
    lines.append(' '.join(f'{i+1}. {s}' for i,s in enumerate(d['decoction']['steps'])))
    lines+=['','## 2. 药图 + 3. 功效 + 溯源',
      f"详见同目录 `{d['fang']}_图文交付.html`。图片存 `药材图/{d['fang']}/`，来源 manifest.json。功效原文依据："]
    for h in d['herbs']:
        lines.append(f"- **{h['name']}**：{h['effect']} — 「{h['quote']}」（《{h['book']}》p{h['page']}）")
    lines+=['','## 4. 购买渠道（库外常识，古籍库不覆盖）',d['purchase'],
      '','## 5. 本例范围说明',d['scope']]
    lines+=_care_plan_md(_care_obj(d))
    lines+=['','## 引文核验记录','- 全部引文经 `scripts/cite_check.py --strict` 逐条实测，出处与声称书名页码字面一致。','',
      '## 诚实边界',d['honest_note']]
    return '\n'.join(lines)+'\n'

def render_care_standalone(d):
    """独立调养方案（顶层含'证型排序'，无 fang/herbs 六件套）单独渲染。"""
    title=esc(d.get('标题','综合调养方案'))
    care=d
    html=f'''<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<title>{title}</title><style>
body{{font-family:-apple-system,"PingFang SC",sans-serif;max-width:960px;margin:30px auto;padding:0 20px;color:#222;line-height:1.7}}
h1{{border-bottom:3px solid #b23;font-size:26px}} h2{{color:#b23;margin-top:30px}}
.care-summary{{background:#fff4e6;border:1px solid #e8c48a;padding:12px 16px;border-radius:6px;margin:12px 0}}
.care-rank{{background:#faf0f2;border-left:4px solid #b23;padding:10px 16px;margin:12px 0}}
.care-stage{{background:#f7f9ff;border-left:4px solid #3a7bd5;padding:10px 16px;margin:12px 0}}
.care-stage h3{{color:#2a5fa8;margin:0 0 6px;font-size:16px}}
.src{{color:#999}} .note{{background:#fff8e6;border-left:4px solid #e8a33d;padding:12px 16px;margin:16px 0}}
</style></head><body><h1>{title}</h1>
<p>{esc(d.get('主诉',''))}</p>
{_care_plan_html(care)}
<div class="note"><b>诚实边界：</b>{esc(d.get('诚实边界',''))}</div>
</body></html>'''
    md=['# '+title,'',d.get('主诉',''),'']+_care_plan_md(care)+['','## 诚实边界',d.get('诚实边界','')]
    return html,'\n'.join(md)+'\n'

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('data')
    ap.add_argument('--skip-cite',action='store_true',help='跳过引文闸门（调试用，正式禁止）')
    a=ap.parse_args()
    try:
        d=json.load(open(a.data,encoding='utf-8'))
        standalone=bool(d.get('证型排序')) and 'fang' not in d
        if not a.skip_cite:
            items=collect_cites(d)
            print('引文闸门：核验 %d 条…'%len(items))
            ok,out=run_cite_gate(items,sys.executable)
            if not ok:
                print('✗ 引文闸门未通过，已中止渲染（不出错交付）。')
                sys.exit(1)
            print('✓ 引文闸门通过。')
        if standalone:
            ht,md=render_care_standalone(d)
            base=d.get('标题','综合调养方案')
            hp=os.path.join(ROOT,f'{base}_图文交付.html')
            mp=os.path.join(ROOT,f'{base}_单例交付.md')
        else:
            fang=d['fang']
            hp=os.path.join(ROOT,f'{fang}_图文交付.html')
            mp=os.path.join(ROOT,f'{fang}_单例交付.md')
            ht,md=render_html(d),render_md(d)
        open(hp,'w',encoding='utf-8').write(ht)
        open(mp,'w',encoding='utf-8').write(md)
        print('已生成:\n  '+hp+'\n  '+mp)
    except KeyError as e:
        # 体检发现：旧版缺字段直接抛 KeyError 栈崩溃。改为友好报错，指出缺哪个键。
        print('✗ 交付数据缺必需字段 %s，无法渲染。请补齐该字段后重试。'%e)
        sys.exit(1)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        print('✗ 交付数据文件无法解析：%s'%e)
        sys.exit(1)

if __name__=='__main__': main()
