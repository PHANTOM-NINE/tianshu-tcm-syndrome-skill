#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并原始190味高清库 + 大医网374味补图 -> 统一 herb_manifest.json
规则: 原库ok优先(2816x2112), 大医网补图仅填充原库缺失的药; needs_review保留。
"""
import json, os, shutil, time

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
ORIG = f'{BASE}/herb_manifest.json'
DAYI = f'{BASE}/herb_manifest_dayi.json'
BAK = f'{BASE}/herb_manifest_orig190.json'

orig = json.load(open(ORIG, encoding='utf-8'))
dayi = json.load(open(DAYI, encoding='utf-8'))

if not os.path.exists(BAK):
    shutil.copy2(ORIG, BAK)
    print(f'已备份原库 -> {BAK}')

merged = dict(orig)          # 原库优先
added = []
for nm, rec in dayi.items():
    if nm in merged and merged[nm].get('status') in ('ok', 'needs_review'):
        continue             # 原库已有，不覆盖
    merged[nm] = rec
    added.append(nm)

# 统计
ok = [n for n, v in merged.items() if v.get('status') == 'ok']
review = [n for n, v in merged.items() if v.get('status') == 'needs_review']
highres = [n for n in ok if merged[n].get('width', 0) >= 800]

with open(ORIG, 'w', encoding='utf-8') as f:
    json.dump(merged, f, ensure_ascii=False, indent=2)

print(f'合并完成: 总 {len(merged)} 味')
print(f'  status=ok: {len(ok)} 味 (其中短边/宽≥800高清 {len(highres)} 味)')
print(f'  needs_review: {len(review)} 味 -> {review}')
print(f'  大医网新增: {len(added)} 味')
print(f'输出: {ORIG}')
