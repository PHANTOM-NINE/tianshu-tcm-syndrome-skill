#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对28味「待人工」项，穷举本地所有来源目录的候选图，逐张视觉核验，
找出是否存在与药名相符的正确图——把「待人工」变成可自动核定。

- 候选图来自本地各来源目录（大医补全/中医百科/必应/百度/权威参考图/藥材照片），按简繁变体匹配、MD5去重。
- 每张图独立判定 正确/疑似错误/错误，结果写 JSONL，断点续跑。
- 用法: python3 verify_manual_candidates.py [--workers 4] [--prefer gate]
"""
import sys, os, json, glob, re, hashlib, time, argparse, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import visual_audit as va

ROOT = va.ROOT
BASE = os.path.join(ROOT, '100本愺照片')
REPORT = os.path.join(BASE, '视觉终审汇总.md')
OUT = os.path.join(BASE, 'manual_candidate_results.jsonl')
WLOCK = threading.Lock()

# 简繁变体
S2T = {'小麦':'小麥','罂粟壳':'罌粟殼','马钱子':'馬錢子','草乌叶':'草烏葉','松节':'松節',
       '满山红油':'滿山紅油','炮姜':'炮薑','牡荆油':'牡荊油','竹沥':'竹瀝','紫河车':'紫河車',
       '荷叶':'荷葉','鹤草芽':'鶴草芽','龙眼肉':'龍眼肉'}
T2S = {v:k for k,v in S2T.items()}

def variants(n):
    v = {n}
    if n in S2T: v.add(S2T[n])
    if n in T2S: v.add(T2S[n])
    return v

def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def collect_candidates():
    rep = open(REPORT, encoding='utf-8').read()
    sec = re.search(r'## 无权威图待人工（\d+ 味）.*?\n\n(.*?)\n\n##', rep, re.S)
    names = [re.match(r'- \*\*(.+?)\*\*', l).group(1)
             for l in sec.group(1).strip().splitlines() if l.startswith('- **')]
    dirs = [d for d in glob.glob(os.path.join(BASE, '*/'))
            if os.path.basename(d.rstrip('/')) != '_终审换图备份']
    tasks = []
    for n in names:
        vs = variants(n)
        seen = {}
        for d in dirs:
            for f in os.listdir(d):
                if not f.lower().endswith(('.jpg', '.png', '.webp')):
                    continue
                if os.path.splitext(f)[0] not in vs:
                    continue
                p = os.path.join(d, f)
                h = md5(p)
                if h in seen:
                    continue
                seen[h] = p
        # 展示图（manifest source_file）也纳入，确保覆盖当前在用图
        man = json.load(open(os.path.join(BASE, 'herb_manifest.json'), encoding='utf-8'))
        rec = man.get(n, {})
        sf = rec.get('source_file', '')
        if sf:
            cur = sf if os.path.isabs(sf) else os.path.join(ROOT, sf)
            if os.path.exists(cur) and md5(cur) not in seen:
                seen[md5(cur)] = cur
        for h, p in seen.items():
            tasks.append((n, os.path.relpath(p, BASE), p))
    return names, tasks

def check_one(name, rel, path, prefer='gate', retries=4):
    img, sz = va.prep(path)
    chans = ['gate', 'kimi'] if prefer == 'gate' else ['kimi', 'gate']
    last = ''
    for i in range(retries):
        ch = chans[i % 2]
        try:
            content, reason, model = (va.call_gate if ch == 'gate' else va.call_kimi)(img, name)
            if content:
                obj = json.loads(content)
                return {'name': name, 'rel': rel, 'verdict': obj.get('verdict', ''),
                        'actual': obj.get('actual', ''), 'why': obj.get('why', ''),
                        'text': obj.get('text', ''), 'channel': ch, 'model': model, 'err': ''}
        except Exception as e:
            last = str(e)[:120]
            time.sleep(3 * (i + 1))
    return {'name': name, 'rel': rel, 'verdict': '', 'actual': '', 'why': '',
            'text': '', 'channel': '', 'model': '', 'err': last or 'failed'}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--prefer', default='gate')
    a = ap.parse_args()
    names, tasks = collect_candidates()
    done = set()
    if os.path.exists(OUT):
        for l in open(OUT, encoding='utf-8'):
            try:
                r = json.loads(l)
                done.add((r['name'], r['rel']))
            except Exception:
                pass
    todo = [t for t in tasks if (t[0], t[1]) not in done]
    print(f'待人工 {len(names)} 味；候选图 {len(tasks)} 张（去重后）；已完成 {len(done)}；本轮 {len(todo)}', flush=True)
    if a.workers <= 1:
        for n, rel, p in todo:
            r = check_one(n, rel, p, a.prefer)
            with WLOCK:
                with open(OUT, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
            print(f'[{n}] {r["verdict"] or "ERR"} | {os.path.basename(rel)} | {r["actual"][:50]}', flush=True)
            time.sleep(2)
    else:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = {ex.submit(check_one, n, rel, p, a.prefer): (n, rel) for n, rel, p in todo}
            for k, fut in enumerate(as_completed(futs), 1):
                r = fut.result()
                with WLOCK:
                    with open(OUT, 'a', encoding='utf-8') as f:
                        f.write(json.dumps(r, ensure_ascii=False) + '\n')
                print(f'[{k}/{len(todo)}] [{r["name"]}] {r["verdict"] or "ERR"} | {os.path.basename(r["rel"])} | {r["actual"][:50]}', flush=True)
    print('本轮完成', flush=True)

if __name__ == '__main__':
    main()
