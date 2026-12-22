#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取大医网(中国医药信息查询平台)中药材全库药名-ID索引。
权威带标注图源：https://www.dayi.org.cn/cmedical/{id}，详情图 alt=药名。
仅抓药名索引，不抓图片。输出 100本愺照片/dayi_index.json
"""
import urllib.request, re, json, time, concurrent.futures, os, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT  = os.path.join(BASE, '100本愺照片', 'dayi_index.json')
UA   = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}

def fetch_page(p):
    u = f'https://www.dayi.org.cn/cmedical?page={p}'
    for attempt in range(3):
        try:
            req = urllib.request.Request(u, headers=UA)
            h = urllib.request.urlopen(req, timeout=25).read().decode('utf-8', 'ignore')
            pairs = re.findall(r'/cmedical/(\d+)[^>]*>([^<]{1,20})<', h)
            return pairs
        except Exception:
            time.sleep(0.4 * (attempt + 1))
    return []

def main():
    total_pages = 1140
    print(f'抓取大医网药材索引，共 {total_pages} 页...', flush=True)
    t0 = time.time()
    idx = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for pi, pairs in enumerate(ex.map(fetch_page, range(1, total_pages + 1)), 1):
            for hid, name in pairs:
                name = name.strip()
                if name and name not in idx:
                    idx[name] = hid
            if pi % 100 == 0:
                print(f'  {pi}/{total_pages} 页, 累计 {len(idx)} 味, {time.time()-t0:.0f}s', flush=True)
    data = {'source': 'https://www.dayi.org.cn/cmedical', 'fetched_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'count': len(idx), 'index': idx}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f'完成: {len(idx)} 味, 耗时 {time.time()-t0:.0f}s', flush=True)
    print(f'输出: {OUT}', flush=True)
    # 抽样看常用药在不在
    for n in ['人参','黄芪','当归','生姜','饴糖','炉甘石','铜绿','硼砂','白芥子','芙蓉叶','苦参','丹参']:
        print(f'  {n}: {idx.get(n, "—")}', flush=True)

if __name__ == '__main__':
    main()
