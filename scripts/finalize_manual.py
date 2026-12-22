#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对28味待人工项，逐味核验 manifest 当前主图对错（多通道投票），输出定稿判定。"""
import sys, os, json, glob, time, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_manual_candidates as vc

BASE = glob.glob(os.path.join(vc.ROOT, '100本*照片'))[0]
BASE_NAME = os.path.basename(BASE)  # 100本愺照片
MAN = os.path.join(BASE, 'herb_manifest.json')

def norm_rel(sf):
    """manifest 的 source_file 可能带 '100本愺照片/' 前缀，统一成相对 BASE 的路径。"""
    if not sf:
        return sf
    sf = sf.replace('\\', '/')
    if sf.startswith(BASE_NAME + '/'):
        return sf[len(BASE_NAME) + 1:]
    return sf
man = json.load(open(MAN, encoding='utf-8'))

# 28味待人工名单（从汇总md解析）
txt = open(os.path.join(BASE, '视觉终审汇总.md'), encoding='utf-8').read()
names = []
for line in txt.splitlines():
    if line.startswith('|') and ('待人工' in line):
        n = line.split('|')[1].strip()
        if n and n not in ('药材名', '名称') and n not in names:
            names.append(n)
print(f'待人工 {len(names)} 味: {names}', flush=True)

def vote(name, rel, rounds=4):
    p = os.path.join(BASE, rel)
    if not os.path.exists(p):
        return 'NOFILE', {}, [rel]
    votes, det = [], []
    for i in range(rounds):
        prefer = 'gate' if i % 2 == 0 else 'kimi'
        r = vc.check_one(name, rel, p, prefer)
        if r['verdict']:
            votes.append(r['verdict'])
            det.append(f"{prefer}:{r['verdict']}({r['actual'][:22]})")
        time.sleep(1.5)
    from collections import Counter
    c = Counter(votes)
    final = c.most_common(1)[0][0] if c else 'ERR'
    return final, dict(c), det

results = []
for idx, n in enumerate(names, 1):
    e = man.get(n, {})
    sf = e.get('source_file', '')
    if not sf or not os.path.exists(os.path.join(BASE, norm_rel(sf))):
        results.append({'name': n, 'source': sf, 'final': 'NOFILE', 'votes': {}, 'note': e.get('note','')[:50]})
        print(f'[{idx}/{len(names)}] {n}: NOFILE ({sf})', flush=True)
        continue
    final, c, det = vote(n, sf, 4)
    results.append({'name': n, 'source': sf, 'final': final, 'votes': c,
                    'detail': det, 'note': e.get('note','')[:50], 'status': e.get('status')})
    print(f'[{idx}/{len(names)}] {n}: {final} {c} | {sf}', flush=True)
    for d in det: print('     ', d, flush=True)

with open(os.path.join(BASE, 'manual_final_results.json'), 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print('\n=== 定稿汇总 ===', flush=True)
from collections import Counter
print(Counter(r['final'] for r in results), flush=True)
for r in results:
    if r['final'] == '正确':
        print(f"  ★可翻案 {r['name']}: {r['source']}", flush=True)
print('已保存 manual_final_results.json', flush=True)
