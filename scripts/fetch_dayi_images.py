#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按药典600/教材800常用药清单，从大医网(中国医药信息查询平台)补齐高清真实药材图。
图源: https://www.dayi.org.cn/cmedical/{id}  主图带 alt=药名 标注，药名与图严格对应。
原图: 去掉 ?x-oss-process=... 缩略参数取 1080x810 高清原图。
用法:
    python3 fetch_dayi_images.py --plan     # 只规划，输出待补清单
    python3 fetch_dayi_images.py --run      # 执行下载+核验+入库
"""
import os, sys, json, re, time, argparse, hashlib, urllib.request, urllib.parse, concurrent.futures
from PIL import Image
from io import BytesIO

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
INDEX = f'{BASE}/dayi_index.json'
MANIFEST = f'{BASE}/herb_manifest.json'
TARGET_LIST = '/tmp/target_list.json'
OUTDIR = f'{BASE}/药材照片_大医补全'
NEW_MANIFEST = f'{BASE}/herb_manifest_dayi.json'
REPORT = f'{BASE}/补图质检报告.md'

UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36',
      'Referer': 'https://www.dayi.org.cn/'}
# 主图 alt=药名 标注；路径两种: /img/ 与 /public/uploads/；允许末尾查询参数
IMG_PAT = re.compile(r'<img[^>]*src="(https://image\.dayi\.org\.cn/(?:img|public/uploads)/[^"?]+\.(?:jpg|jpeg|png))[^"]*"[^>]*alt="([^"]*)"', re.I)

def fetch(url, timeout=20, retry=3):
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception:
            time.sleep(0.8 * (i + 1))
    return None

def dhash(img):
    g = img.convert('L').resize((9, 8))
    px = list(g.getdata())
    bits = ''.join('1' if px[r*9+c] > px[r*9+c+1] else '0' for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'

def load_data():
    idx = json.load(open(INDEX, encoding='utf-8'))['index']
    manifest = json.load(open(MANIFEST, encoding='utf-8'))
    tl = json.load(open(TARGET_LIST, encoding='utf-8'))
    return idx, manifest, tl

def build_plan():
    idx, manifest, tl = load_data()
    target = tl['target']
    # 现有库已有 ok 图的药
    have = {nm for nm, v in manifest.items() if v.get('status') == 'ok'}
    need = []
    for nm in sorted(target):
        if nm in have:
            continue
        hid = idx.get(nm)
        need.append((nm, hid))
    no_id = [nm for nm, hid in need if not hid]
    with_id = [(nm, hid) for nm, hid in need if hid]
    print(f'目标清单: {len(target)} 味')
    print(f'现有库已有真图(ok): {len(have)} 味')
    print(f'需要补图: {len(need)} 味  (大医网有ID {len(with_id)} / 无ID {len(no_id)})')
    print(f'\n--- 大医网无ID的 {len(no_id)} 味(需换源或人工) ---')
    print('、'.join(no_id))
    print(f'\n--- 有ID待采 {len(with_id)} 味(前40) ---')
    print('、'.join(nm for nm, _ in with_id[:40]))
    json.dump({'need': need, 'with_id': with_id, 'no_id': no_id,
               'have': sorted(have), 'target': target},
              open('/tmp/fetch_plan.json', 'w', encoding='utf-8'), ensure_ascii=False)
    return need, with_id, no_id

def fetch_one(nm, hid):
    """抓单味主图，返回 (nm, record or None, msg)"""
    html = fetch(f'https://www.dayi.org.cn/cmedical/{hid}')
    if not html:
        return nm, None, '详情页抓取失败'
    h = html.decode('utf-8', 'ignore')
    imgs = IMG_PAT.findall(h)
    # 主图: alt 与药名严格对应(相等 或 互为包含，处理"炙黄芪"等炮制前缀)
    main = None
    for url, alt in imgs:
        alt = alt.strip()
        if alt == nm or (nm in alt and len(alt) - len(nm) <= 2) or (alt in nm and len(nm) - len(alt) <= 2):
            main = (url, alt)
            break
    if not main:
        return nm, None, '无alt=药名主图(alts=' + '|'.join(a for _, a in imgs[:4]) + ')'
    url, alt = main
    # 取原图
    img_bytes = fetch(url)
    if not img_bytes:
        return nm, None, '图片下载失败'
    try:
        im = Image.open(BytesIO(img_bytes))
        w, hh = im.size
        fmt = im.format
        im.load()
    except Exception as e:
        return nm, None, f'图片解码失败:{e}'
    if w < 400 or hh < 300:
        return nm, None, f'分辨率过低:{w}x{hh}'
    ext = {'JPEG': 'jpg', 'PNG': 'png'}.get(fmt)
    if not ext:
        return nm, None, f'格式不支持:{fmt}'
    fn = f'{nm}.{ext}'
    path = os.path.join(OUTDIR, fn)
    with open(path, 'wb') as f:
        f.write(img_bytes)
    rec = {
        'raw_name': nm, 'alt_label': alt,
        'source_file': f'100本愺照片/药材照片_大医补全/{fn}',
        'source_url': url, 'source_page': f'https://www.dayi.org.cn/cmedical/{hid}',
        'size': f'{w}x{hh}', 'width': w, 'height': hh,
        'mime': f'image/{ "jpeg" if ext=="jpg" else "png"}',
        'bytes': len(img_bytes), 'dhash': dhash(im),
        'status': 'ok', 'note': '大医网带alt标注主图，药名与图严格对应',
    }
    return nm, rec, 'ok'

def run():
    need, with_id, no_id = build_plan()
    os.makedirs(OUTDIR, exist_ok=True)
    results = {}
    failed = []
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_one, nm, hid): nm for nm, hid in with_id}
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            nm = futs[fut]
            try:
                _, rec, msg = fut.result()
            except Exception as e:
                _, rec, msg = nm, None, f'异常:{e}'
            done += 1
            if rec:
                results[nm] = rec
            else:
                failed.append((nm, msg))
            if done % 20 == 0 or done == len(with_id):
                print(f'  进度 {done}/{len(with_id)}  成功{len(results)} 失败{len(failed)}  {time.time()-t0:.0f}s')
    # 写出补充 manifest
    with open(NEW_MANIFEST, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    # 质检报告
    ok = results
    lowres = [n for n, r in ok.items() if r['width'] < 800]
    dup = {}
    for n, r in ok.items():
        dup.setdefault(r['dhash'], []).append(n)
    dup_groups = [v for v in dup.values() if len(v) > 1]
    lines = [
        '# 药材补图质检报告（大医网批次）', '',
        f'- 目标清单: {len(need)+len([1 for _ in []])} 味需补',
        f'- 大医网有ID: {len(with_id)}，成功下载核验: {len(ok)}，失败: {len(failed)}',
        f'- 无ID需换源: {len(no_id)} 味',
        f'- 平均下载耗时: {time.time()-t0:.0f}s', '',
        '## 核验标准',
        '- 主图 alt 标注与药名严格对应（相等或炮制前缀差异≤2字）',
        '- 原图分辨率 ≥400x300（去掉OSS缩略参数）',
        '- PIL 解码 + 感知哈希去重', '',
        '## 低分辨率(<800宽)药品', '、'.join(lowres) if lowres else '无', '',
        '## 感知哈希重复组(可能同图)',
        ('\n'.join('、'.join(g) for g in dup_groups) if dup_groups else '无'), '',
        '## 失败清单',
        '\n'.join(f'- {n}: {m}' for n, m in failed) if failed else '无', '',
        '## 无ID清单', '、'.join(no_id) if no_id else '无',
    ]
    open(REPORT, 'w', encoding='utf-8').write('\n'.join(lines))
    print(f'\n完成: 成功 {len(ok)} / 失败 {len(failed)} / 无ID {len(no_id)}')
    print(f'补充manifest: {NEW_MANIFEST}')
    print(f'质检报告: {REPORT}')
    print(f'失败样例:', failed[:15])

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', action='store_true')
    ap.add_argument('--run', action='store_true')
    args = ap.parse_args()
    if args.plan:
        build_plan()
    elif args.run:
        run()
    else:
        build_plan()
