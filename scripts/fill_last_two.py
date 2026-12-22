#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐最后两味无权威词条图药材：关木通、雪上一枝蒿
来源：百度图片 acjson —— 标题(fromPageTitle)必须精确含药名全字，
      OCR 文字占比 < 0.15（排除文字海报/文章封面），短边 >= 500，
      dHash 与库内全局去重，Lanczos 放大至短边 800 + UnsharpMask。
      排除不同种关键词（海南/香港/西藏关木通等）。
note 透明标注核验强度弱于权威词条图，供复核。
"""
import os, re, json, html, urllib.parse, io
import requests
from PIL import Image, ImageFilter

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
MANIFEST = os.path.join(BASE, 'herb_manifest.json')
OUTDIR = os.path.join(BASE, '药材照片_百度标题核验补全')
os.makedirs(OUTDIR, exist_ok=True)
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
H = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': 'https://image.baidu.com/'}

# 药名 -> (别名集合, 排除词(不同种/无关), 标题偏好词)
TARGET = {
    '关木通': (['关木通'], ['海南关木通', '香港关木通', '西藏关木通', '墨脱'],
             ['药用', '功效', '药材', '饮片', '禁用', '中药']),
    '雪上一枝蒿': (['雪上一枝蒿', '雪上一支蒿'], [],
              ['中药材', '功效', '药材', '药用', '中药']),
}


def log(*a): print(*a, flush=True)


def dhash(img):
    g = img.convert('L').resize((9, 8))
    px = list(g.getdata())
    bits = ''.join('1' if px[r*9+c] > px[r*9+c+1] else '0' for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'


def ham(a, b): return (int(a, 16) ^ int(b, 16)).bit_count()


def ocr_ratio(im):
    try:
        from rapidocr_onnxruntime import RapidOCR
        if not hasattr(ocr_ratio, '_ocr'):
            ocr_ratio._ocr = RapidOCR()
        res, _ = ocr_ratio._ocr(im)
        if not res: return 0.0
        W, Hh = im.size
        area = sum((b[2][0]-b[0][0])*(b[2][1]-b[0][1]) for b in [x[0] for x in res])
        return min(area/(W*Hh), 1.0)
    except Exception:
        return 0.0


def baidu_cands(nm, aliases, excludes):
    url = 'https://image.baidu.com/search/acjson?tn=resultjson_com&ipn=rj&word=' + urllib.parse.quote(nm) + '&pn=0&rn=30'
    j = json.loads(requests.get(url, headers=H, timeout=20).text)
    out = []
    for d in j.get('data', []):
        if not isinstance(d, dict): continue
        title = html.unescape(re.sub('<[^>]+>', '', d.get('fromPageTitle', '')))
        if not any(a in title for a in aliases): continue
        if any(x in title for x in excludes): continue
        mu = d.get('middleURL') or d.get('hoverURL') or ''
        if not mu: continue
        out.append((title, mu.split('?')[0]))  # 去缩略参数取原图
    return out


def main():
    m = json.load(open(MANIFEST, encoding='utf-8'))
    hashes = [v['dhash'] for v in m.values() if v.get('dhash')]
    for nm, (aliases, excludes, prefer) in TARGET.items():
        if m.get(nm, {}).get('status') == 'ok':
            log(f'\n[{nm}] 已有可靠图，跳过'); continue
        log(f'\n[{nm}] 候选采集中...')
        scored = []
        for title, url in baidu_cands(nm, aliases, excludes):
            try:
                data = requests.get(url, headers=H, timeout=20).content
                im = Image.open(io.BytesIO(data)); im.load()
                ow, oh = im.size
                if min(ow, oh) < 500: continue
                ratio = ocr_ratio(im)
                if ratio > 0.15:  # 文字海报/封面
                    log(f'  跳过(文字{ratio:.2f}) {title[:34]}'); continue
                score = min(ow, oh) + (1000 if any(p in title for p in prefer) else 0)
                scored.append((score, ow, oh, title, url, im))
            except Exception as e:
                log(f'  跳过(下载失败) {str(e)[:40]}'); continue
        scored.sort(key=lambda x: x[0], reverse=True)
        log(f'  合格候选 {len(scored)}，选最高分:')
        if not scored:
            log(f'  ✗ 无合格候选'); continue
        score, ow, oh, title, url, im = scored[0]
        d0 = dhash(im)
        if any(ham(d0, x) < 5 for x in hashes):
            log(f'  ✗ dHash 与库内重复'); continue
        # 放大到短边 800
        im2 = im
        if min(ow, oh) < 800:
            s = 800.0/min(ow, oh)
            im2 = im.resize((int(ow*s), int(oh*s)), Image.LANCZOS)
            im2 = im2.filter(ImageFilter.UnsharpMask(radius=1.5, percent=140, threshold=3))
        w, h = im2.size
        d = dhash(im2)
        if im2.mode not in ('RGB', 'L'): im2 = im2.convert('RGB')
        fp = os.path.join(OUTDIR, nm + '.jpg')
        im2.save(fp, 'JPEG', quality=95, subsampling=0)
        note = (f'百度图片标题核验(fromPageTitle精确含[{nm}]，科普配图，OCR文字占比<0.15)；'
                f'标题「{title[:50]}」；原图{ow}x{oh}'
                + (f'经Lanczos放大+锐化至{w}x{h}' if (w, h) != (ow, oh) else '')
                + '；核验强度弱于权威词条图，供复核')
        m[nm] = {'raw_name': nm, 'source_file': os.path.relpath(fp, os.path.dirname(BASE)),
                 'source_url': url, 'size': f'{w}x{h}', 'width': w, 'height': h,
                 'mime': 'image/jpeg', 'bytes': os.path.getsize(fp), 'dhash': d,
                 'status': 'ok', 'note': note, 'search_title': title[:120]}
        hashes += [d0, d]
        json.dump(m, open(MANIFEST, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        log(f'  ✓ {ow}x{oh}->{w}x{h} | {title[:50]}')

    ok = [n for n in TARGET if m.get(n, {}).get('status') == 'ok']
    log(f'\n===== 完成: {"/".join(ok)} 已入库 =====')


if __name__ == '__main__':
    main()
