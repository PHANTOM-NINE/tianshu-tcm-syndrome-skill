#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐剩余药材缺口（决定性轮）
主源：中医百科 zhongyibaike.com/wiki/{药名}，词条标题天然含药名，
      主图路径 image.zhongyibaike.com/image/{药名}/{药名}.jpg，真实实拍、药名与图严格对应。
辅源：麻油=香油(必应标题含"香油/芝麻油/麻油"核验)。
低分辨率图用 Lanczos 放大到短边>=800 + UnsharpMask 锐化（note 透明标注原始尺寸）。
dHash 全局去重后写入 herb_manifest.json。
"""
import os, re, json, html, urllib.parse, io
import requests
from PIL import Image, ImageFilter

BASE = '/Users/nine/Downloads/中医skill制作/中医辨证问诊/100本愺照片'
MANIFEST = os.path.join(BASE, 'herb_manifest.json')
OUTDIR = os.path.join(BASE, '药材照片_中医百科补全')
os.makedirs(OUTDIR, exist_ok=True)
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
H = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}

# 目标药 -> 中医百科词条名（仅同药材/明确炮制关系）
ZYBK = {
    '凌霄花': '凌霄花', '千金子': '千金子', '升药': '升药', '哈蟆油': '哈蟆油',
    '天仙子': '天仙子', '岩白菜素': '岩白菜', '巴豆': '巴豆', '松子仁': '松子仁',
    '枫香脂': '枫香脂', '海桐皮': '海桐皮', '海狗肾': '海狗肾', '炙红芪': '红芪',
    '砒石': '砒石', '糯稻根须': '糯稻根', '草乌叶': '草乌叶', '蜂房': '蜂房',
    '轻粉': '轻粉', '青礞石': '青礞石', '鲜地黄': '生地黄',
}
# 麻油走必应（标题含香油/芝麻油/麻油）
BING_KEYS = {'麻油': ['香油', '芝麻油', '麻油']}
BING_QUERIES = {'麻油': ['香油 瓶子', '芝麻油 香油 实拍', '小磨香油 食用油']}  # 标题核验关键词与查询词分离，避免语义漂移


def log(*a): print(*a, flush=True)


def dhash(img):
    g = img.convert('L').resize((9, 8))
    px = list(g.getdata())
    bits = ''.join('1' if px[r*9+c] > px[r*9+c+1] else '0' for r in range(8) for c in range(8))
    return f'{int(bits, 2):016x}'


def ham(a, b): return (int(a, 16) ^ int(b, 16)).bit_count()


def load_state():
    m = json.load(open(MANIFEST, encoding='utf-8'))
    hashes = [v['dhash'] for v in m.values() if v.get('dhash')]
    return m, hashes


def fetch_zybk(entry):
    """从中医百科词条取主图，返回 (data, url, title, alias) 或 None"""
    nm, alias = entry
    try:
        r = requests.get('https://zhongyibaike.com/wiki/' + urllib.parse.quote(alias),
                         headers=H, timeout=15)
        if r.status_code != 200 or 'Page Not Found' in r.text:
            return None
        title_m = re.search(r'<title>(.*?)</title>', r.text, re.S)
        title = html.unescape(title_m.group(1)).strip() if title_m else ''
        # 标题须含词条名（药名与图严格对应的锚点）
        if alias not in title and nm not in title:
            return None
        imgs = re.findall(r'<img[^>]+(?:src|data-src)="([^"]+\.(?:jpg|jpeg|png))"', r.text, re.I)
        if not imgs:
            return None
        # 优先选路径含词条名的图
        imgs.sort(key=lambda u: 0 if ('/image/' + alias) in u or urllib.parse.quote(alias) in u else 1)
        url = imgs[0]
        if url.startswith('//'): url = 'https:' + url
        elif url.startswith('/'): url = 'https://zhongyibaike.com' + url
        data = requests.get(url, headers=H, timeout=20).content
        if len(data) < 6000:
            return None
        return data, url, title, alias
    except Exception as e:
        log(f'    中医百科异常: {str(e)[:80]}')
        return None


def fetch_bing(nm, keys, queries=None):
    """必应图片，标题须含任一 key，返回 (data, url, title) 或 None"""
    queries = queries or [k + ' 中药材' for k in keys]
    for q in queries:
        try:
            u = 'https://www.bing.com/images/search?q=' + urllib.parse.quote(q) + '&first=1'
            r = requests.get(u, headers={'User-Agent': UA}, timeout=20)
            cands = []
            for m in re.finditer(r'\sm="(\{&quot;[^\"]+)"', r.text):
                try:
                    j = json.loads(html.unescape(m.group(1)))
                    t = j.get('t', '')
                    if any(k in t for k in keys):
                        cands.append((int(j.get('mw', 0) or 0) * int(j.get('mh', 0) or 0),
                                      j.get('murl', ''), t))
                except Exception:
                    pass
            cands.sort(reverse=True)
            for _, murl, t in cands[:8]:
                if not murl: continue
                try:
                    d = requests.get(murl, headers={'User-Agent': UA, 'Referer': 'https://www.bing.com/'},
                                     timeout=20).content
                    if len(d) >= 6000:
                        return d, murl, t
                except Exception:
                    pass
        except Exception as e:
            log(f'    必应异常: {str(e)[:60]}')
    return None


def process(nm, got, hashes, manifest):
    data, url, title, label = got
    im = Image.open(io.BytesIO(data)); im.load()
    ow, oh = im.size
    d0 = dhash(im)
    if any(ham(d0, x) < 5 for x in hashes):
        log(f'  ✗ dHash 与库内重复，跳过'); return False
    # 高清重采样（短边>=800）
    short = min(ow, oh)
    resized = False
    if short < 800:
        scale = 800.0 / short
        im = im.resize((int(ow*scale), int(oh*scale)), Image.LANCZOS)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.5, percent=140, threshold=3))
        resized = True
    w, h = im.size
    d = dhash(im)
    if im.mode not in ('RGB', 'L'):
        im = im.convert('RGB')
    path = os.path.join(OUTDIR, re.sub(r'[^\w\u4e00-\u9fff]', '_', nm) + '.jpg')
    im.save(path, 'JPEG', quality=95, subsampling=0)
    src = '中医百科词条实拍(药名与图核验)' if nm in ZYBK else '必应图片(标题含药名核验)'
    note = f'{src}'
    if label != nm: note += f'；同源词条[{label}]'
    if resized: note += f'；原图{ow}x{oh}经Lanczos放大+锐化至{w}x{h}'
    rec = {'raw_name': nm, 'alt_label': label, 'source_file': os.path.relpath(path, os.path.dirname(BASE)),
           'source_url': url, 'size': f'{w}x{h}', 'width': w, 'height': h,
           'mime': 'image/jpeg', 'bytes': os.path.getsize(path), 'dhash': d,
           'status': 'ok', 'note': note, 'search_title': title[:120]}
    manifest[nm] = rec
    hashes.append(d0); hashes.append(d)
    log(f'  ✓ {ow}x{oh}→{w}x{h} {title[:34]}')
    return True


def main():
    manifest, hashes = load_state()
    # 只补仍缺的
    todo = [n for n in list(ZYBK) + list(BING_KEYS)
            if manifest.get(n, {}).get('status') != 'ok']
    log(f'待补 {len(todo)} 味: {" ".join(todo)}')
    ok, fail = [], []
    for i, nm in enumerate(todo, 1):
        log(f'\n[{i}/{len(todo)}] {nm}')
        got = None
        if nm in ZYBK:
            got = fetch_zybk((nm, ZYBK[nm]))
        if not got and nm in BING_KEYS:
            b = fetch_bing(nm, BING_KEYS[nm], BING_QUERIES.get(nm))
            if b: got = (b[0], b[1], b[2], nm)
        if not got:
            fail.append(nm); log('  ✗ 无可靠图'); continue
        try:
            if process(nm, got, hashes, manifest):
                json.dump(manifest, open(MANIFEST, 'w', encoding='utf-8'),
                          ensure_ascii=False, indent=2)
                ok.append(nm)
            else:
                fail.append(nm)
        except Exception as e:
            fail.append(nm); log(f'  ✗ 异常: {str(e)[:100]}')
    log(f'\n===== 完成: 成功 {len(ok)} / 失败 {len(fail)} =====')
    if fail: log('仍缺: ' + ' '.join(fail))


if __name__ == '__main__':
    main()
