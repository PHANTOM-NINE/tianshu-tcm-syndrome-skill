#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""引文出处核验闸门（L4 质量闸门，实测防错引）。

背景：2026-12-03 补中益气汤交付人工核对抓到 4 处错引
（人参 p99→p96、黄芪误引《证治汇补》、当归"芎归养心血"实出《本草备要》p519、
双层引号瑕疵）。本脚本把"每条引文必须在声称的书名+页码字面出现"变成自动检查。

用法:
  cite_check.py 引文清单.json            # 清单为 JSON 数组
  cite_check.py --demo                   # 跑补中益气汤内建样例
  cite_check.py 清单.json --strict       # 有任何不一致即退出码 1（供 CI/生成流程闸门）
  cite_check.py 清单.json --track full   # 核验 full 轨引文（含121部版本待核）
                                        # 清单条目也可带 "track":"full" 逐条指定轨

清单条目格式:
  {"herb":"人参","quote":"人參大補元氣…大補肺中元氣","book":"本草备要","page":"96"}
省略号 … 把引文切成多个锚片段，任一锚片段在该书该页字面出现即判一致。
"""
import json, sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import search as S

# OpenCC 单例（避免每条引文重新实例化，3万条片段时性能决定性）
_CC = None
def _cc():
    global _CC
    if _CC is None:
        try:
            from opencc import OpenCC
            _CC = OpenCC('s2t')
        except Exception:
            _CC = False
    return _CC

# 异体字归一（古籍 OCR 常见异体），比对时统一
VARIANTS = {
    '爲':'為','为':'為','臓':'臟','藏':'臟','耆':'芪','黃':'黄','黄':'黄',
    '薑':'姜','姜':'姜','査':'查','查':'查','㵼':'瀉','澤':'泽',
    '氣':'氣','實':'實','虚':'虛',
}
def norm(s):
    cc=_cc()
    s = cc.convert(s) if cc else s
    return ''.join(VARIANTS.get(ch, ch) for ch in s)

def anchors(quote):
    """按省略号/标点切锚片段，每段归一后≥3字才用。"""
    import re
    parts = re.split(r'[…\.\u3002\uff0c,;；:：\s]+', quote)
    return [norm(p) for p in parts if len(norm(p)) >= 3]

def verify_one(item, recs_by_track, default_track='A'):
    q = item.get('quote','')
    book = str(item.get('book',''))
    page = str(item.get('page',''))
    track = str(item.get('track', default_track))
    # 每条引文按自己的 track 选库：A轨=权威29部；full轨=权威+121部版本待核。
    # full 库已含 A 轨全部，故 A 条目若在 full 库查也能命中，但坚持分轨可防
    # "声称 A 轨权威书名、实际只在版本待核库出现"的偷换。
    recs = recs_by_track.get(track, recs_by_track.get('A', []))
    ans = anchors(q)
    if not ans:
        return {'status':'NO_ANCHOR','item':item,'detail':'引文无≥3字锚片段'}
    # 找命中：任一锚片段出现在文本中
    hits=[]
    for c in recs:
        t = c.get('_norm','')
        if any(a in t for a in ans):
            hits.append(c)
    if not hits:
        return {'status':'MISS','item':item,'detail':'全库(%s轨)未命中该引文'%track}
    # 是否有命中落在声称的书名+页
    def pg(x): return str(x.get('page',''))==page
    nb=norm(book)
    # 精确匹配书名：原 nb in b or b in nb 会把"伤寒论"误判命中"伤寒论翼"
    def bk(x): return x.get('_book','') == nb
    exact=[c for c in hits if bk(c) and pg(c)]
    if exact:
        return {'status':'OK','item':item,'detail':'《%s》p%s 字面命中'%(
            exact[0].get('book'),exact[0].get('page')),
            'book':exact[0].get('book'),'page':exact[0].get('page')}
    locs=['《%s》p%s'%(c.get('book'),c.get('page')) for c in hits[:5]]
    return {'status':'MISPLACE','item':item,'detail':'文在别处，实际:'+' / '.join(locs),
            'actual':locs}

# 补中益气汤 8 味药引文内建样例（已据 2026-12-03 实测修正后的正确出处）
DEMO = [
 {"herb":"人参","quote":"人參大補元氣…大補肺中元氣","book":"本草备要","page":"96"},
 {"herb":"黄芪","quote":"炙用補中益元氣溫三焦壯脾胃…補中卽所以固表也","book":"本草备要","page":"93"},
 {"herb":"白术","quote":"白朮補脾燥溼…在氣補氣…有汗能止","book":"本草备要","page":"102"},
 {"herb":"当归","quote":"補五臓生肌肉","book":"本草原始","page":"146"},
 {"herb":"柴胡","quote":"陽氣下陷則柴胡為升清退熱必用之藥…補中益氣逍遙散皆用柴胡","book":"本草备要","page":"139"},
 {"herb":"升麻","quote":"升麻能引諸藥同入陽明…參耆補劑須用升柴","book":"本草备要","page":"136"},
 {"herb":"陈皮","quote":"陳皮…行氣破滯","book":"本草备要","page":"506"},
 {"herb":"甘草","quote":"協和羣品有元老之功…可謂藥中之良相…皆倚甘草為君","book":"本草备要","page":"96"},
]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('listfile',nargs='?')
    ap.add_argument('--demo',action='store_true')
    ap.add_argument('--strict',action='store_true',help='有不一致即退出码1')
    ap.add_argument('--track',default='A',choices=['A','full'],
                    help='默认轨：A=权威29部；full=含121部版本待核。清单条目可用 track 字段逐条覆盖')
    a=ap.parse_args()
    if a.demo:
        items=DEMO
    elif a.listfile:
        items=json.load(open(a.listfile,encoding='utf-8'))
    else:
        ap.error('需给引文清单 JSON 或 --demo')
    cfg=S.load_cfg()
    # 分轨加载：A轨权威；full轨含121部版本待核。按需加载，避免每次都归一全库。
    need_full = (a.track=='full') or any(str(it.get('track',''))=='full' for it in items)
    recs_by_track={}
    for trk in (['A','full'] if need_full else ['A']):
        raw=S.load_rag_globs(S.globs_for_track(cfg,trk))
        print('归一 %s轨 %d 条片段…'%(trk,len(raw)),flush=True)
        recs=[]
        for c in raw:
            c2=dict(c); c2['_norm']=norm(c.get('text','')); c2['_book']=norm(str(c.get('book','')))
            recs.append(c2)
        recs_by_track[trk]=recs
    results=[verify_one(it,recs_by_track,a.track) for it in items]
    ok=sum(1 for r in results if r['status']=='OK')
    print("=== 引文出处核验（实测 %d 条）===\n"%len(results))
    for r in results:
        it=r['item']
        mark={'OK':'✓','MISPLACE':'✗错处','MISS':'✗未命中','NO_ANCHOR':'?无锚'}[r['status']]
        print("[%s] %s「%s」声称《%s》p%s"%(mark,it.get('herb',''),it.get('quote',''),it.get('book',''),it.get('page','')))
        if r['status']!='OK': print("      →",r['detail'])
    print("\n一致 %d/%d"%(ok,len(results)))
    if a.strict and ok!=len(results):
        print("闸门未通过：存在错引/未命中。")
        sys.exit(1)
    sys.exit(0)

if __name__=='__main__': main()
