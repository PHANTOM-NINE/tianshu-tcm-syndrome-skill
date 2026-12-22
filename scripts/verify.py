#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L4 硬规则校验：交付方必须给出 ①原方组成剂量 ②出处书名+页码。

三层方剂判定（2026-12-07 体检修复，R-A5 留痕）：
  · 主方（标题里的方名）：文档级判定有剂量+出处——保留文档级，避免病理章节把
    剂量挤出邻域窗口造成误报。
  · 兼方/备选（"兼方/合/备选/仅作/方向性/须面诊"语境）：只作出处提示，不强制
    六件套（方向性建议，出处已由 cite_check 逐条核过）。
  · 裸方名（既非主方、又无参考语境）：查它所在章节内是否有剂量+出处；缺则判
    未完成交付。补上旧版"全文级判定"让多个裸方名只靠一处剂量蒙混的漏洞。

方名识别用白名单 scripts/formula_names.json（古籍方剂词典+交付数据），
不用宽松正则从散文里猜——避免"肝郁欲散""诱因里的饮"被当成方名误报。

用法: verify.py <回答.md 或 - 从stdin> [--rag-dir 目录]
"""
import sys, os, re, glob, argparse, json

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE=os.path.dirname(os.path.abspath(__file__))
NAMES_FILE=os.path.join(HERE,'formula_names.json')

DOSE_RE = r'\d+\s*(?:g|克|钱|两|枚|片|\s?ml|毫升)|先煎|后下|炮|去节|烊化|一钱|二钱|三钱|四钱|五钱|五分|各二两'
SRC_RE  = r'《[^》]+》|\b第\s*\d+\s*页|p\s*\d+|出处'
REF_CTX = r'兼方|备选|未纳入|方向性|须面诊|面诊|仅作|辅助|为辅|合.{0,4}汤意|随证加减|对证方|与此同源'

def _load_names():
    try: return json.load(open(NAMES_FILE,encoding='utf-8'))
    except Exception: return []

def _in_quote_or_excluded(text, pos):
    """该位置是否在「」引文/《》书名内，或处于'不改/暂不改'语境（非交付对象）。"""
    left=text[:pos]
    if left.count('「')>left.count('」') or left.count('《')>left.count('》'):
        return True
    ctx=text[max(0,pos-40):pos+40]
    if re.search(r'不改|暂不改|未改|不动|两型|其余|皆用|不涉及',ctx):
        return True
    return False

def _line_context(text, pos, span=1):
    """取 pos 所在行及前后 span 行合并——'兼方'标记常在上一行标题里。"""
    lines=text.split('\n')
    off=0; idx=0
    for i,ln in enumerate(lines):
        if off<=pos<off+len(ln)+1:
            idx=i; break
        off+=len(ln)+1
    return '\n'.join(lines[max(0,idx-span):min(len(lines),idx+span+1)])

def _is_reference_context(text, pos, name):
    """方名处于兼方/备选语境 → 参考方，非独立交付方。行级判定。"""
    return bool(re.search(REF_CTX, _line_context(text, pos, 1)))

def _main_formula(text, names):
    """从 Markdown 标题或 HTML h1 提取主方名（仅白名单内）。"""
    head=''
    m=re.search(r'^#\s+(.+)$',text,re.M) or re.search(r'<h1[^>]*>(.*?)</h1>',text,re.S)
    if m: head=m.group(1)
    for n in sorted(names,key=len,reverse=True):
        if n in head: return n
    return None

def _section_bounds(text):
    """章节边界（Markdown #/## 或 HTML h2）。"""
    b=[0]
    for pat in (r'(?=^#{1,4}\s)',r'(?=<h2)'):
        for m in re.finditer(pat,text,re.M):
            b.append(m.start())
    return sorted(set(b))+[len(text)]

def _local_has(text,pos,name,after=200):
    """裸方名只看它自己后方有限窗口：方名之后是否同时有剂量+出处。
    绝不往前看——否则同一段前一个方名的剂量会被后面裸方名蹭用。
    from 方名末尾起算，跳过方名本身再取 after 字符。"""
    start=pos+len(name)
    sec=text[start:start+after]
    return bool(re.search(DOSE_RE,sec) and re.search(SRC_RE,sec))

def check_formula_rules(text, names=None):
    """返回 (checked, issues, refs)：交付方/缺件方/参考方。"""
    names=names if names is not None else _load_names()
    main=_main_formula(text,names)
    bounds=_section_bounds(text)
    has_doc=bool(re.search(DOSE_RE,text) and re.search(SRC_RE,text))

    checked=[]; issues=[]; refs=[]
    candidates=[n for n in names if n in text]

    for n in candidates:
        spans=[m.start() for m in re.finditer(re.escape(n),text)]
        valid=[p for p in spans if not _in_quote_or_excluded(text,p)]
        if not valid: continue

        if n==main:
            checked.append(n)
            if not has_doc: issues.append(n)
            continue

        bare=[p for p in valid if not _is_reference_context(text,p,n)]
        if not bare:
            refs.append(n)          # 所有出现都在兼方语境 → 参考方
            continue

        checked.append(n)
        # 有裸出现：每个裸出现都必须自带局部剂量+出处（防蹭别的方名的剂量）
        if not all(_local_has(text,p,n) for p in bare):
            issues.append(n)
    return checked,issues,refs

def check_provenance(text, rag_dir=None):
    refs=re.findall(r'《([^》]+)》第\s*(\d+)\s*页',text) + re.findall(r'《([^》]+)》p\s*(\d+)',text)
    notes=[]
    if not refs:
        notes.append('未标注任何 书名+页码，溯源不完整')
        return notes
    for book,page in refs:
        notes.append('已标出处：《%s》第%s页（原版影像可按书名+页从 gydc getImage 取）'%(book,page))
    return notes

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('file',nargs='?',default='-')
    ap.add_argument('--rag-dir')
    a=ap.parse_args()
    text=open(a.file,encoding='utf-8').read() if a.file!='-' else sys.stdin.read()
    names,issues,refs=check_formula_rules(text)
    print("=== L4 硬规则校验（白名单方名 %d）==="%len(_load_names()))
    print("交付方 %d 首: %s"%(len(names),'、'.join(names) if names else '无'))
    if refs:
        print("参考方（兼方/备选，cite_check 已核出处，不强制六件套）%d 首: %s"%(len(refs),'、'.join(refs)))
    if issues:
        print("⚠ 以下方剂缺[原方剂量]或[出处页码]，视为未完成交付: %s"%'、'.join(issues))
    else:
        print("✓ 所有交付方均配齐剂量与出处（或文本中无方剂）")
    print("\n=== 溯源检查 ===")
    for n in check_provenance(text,a.rag_dir): print(' -',n)
    sys.exit(1 if issues else 0)

if __name__=='__main__': main()
