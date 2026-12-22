#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对争议项做多通道多数投票复核（gate + kimi 交替），输出定稿判定。"""
import sys, os, json, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_manual_candidates as vc

BASE = glob.glob(os.path.join(vc.ROOT, '100本*照片'))[0]

def vote(name, rel, rounds=4):
    p = os.path.join(BASE, rel)
    votes = []
    details = []
    for i in range(rounds):
        prefer = 'gate' if i % 2 == 0 else 'kimi'
        r = vc.check_one(name, rel, p, prefer)
        v = r['verdict']
        if v:
            votes.append(v)
            details.append(f"{prefer}:{v}({r['actual'][:25]})")
        time.sleep(2)
    from collections import Counter
    c = Counter(votes)
    final = c.most_common(1)[0][0] if c else ''
    return final, dict(c), details

if __name__ == '__main__':
    # 争议项：射干两图、草乌叶、青霜、大医补全的17味中gate判错误但值得异议的
    disputes = [
        ('射干', '权威参考图/射干.jpg'),
        ('射干', '藥材照片/射干.jpg'),
        ('草乌叶', '药材照片_中医百科补全/草乌叶.jpg'),
        ('青霜', '藥材照片/青霜.jpg'),
        ('荷叶', '药材照片_大医补全/荷叶.jpg'),
        ('蜂房', '药材照片_中医百科补全/蜂房.jpg'),
        ('砒石', '药材照片_中医百科补全/砒石.jpg'),
        ('青木香', '药材照片_大医补全/青木香.jpg'),
    ]
    out = []
    for n, rel in disputes:
        final, c, det = vote(n, rel, 4)
        out.append({'name': n, 'rel': rel, 'final': final, 'votes': c, 'details': det})
        print(f'{n} [{os.path.basename(rel)}]: {final} {c}', flush=True)
        for d in det:
            print('   ', d, flush=True)
    with open(os.path.join(BASE, 'manual_dispute_votes.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print('已保存 manual_dispute_votes.json')
