#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量合并: 原库190(备份) + 大医374 + 补采2 -> 每条唯一药名保留所有来源图。
主记录用最优图(分辨率高优先)，其余来源图归入 additional_images[]。
"""
import json, os
BASE='100本愺照片'
orig=json.load(open(f'{BASE}/herb_manifest_orig190.json',encoding='utf-8'))
dayi=json.load(open(f'{BASE}/herb_manifest_dayi.json',encoding='utf-8'))
merged={}
def quality(r): return (r.get('width',0)*r.get('height',0), r.get('bytes',0))
for src in (orig, dayi):
    for nm,rec in src.items():
        if nm not in merged:
            merged[nm]=dict(rec); merged[nm]['additional_images']=[]
            continue
        main=merged[nm]
        # 同名不同来源，hash不同 -> 保留为附加图
        if rec.get('dhash')!=main.get('dhash') and any(
            rec.get('source_file')!=x.get('source_file') for x in main['additional_images']):
            main['additional_images'].append(dict(rec))
        elif rec.get('dhash')!=main.get('dhash') and not main['additional_images']:
            main['additional_images'].append(dict(rec))
# 主记录按质量重选(最高分辨率做主图)
for nm,main in merged.items():
    pool=[main]+main['additional_images']
    best=max(pool,key=quality)
    if best is not main:
        others=[r for r in pool if r is not best]
        # 用best内容替换main但保留additional_images结构
        newmain=dict(best); newmain['additional_images']=[r for r in others]
        merged[nm]=newmain
json.dump(merged,open(f'{BASE}/herb_manifest.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
ok=[n for n,v in merged.items() if v.get('status')=='ok']
multi=[(n,len(v['additional_images'])) for n,v in merged.items() if v.get('additional_images')]
print(f'全量合并: {len(merged)}味, ok={len(ok)}, 一药多图={len(multi)}味')
print(f'  多图示例: {multi[:12]}')
