#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐药材缺口高清真实图（必应图片，多查询词+标题严格核验+高清筛选+dHash全局去重）
用法：
  python3 fill_missing_herbs.py --test 穿山甲 饴糖 斑蝥
  python3 fill_missing_herbs.py --all
"""
import os, re, json, html, time, argparse, urllib.parse, io
import requests
import opencc
from PIL import Image
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
MANIFEST = os.path.join(BASE, 'herb_manifest.json')
OUTDIR = os.path.join(BASE, '药材照片_必应补全')
os.makedirs(OUTDIR, exist_ok=True)
TARGET = '/tmp/target_list.json'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
CC = opencc.OpenCC('t2s')

def log(*a): print(*a, flush=True)

def dhash(img):
    g = img.convert('L').resize((9, 8))
    px = list(g.getdata())
    bits = ''.join('1' if px[r*9+c] > px[r*9+c+1] else '0' for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'

def ham(a, b): return (int(a, 16) ^ int(b, 16)).bit_count()

def norm(s):
    s = CC.convert(s)
    return re.sub(r'[\s<>/\\，。、（）()【】\[\]:：·\-—_]', '', s).lower()

def title_ok(title, nm):
    t, c = norm(title), norm(nm)
    if len(c) >= 4:
        return c in t or c[:3] in t
    return len(c) >= 2 and c in t

def bing_images(query, n=30):
    url = 'https://www.bing.com/images/search?q=' + urllib.parse.quote(query) + '&form=HDRSC2&first=1'
    try:
        r = requests.get(url, headers={'User-Agent': UA}, timeout=25)
        data = r.text
    except Exception as e:
        log(f'    搜索失败: {e}'); return []
    out = []
    for m in re.finditer(r'\sm="(\{&quot;[^\"]+)"', data):
        try:
            j = json.loads(html.unescape(m.group(1)))
            out.append({'murl': j.get('murl', ''), 'title': j.get('t', ''),
                        'mw': int(j.get('mw', 0) or 0), 'mh': int(j.get('mh', 0) or 0)})
        except Exception:
            pass
    return out[:n]

def download(url):
    try:
        r = requests.get(url, headers={'User-Agent': UA, 'Referer': 'https://www.bing.com/'}, timeout=25)
        return r.content if len(r.content) >= 6000 else None
    except Exception:
        return None

def load_state():
    m = json.load(open(MANIFEST, encoding='utf-8'))
    hashes = []
    for v in m.values():
        if v.get('dhash'): hashes.append(v['dhash'])
    return m, hashes

# 药典异名/学名映射（仅同源异名或炮制关系，保证药名与图为同一味）
ALIAS = {
 '关木通':['关木通','东北马兜铃'], '天仙子':['天仙子','莨菪子'],
 '巴豆':['巴豆 中药','巴豆树'], '砒石':['砒石 中药','信石 中药','红砒'],
 '千金子':['千金子 中药','续随子'], '哈蟆油':['哈蟆油','蛤蟆油 中药','田鸡油'],
 '罂粟壳':['罂粟壳 中药','御米壳'], '轻粉':['轻粉 中药','汞粉'],
 '闹羊花':['闹羊花 中药','羊踯躅'], '马钱子':['马钱子 中药','番木鳖'],
 '穿山甲':['穿山甲 药材','山甲珠'], '麻油':['麻油 中药','芝麻油'],
 '升药':['升药 中药','红升丹'], '地耳草':['地耳草','田基黄'],
 '月季花':['月季花 中药','月月红'], '松子仁':['松子仁 中药','海松子'],
 '枫香脂':['枫香脂','白胶香'], '海狗肾':['海狗肾','腽肭脐'],
 '海桐皮':['海桐皮 中药','刺桐皮'], '珍珠草':['珍珠草 中药','叶下珠'],
 '糯稻根须':['糯稻根须','糯稻根'], '紫苏':['紫苏 中药','紫苏叶'],
 '荠菜':['荠菜 中药','荠 药材'], '蜂房':['蜂房 中药','露蜂房'],
 '蝼蛄':['蝼蛄 中药','土狗 蝼蛄'], '饴糖':['饴糖','饴糖 中药'],
 '苘麻子':['苘麻子 中药','青麻子'], '隔山消':['隔山消','隔山撬'],
 '青礞石':['青礞石 中药','礞石'], '鲜地黄':['鲜地黄','地黄 鲜'],
 '凌霄花':['凌霄花 中药','紫葳'], '斑蝥':['斑蝥 中药','斑猫'],
 '马兜铃':['马兜铃 中药材'], '炙红芪':['炙红芪','红芪 饮片'],
 '草乌叶':['草乌叶','草乌 叶'], '蟾酥':['蟾酥 中药','蟾蜍酥'],
 '雪上一枝蒿':['雪上一枝蒿','雪上一枝蒿 药材'], '关木通':['关木通 药材'],
}

def collect_one(nm, hashes, min_side=400):
    aliases = ALIAS.get(nm, [nm])
    queries = []
    for a in aliases:
        queries += [a, f'{a} 中药材']
    queries = list(dict.fromkeys(queries))
    cands = []
    seen_url = set()
    for q in queries:
        for r in bing_images(q):
            if r['murl'] and r['murl'] not in seen_url and any(
                title_ok(r['title'], a) for a in [nm] + aliases):
                seen_url.add(r['murl']); cands.append(r)
        if len(cands) >= 10: break
    cands.sort(key=lambda r: r['mw'] * r['mh'], reverse=True)
    log(f'  候选 {len(cands)} 张（标题核验通过）')
    for r in cands:
        data = download(r['murl'])
        if not data: continue
        try:
            im = Image.open(io.BytesIO(data)); im.load()
        except Exception:
            continue
        w, h = im.size
        if w < min_side or h < min_side:
            continue
        d = dhash(im)
        if any(ham(d, x) < 5 for x in hashes):
            continue
        hashes.append(d)
        rec = {'raw_name': nm, 'alt_label': nm, 'source_file': '', 'source_url': r['murl'],
               'size': f'{w}x{h}', 'width': w, 'height': h,
               'mime': (im.format or 'JPEG').lower(), 'bytes': len(data), 'dhash': d,
               'status': 'ok', 'note': '必应图片(标题含药名核验)+高清筛选+dHash去重',
               'search_title': r['title'][:100]}
        return rec, data
    return None, None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--test', nargs='+')
    ap.add_argument('--all', action='store_true')
    args = ap.parse_args()

    manifest, hashes = load_state()
    tl = json.load(open(TARGET, encoding='utf-8'))
    target = tl['target']
    have = {n for n, v in manifest.items() if v.get('status') == 'ok'}
    missing = [n for n in target if n not in have]
    if args.test:
        missing = args.test
    log(f'待补 {len(missing)} 味: {" ".join(missing[:15])}...' if not args.test else f'测试: {missing}')

    ok, fail = [], []
    for i, nm in enumerate(missing, 1):
        log(f'\n[{i}/{len(missing)}] {nm}')
        try:
            rec, data = collect_one(nm, hashes, min_side=400)
            if not rec:
                log(f'  ✗ 一轮无合格图，放宽到300再试')
                rec, data = collect_one(nm, hashes, min_side=300)
            if rec_data := (rec and data):
                path = os.path.join(OUTDIR, re.sub(r'[^\w\u4e00-\u9fff]', '_', nm) + '.jpg')
                with open(path, 'wb') as f: f.write(data)
                rec['source_file'] = os.path.relpath(path, os.path.dirname(BASE))
                manifest[nm] = rec
                json.dump(manifest, open(MANIFEST, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
                log(f'  ✓ {rec["size"]} {rec["search_title"][:30]}')
                ok.append(nm)
            else:
                fail.append(nm); log('  ✗ 无合格图')
        except Exception as e:
            fail.append(nm); log(f'  ✗ 异常: {str(e)[:100]}')

    log(f'\n===== 完成: 成功 {len(ok)} / 失败 {len(fail)} =====')
    if fail: log('失败清单: ' + ' '.join(fail))

if __name__ == '__main__':
    main()
