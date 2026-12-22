#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用定点换图：对复核确认「图1错误/图2正确」的药材，用大医网权威参考图定点替换展示图。
- 只处理传入的药名，不动其它。
- 备份原图到 备份/ 子目录（带时间戳），再覆盖。
- 更新 herb_manifest.json 的 alt_label/source_url/source_page/size/width/height/bytes/mime/dhash/note，移除 search_title。
- 有 --dry-run 只看不写。
用法: python3 replace_from_authority.py 地龙 射干 女贞子 ... [--dry-run]
"""
import json, os, shutil, sys, time
from PIL import Image, ImageFilter

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
ROOT = os.path.dirname(BASE)
MAN = os.path.join(BASE, 'herb_manifest.json')
AUTH = os.path.join(BASE, '权威核验索引.json')
BAKDIR = os.path.join(BASE, '_终审换图备份')


def dhash(path):
    im = Image.open(path).convert('L').resize((9, 8))
    px = list(im.getdata())
    bits = ''.join('1' if px[r * 9 + c] > px[r * 9 + c + 1] else '0'
                   for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'


def upscale(im, min_side=800):
    w, h = im.size
    s = min_side / min(w, h)
    nw, nh = round(w * s), round(h * s)
    im2 = im.resize((nw, nh), Image.LANCZOS)
    im2 = im2.filter(ImageFilter.UnsharpMask(radius=1.6, percent=150, threshold=3))
    return im2, (w, h), (nw, nh)


def main():
    args = [a for a in sys.argv[1:] if a != '--dry-run']
    dry = '--dry-run' in sys.argv
    if not args:
        print('用法: replace_from_authority.py 药名... [--dry-run]')
        return
    man = json.load(open(MAN, encoding='utf-8'))
    auth = json.load(open(AUTH, encoding='utf-8'))['index']
    os.makedirs(BAKDIR, exist_ok=True)
    stamp = time.strftime('%Y%m%d_%H%M%S')
    changed = 0
    for name in args:
        a = auth.get(name, {})
        if a.get('status') != 'OK' or not a.get('file') or not os.path.exists(a['file']):
            print(f'[{name}] 跳过：无权威参考图 ({a.get("status")})')
            continue
        rec = man.get(name)
        if not rec:
            print(f'[{name}] 跳过：manifest 无此味')
            continue
        sf = rec['source_file']
        target = sf if os.path.isabs(sf) else os.path.join(ROOT, sf)
        if not os.path.exists(target):
            print(f'[{name}] 跳过：目标展示图不存在 {target}')
            continue
        print(f'[{name}] alt={a.get("alt_label")} 权威={os.path.basename(a["file"])} → 目标={os.path.basename(target)}')
        if dry:
            continue
        # 备份（保留原扩展名与相对目录，避免同名覆盖）
        bname = f'{name}_{stamp}' + os.path.splitext(target)[1]
        shutil.copy2(target, os.path.join(BAKDIR, bname))
        # 换图
        im = Image.open(a['file']).convert('RGB')
        im2, orig, new = upscale(im, 800)
        im2.save(target, 'JPEG', quality=95, subsampling=0, optimize=True)
        # 更新 manifest
        rec['alt_label'] = a.get('alt_label', name)
        rec['source_url'] = a.get('source_url', '')
        rec['source_page'] = a.get('source_page', '')
        rec['size'] = f'{new[0]}x{new[1]}'
        rec['width'], rec['height'] = new
        rec['bytes'] = os.path.getsize(target)
        rec['mime'] = 'image/jpeg'
        rec['dhash'] = dhash(target)
        rec['status'] = 'ok'
        rec['note'] = (f'视觉终审复核确认原图为错误，改用大医网alt={a.get("alt_label")}权威原图'
                       f'({a.get("source_page","")})；权威原图{orig[0]}x{orig[1]}经Lanczos放大+锐化至{new[0]}x{new[1]}；'
                       f'原图备份于_终审换图备份/{bname}')
        rec.pop('search_title', None)
        changed += 1
        print(f'   → 已换图并更新 manifest（{orig[0]}x{orig[1]}→{new[0]}x{new[1]}，dhash={rec["dhash"]}）')
    if changed:
        json.dump(man, open(MAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'\nmanifest 已保存，共修正 {changed} 味')
    else:
        print('\n无改动' if not dry else '\n[dry-run] 无写入')


if __name__ == '__main__':
    main()
