#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""聚合已有的候选图判定 + 投票定稿 + manifest，输出28味待人工项的核对定稿表。纯本地计算。"""
import json, glob, os
from collections import defaultdict

ROOT = '/Users/nine/Downloads/中医skill制作/中医辨证问诊'
BASE = glob.glob(os.path.join(ROOT, '100本*照片'))[0]
BN = os.path.basename(BASE)

def norm(sf):
    if not sf: return sf
    sf = sf.replace('\\', '/')
    return sf[len(BN)+1:] if sf.startswith(BN + '/') else sf

man = json.load(open(os.path.join(BASE, 'herb_manifest.json'), encoding='utf-8'))
crows = [json.loads(l) for l in open(os.path.join(BASE, 'manual_candidate_results.jsonl'), encoding='utf-8')]
votes = json.load(open(os.path.join(BASE, 'manual_dispute_votes.json'), encoding='utf-8'))

# 投票定稿: (name, rel) -> final
vmap = {(v['name'], norm(v['rel'])): v['final'] for v in votes}

# 按味聚合候选
by = defaultdict(list)
for r in crows:
    by[r['name']].append((norm(r['rel']), r['verdict'] or 'ERR', (r.get('actual') or '')[:38]))

# 28味名单
txt = open(os.path.join(BASE, '视觉终审汇总.md'), encoding='utf-8').read()
names = []
for line in txt.splitlines():
    if line.startswith('|') and '待人工' in line:
        n = line.split('|')[1].strip()
        if n and n not in ('药材名','名称') and n not in names:
            names.append(n)

print(f'待人工 {len(names)} 味核对定稿\n' + '='*80)
summary = []
for n in names:
    cur = norm(man.get(n, {}).get('source_file',''))
    cands = by.get(n, [])
    # 每候选的最终判定（投票覆盖）
    judged = []
    for rel, vd, actual in cands:
        fin = vmap.get((n, rel), vd)
        judged.append((rel, fin, actual))
    correct = [x for x in judged if x[1] == '正确']
    cur_j = next((x for x in judged if x[0] == cur), None)
    summary.append({'name': n, 'current': cur, 'current_verdict': cur_j[1] if cur_j else '?',
                    'correct_imgs': [x[0] for x in correct], 'all_judged': judged})
    flag = '★可翻案' if correct else '✗无正确图'
    cur_state = f'当前图={cur_j[1]}' if cur_j else '当前图=未测'
    print(f'\n{flag} {n} [{cur_state}] 当前={cur}')
    for rel, fin, actual in judged:
        mk = '★' if fin=='正确' else ' '
        vote_tag = '(投票定稿)' if (n,rel) in vmap else ''
        print(f'   {mk} {fin:6s} {rel} {vote_tag} | {actual}')

with open(os.path.join(BASE,'manual_audit_final.json'),'w',encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

print('\n'+'='*80)
print('=== 核对定稿汇总 ===')
print('有正确图可翻案:', [s['name'] for s in summary if s['correct_imgs']])
print('确无正确图(维持待人工):', [s['name'] for s in summary if not s['correct_imgs']])
print('当前图本身判正确:', [s['name'] for s in summary if s['current_verdict']=='正确'])
