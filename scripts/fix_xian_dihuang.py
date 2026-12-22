#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
修复硬伤：鲜地黄误用「干地黄.jpg」（鲜地黄≠干地黄，药典两个不同药材）。
改用大医网 alt=鲜地黄 精确权威原图（source_page /cmedical/304637）。
流程：备份原误用图 → 读权威原图 → LANCZOS+锐化放大短边800 → 覆盖 → 更新manifest字段+重算dhash → 校验。
"""
import json, os, shutil
from PIL import Image, ImageFilter

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
ROOT = os.path.dirname(BASE)
MAN = os.path.join(BASE, 'herb_manifest.json')
AUTH = os.path.join(BASE, '权威核验索引.json')
REF = os.path.join(BASE, '权威参考图', '鲜地黄.jpg')


def dhash(path):
    im = Image.open(path).convert('L').resize((9, 8))
    px = list(im.getdata())
    bits = ''
    for r in range(8):
        for c in range(8):
            bits += '1' if px[r * 9 + c] > px[r * 9 + c + 1] else '0'
    return f'{int(bits, 2):016x}'


def upscale(im, min_side=800):
    w, h = im.size
    s = min_side / min(w, h)
    nw, nh = round(w * s), round(h * s)
    im = im.resize((nw, nh), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=150, threshold=3))
    return im, (w, h), (nw, nh)


man = json.load(open(MAN, encoding='utf-8'))
auth = json.load(open(AUTH, encoding='utf-8'))['index']
a = auth['鲜地黄']
assert a['status'] == 'OK' and a['alt_label'] == '鲜地黄', '权威图alt不匹配，中止'
assert os.path.exists(REF), '权威参考图文件缺失'

rec = man['鲜地黄']
target = os.path.join(ROOT, rec['source_file'])
assert os.path.exists(target), '目标展示图缺失'

# 1. 备份误用图
bak = os.path.join(os.path.dirname(target), '鲜地黄_误用干地黄_备份.jpg')
shutil.copy2(target, bak)
print('备份误用图 →', bak)

# 2. 读权威原图并放大
im = Image.open(REF).convert('RGB')
im2, orig, new = upscale(im, 800)
im2.save(target, 'JPEG', quality=95, subsampling=0, optimize=True)
print(f'替换：原图{orig[0]}x{orig[1]} → {new[0]}x{new[1]} → {target}')

# 3. 更新 manifest
rec['alt_label'] = '鲜地黄'
rec['source_url'] = a['source_url']
rec['source_page'] = a['source_page']
rec['source_file'] = rec['source_file']  # 保持路径不变，内容已替换
rec['size'] = f'{new[0]}x{new[1]}'
rec['width'], rec['height'] = new
rec['bytes'] = os.path.getsize(target)
rec['mime'] = 'image/jpeg'
rec['dhash'] = dhash(target)
rec['note'] = ('大医网alt=鲜地黄精确权威原图(/cmedical/304637，药名与图严格对应)；'
               f'原误用「干地黄.jpg」已备份；权威原图{orig[0]}x{orig[1]}经Lanczos放大+锐化至{new[0]}x{new[1]}')
rec.pop('search_title', None)

json.dump(man, open(MAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('manifest 已更新')

# 4. 校验
chk = Image.open(target)
print('校验：', chk.size, os.path.getsize(target), 'bytes, dhash=', dhash(target))
print('note:', rec['note'])
