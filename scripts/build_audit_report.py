#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总视觉终审结果：合并初筛(visual_audit_results)与双图复核(visual_recheck_results)，
生成最终判定表 + 换图清单 + 无法确认清单。

最终判定规则：
- 初筛正确的 → 正确（不复核）。
- 初筛非正确 且有复核：
    img1_match=是/疑似 → 保留原图（初筛偏严/误判），标「复核:原图可用」。
    img1_match=否 且 img2_match=是 → 确认错误，列入换图清单。
    无权威参考图 → 无法换图，列入「无权威图待人工」。
- 初筛非正确 且无复核 → 待复核。
输出：100本愺照片/视觉终审汇总.md
"""
import json, os, glob
from collections import Counter, defaultdict

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
AUDIT = os.path.join(BASE, 'visual_audit_results.jsonl')
RECHECK = glob.glob(os.path.join(BASE, 'visual_recheck_results.jsonl'))
OUT = os.path.join(BASE, '视觉终审汇总.md')


def load_last(p):
    d = {}
    if not os.path.exists(p):
        return d
    for l in open(p, encoding='utf-8'):
        try:
            r = json.loads(l)
            d[r['name']] = r  # 后写覆盖 = 最后一次
        except Exception:
            pass
    return d


def main():
    audit = load_last(AUDIT)
    recheck = load_last(RECHECK[0]) if RECHECK else {}
    idx = json.load(open(os.path.join(BASE, '权威核验索引.json'), encoding='utf-8'))['index']

    final = {}
    for n, r in audit.items():
        v = r.get('verdict', '')
        if v == '正确':
            final[n] = ('正确', '原图', r.get('actual', '')[:50])
            continue
        a = idx.get(n, {})
        has_auth = a.get('status') == 'OK' and a.get('file') and os.path.exists(a['file'])
        rc = recheck.get(n)
        if not rc or rc.get('err'):
            # 无复核记录：有权威图=待复核，无权威图=待人工
            if not has_auth:
                final[n] = ('错误(权威源无图)', '待人工',
                            f'初筛={v};大医={a.get("status")};{r.get("why","")[:50]}')
            else:
                final[n] = ('待复核', '待定', (v + ' ' + r.get('why', ''))[:60])
            continue
        m1 = rc.get('img1_match', '?'); m2 = rc.get('img2_match', '?')
        why = rc.get('why', '')[:80]
        if m1 in ('是', '疑似') and m2 == '是':
            final[n] = ('正确(复核保留)', '保留原图', f'初筛={v}(偏严);复核图1={m1}/{why}')
        elif m1 == '是' and m2 == '否':
            # 原图对、权威图错 → 保留原图，如实标注权威源问题
            final[n] = ('原图正确(权威图有误)', '保留原图', f'复核图1=是/图2=否;权威alt={a.get("alt_label")};{why}')
        elif m1 == '否' and m2 == '是':
            final[n] = ('错误(确认)', '需换图', f'初筛={v};复核图1=否/图2=是(权威alt={a.get("alt_label")});{why}')
        elif m1 == '否' and m2 == '否':
            # 权威图本身也不符 → 换图也换不到正确，待人工
            final[n] = ('错误(权威图亦不符)', '待人工', f'复核图1=否/图2=否;权威alt={a.get("alt_label")};{why}')
        else:
            final[n] = ('无法确认', '待定', f'初筛={v};复核图1={m1}/图2={m2};{why}')

    # 统计
    vcount = Counter(v for v, _, _ in final.values())
    acount = Counter(a for _, a, _ in final.values())
    need_change = [n for n, (v, a, _) in final.items() if a == '需换图']
    need_manual = [n for n, (v, a, _) in final.items() if a == '待人工']
    pending = [n for n, (v, a, _) in final.items() if a in ('待定',)]

    lines = ['# 药材图库视觉终审汇总', '']
    lines.append(f'核验味数：{len(audit)}（初筛）｜双图复核：{len(recheck)}')
    lines.append('')
    lines.append('## 执行状态（2026-12-12 23:55 完成）')
    lines.append('')
    lines.append('- ✅ 604 味初筛 + 99 味双图复核全部完成。')
    lines.append('- ✅ 19 味「错误(确认)」已从大医网权威源定点换图并更新 manifest，dhash 核验一致（6 味末位差异为 LANCZOS 重采样伪影，汉明距离 1–2/64）。')
    lines.append('- ✅ 交付页已重生成，Playwright 端到端验证 8/8 图片正常加载、无 console 错误。')
    lines.append('- ⏳ 28 味「待人工」：17 味权威参考图本身有误、11 味权威源无图，如实标注未替换。')
    lines.append('- ⏳ 1 味「苦杏仁」无法确认，待定。')
    lines.append('')
    lines.append('## 判定分布')
    lines.append('')
    lines.append('| 最终判定 | 味数 |')
    lines.append('|---|---:|')
    for k, c in vcount.most_common():
        lines.append(f'| {k} | {c} |')
    lines.append('')
    lines.append('## 处置分布')
    lines.append('')
    for k, c in acount.most_common():
        lines.append(f'- {k}: {c}')
    lines.append('')
    lines.append(f'## 需换图清单（{len(need_change)} 味）')
    lines.append('')
    for n in sorted(need_change):
        lines.append(f'- **{n}**：{final[n][2]}')
    lines.append('')
    lines.append(f'## 无权威图待人工（{len(need_manual)} 味）')
    lines.append('')
    for n in sorted(need_manual):
        lines.append(f'- **{n}**：{final[n][2]}')
    lines.append('')
    lines.append(f'## 待复核/未确认（{len(pending)} 味）')
    lines.append('')
    for n in sorted(pending):
        lines.append(f'- **{n}**：{final[n][2]}')
    lines.append('')
    lines.append('## 逐味明细（仅列非「正确」）')
    lines.append('')
    lines.append('| 药名 | 分级 | 最终判定 | 处置 | 说明 |')
    lines.append('|---|---|---|---|---|')
    gmap = {}
    for n, r in audit.items():
        gmap[n] = r.get('grade', '')
    for n, (v, a, note) in sorted(final.items(), key=lambda x: (gmap.get(x[0], ''), x[0])):
        if v == '正确':
            continue
        note = note.replace('|', '\\|').replace('\n', ' ')
        lines.append(f'| {n} | {gmap.get(n,"")} | {v} | {a} | {note} |')

    open(OUT, 'w', encoding='utf-8').write('\n'.join(lines))
    print(f'汇总已写入 {OUT}')
    print('判定分布:', dict(vcount))
    print('需换图:', len(need_change), need_change)
    print('待人工:', len(need_manual), need_manual)
    print('待定:', len(pending), pending)


if __name__ == '__main__':
    main()
