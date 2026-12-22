#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""溯源检索内核：从三套蒸馏库召回带原版出处的原文片段。
独立可拿走：只依赖 config.json 指向的 RAG 目录；不改原文、不改蒸馏库。
用法: search.py 桂枝湯 [--top 5] [--tier verified|all] [--json]
"""
import json, glob, sys, os, argparse

HERE=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(HERE)

def load_cfg():
    p=os.path.join(ROOT,'config.json')
    if os.path.exists(p): return json.load(open(p,encoding='utf-8'))
    return {'rag_globs':['../工程/data/distilled/rag/*.jsonl',
                         '../工程/data/distilled_jishiliangfang/rag/*.jsonl']}

def to_trad(s):
    try:
        from opencc import OpenCC
        return OpenCC('s2t').convert(s)
    except Exception:
        return s

def source_of(c):
    if c.get('book'): return "《%s》第%s页"%(c['book'],c.get('page','?'))
    if c.get('person') and c.get('bvid'): return "倪海厦视频 %s %s"%(c['bvid'],c.get('timestamp',''))
    if c.get('person'): return "%s 著作"%(c.get('person'))
    return c.get('source','?')

def load_rag(cfg):
    """向后兼容：默认加载 A 轨 globs。"""
    return load_rag_globs(globs_for_track(cfg,'A'))

def globs_for_track(cfg, track):
    """双轨(R-A6修订1A.5)：A轨=权威29部；full轨=A轨+121部版本待核。
    无 dual_track 配置时回退旧 rag_globs，向后兼容。"""
    dt = cfg.get('dual_track')
    if not dt:
        return cfg['rag_globs']
    if track == 'full':
        return dt['full_track']['globs']
    return dt['A_track']['globs']

# 网页抓取噪声：121部版本待核库里约3.9%片段混入了资源站导航。
# 分两类：付费墙=正文到此为止(截尾)；导航行=整行删除(可能在开头/正文间)。
# 只在检索时清洗内存副本，不改磁盘库、不碰原版、不动基线。
CUT_MARKERS=['非注册付费用户','仅能浏览前500字','请注册或付费','注册或付费',
             '更多内容，请','购买此书']           # 付费墙：截到此处
NAV_MARKERS=['本书全文检索','中药100(','中医资源网','上一篇','下一篇','版权所有',
             '扫码关注','下载：','下载:','本书全文','全文检索','中医古籍阅读']  # 导航：删整行

def clean_chunk_text(t):
    """删导航行+截付费墙，保留夹在中间的正文；纯导航片段返回空串。"""
    if not t: return t
    t=t.replace('\\n','\n')
    # 1) 付费墙截尾
    cut=len(t)
    for m in CUT_MARKERS:
        i=t.find(m)
        if 0<=i<cut: cut=i
    t=t[:cut]
    # 2) 导航行整行删除
    lines=[ln for ln in t.split('\n')
           if not any(m in ln for m in NAV_MARKERS)]
    t='\n'.join(lines).strip().rstrip('。.…·-—　 ')
    return t

def load_rag_globs(globs,keep_noise=False):
    recs=[]
    for g in globs:
        pat=g if os.path.isabs(g) else os.path.normpath(os.path.join(ROOT,g))
        for f in glob.glob(pat):
            for line in open(f,encoding='utf-8'):
                line=line.strip()
                if not line: continue
                c=json.loads(line)
                if not keep_noise:
                    cleaned=clean_chunk_text(c.get('text',''))
                    if not cleaned: continue          # 纯导航片段整条跳过
                    c['text']=cleaned                  # 混合片段保留干净正文
                recs.append(c)
    return recs

def level_of(c):
    """来源等级标注：version_pending 引文显式降级。"""
    if c.get('verify_status')=='version_pending' or 'version_pending' in (c.get('source_level') or []):
        return '版本待核·仅作参考(no_image_provenance)'
    return '权威(A轨)'

def query(kw,topn=5,tier='all',track='A',cfg=None):
    cfg=cfg or load_cfg()
    kw_t=to_trad(kw)
    rows=load_rag_globs(globs_for_track(cfg,track))
    hits=[]
    for c in rows:
        if tier=='verified' and c.get('verify_status')!='verified': continue
        text=c.get('text','')
        n=text.count(kw_t)
        if n: hits.append((n,c))
    hits.sort(key=lambda x:-x[0])
    return kw_t,hits[:topn],len(rows)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('keyword')
    ap.add_argument('--top',type=int,default=5)
    ap.add_argument('--tier',default='all',choices=['all','verified'])
    ap.add_argument('--track',default='A',choices=['A','full'],
                    help='A=权威29部(默认); full=A+121部版本待核(扩充参考)')
    ap.add_argument('--json',action='store_true')
    a=ap.parse_args()
    kw_t,hits,nrows=query(a.keyword,a.top,a.tier,a.track)
    if a.json:
        json.dump([dict(hit=n,source=source_of(c),verify_status=c.get('verify_status'),
                        source_level=level_of(c),original_image=c.get('original_image'),
                        text=c.get('text','')[:400])
                   for n,c in hits],sys.stdout,ensure_ascii=False,indent=1); print(); return
    print("查询「%s」(归一:%s) [%s轨·库%d条] → 召回 %d 条：\n"%
          (a.keyword,kw_t,a.track,nrows,len(hits)))
    for i,(n,c) in enumerate(hits,1):
        t=c.get('text',''); idx=t.find(kw_t)
        s,e=max(0,idx-70),min(len(t),idx+180)
        print("[%d] %s | 命中%d | verify=%s | 来源:%s"%(
            i,source_of(c),n,c.get('verify_status'),level_of(c)))
        print("    …%s…"%t[s:e])
        if c.get('original_image'): print("    影像:",c['original_image'])
        print()

if __name__=='__main__': main()
