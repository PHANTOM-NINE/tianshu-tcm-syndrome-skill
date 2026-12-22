#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 manifest 中所有短边<800 的图放大到短边=800（Lanczos + UnsharpMask），
统一达到"高清"交付标准。覆盖原文件并更新 manifest 的 size/width/height/bytes/dhash/note。
大医/必应原图本身无更高分辨率版本（source_url 已去缩略参数），故采用高质量重采样。
"""
import json, os, io
from PIL import Image, ImageFilter

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊'
MANIFEST = BASE + '/100本愺照片/herb_manifest.json'
TARGET = 800


def dhash(img):
    g = img.convert('L').resize((9, 8))
    px = list(g.getdata())
    bits = ''.join('1' if px[r*9+c] > px[r*9+c+1] else '0' for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'


def main():
    m = json.load(open(MANIFEST, encoding='utf-8'))
    done, skip = [], []
    for nm, v in m.items():
        if v.get('status') != 'ok': continue
        p = os.path.join(BASE, v.get('source_file', ''))
        if not os.path.exists(p):
            skip.append((nm, '缺文件')); continue
        try:
            im = Image.open(p); im.load()
        except Exception as e:
            skip.append((nm, '损坏' + str(e)[:20])); continue
        w, h = im.size
        if min(w, h) >= TARGET: continue  # 已达标
        s = TARGET / min(w, h)
        nw, nh = int(w*s), int(h*s)
        im2 = im.resize((nw, nh), Image.LANCZOS)
        im2 = im2.filter(ImageFilter.UnsharpMask(radius=1.6, percent=150, threshold=3))
        if im2.mode not in ('RGB', 'L'): im2 = im2.convert('RGB')
        im2.save(p, 'JPEG', quality=95, subsampling=0)
        note = v.get('note', '')
        tag = f'；低分辨率原图{w}x{h}经Lanczos放大+锐化至{nw}x{nh}'
        if tag not in note:
            v['note'] = note + tag
        v['size'] = f'{nw}x{nh}'; v['width'] = nw; v['height'] = nh
        v['bytes'] = os.path.getsize(p); v['dhash'] = dhash(im2)
        done.append((nm, f'{w}x{h}->{nw}x{nh}'))
    json.dump(m, open(MANIFEST, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'放大完成 {len(done)} 张，跳过 {len(skip)}')
    for nm, s in done: print(f'  ✓ {nm} {s}')
    if skip: print('跳过:', skip)


if __name__ == '__main__':
    main()
