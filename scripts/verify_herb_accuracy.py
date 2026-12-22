# -*- coding: utf-8 -*-
"""药材图-名准确性权威交叉核验 (非破坏性, 只读 manifest + 联网大医网, 结果写 /tmp)。

核验逻辑:
  对每味药, 从大医网详情页取 alt==药名 的主图原图, 与 manifest 现有图比对:
    - md5 相同      -> IDENTICAL  同图, 强证据(权威页alt标注==药名)
    - dHash 汉明<=5 -> NEAR       近同图(同批来源/轻微处理)
    - 无大医词条    -> NO_ENTRY   无权威页, 需其他手段
    - dHash 差异大  -> DIFFERENT  不同实拍图, 无法自动确认(不等于错误)
  跟来源分级叠加, 给每味打核验等级 A/B/C。
"""
import json,glob,re,os,hashlib,urllib.request,concurrent.futures,io
from PIL import Image

BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN=glob.glob(os.path.join(BASE,'100本*照片','herb_manifest.json'))[0]
IDX=glob.glob(os.path.join(BASE,'100本*照片','dayi_index.json'))[0]
m=json.load(open(MAN,encoding='utf-8'))
idx=json.load(open(IDX,encoding='utf-8'))['index']
HDR={'User-Agent':'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
PAT=re.compile(r'<img[^>]*src="(https://image\.dayi\.org\.cn/(?:img|public/uploads)/[^"?]+\.(?:jpg|jpeg|png)(?:\?[^"]*)?)"[^>]*alt="([^"]*)"')

def md5_bytes(b): return hashlib.md5(b).hexdigest()
def dhash(im):
    im=im.convert('L').resize((9,8))
    px=list(im.getdata()); bits=''
    for r in range(8):
        for c in range(8):
            bits+='1' if px[r*9+c]>px[r*9+c+1] else '0'
    return int(bits,2)
def ham(a,b): return (int(a,16)^int(b,16)).bit_count()

def verify(nm):
    rec=m[nm]
    sf=rec.get('source_file','')
    fp=sf if os.path.isabs(sf) else os.path.join(BASE,sf)
    if not os.path.exists(fp):
        return nm,'FILE_MISSING',None,None,None,None
    try:
        cur=open(fp,'rb').read()
        cur_md5=md5_bytes(cur); cur_dh=dhash(Image.open(io.BytesIO(cur)))
    except Exception as e:
        return nm,'CUR_READ_ERR',str(e)[:30],None,None,None
    if nm not in idx:
        return nm,'NO_ENTRY',cur_md5,rec.get('dhash'),None,None
    did=idx[nm]
    try:
        html=urllib.request.urlopen(urllib.request.Request('https://www.dayi.org.cn/cmedical/'+str(did),headers=HDR),timeout=20).read().decode('utf-8','ignore')
    except Exception as e:
        return nm,'PAGE_ERR:'+str(e)[:20],cur_md5,rec.get('dhash'),None,None
    dayi_url=None
    for src,alt in PAT.findall(html):
        if alt==nm:
            dayi_url=src.split('?')[0]; break
    if not dayi_url:
        return nm,'NO_ALT_IMG',cur_md5,rec.get('dhash'),None,None
    try:
        dayi_b=urllib.request.urlopen(urllib.request.Request(dayi_url,headers=HDR),timeout=20).read()
        dayi_md5=md5_bytes(dayi_b); dayi_dh=dhash(Image.open(io.BytesIO(dayi_b)))
    except Exception as e:
        return nm,'IMG_ERR:'+str(e)[:20],cur_md5,rec.get('dhash'),dayi_url,None
    if cur_md5==dayi_md5: verdict='IDENTICAL'
    else:
        d=ham(str(cur_dh) if isinstance(cur_dh,str) else format(cur_dh,'016x'), dayi_dh if isinstance(dayi_dh,str) else format(dayi_dh,'016x'))
        verdict='NEAR' if d<=5 else 'DIFFERENT'
    return nm,verdict,cur_md5,format(cur_dh,'016x'),dayi_url,format(dayi_dh,'016x')

# 只核验网盘批次190味 + 高风险项(同源替换/百度/必应/大医中与网盘无关的跳过)
targets=[nm for nm,v in m.items() if not v.get('source_url') and v.get('status')=='ok']
extra=['关木通','雪上一枝蒿','岩白菜素','炙红芪','糯稻根须','鲜地黄','青霜']
for nm in extra:
    if nm in m and nm not in targets: targets.append(nm)
print('待核验',len(targets),'味')

res={}
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    for nm,verdict,cmd5,cdh,durl,ddh in ex.map(verify,targets):
        res[nm]={'verdict':verdict,'cur_md5':cmd5,'cur_dhash':cdh,'dayi_url':durl,'dayi_dhash':ddh}

from collections import Counter
cnt=Counter(v['verdict'] for v in res.values())
print('核验结论分布:',dict(cnt))
print('\n--- IDENTICAL (同图权威确认) ---')
print(' '.join(n for n,v in res.items() if v['verdict']=='IDENTICAL'))
print('\n--- NEAR (近同图) ---')
for n,v in res.items():
    if v['verdict']=='NEAR': print(' ',n,v['dayi_url'])
print('\n--- NO_ENTRY / NO_ALT_IMG / ERR (无权威页) ---')
for n,v in res.items():
    if v['verdict'] not in ('IDENTICAL','NEAR','DIFFERENT'): print(' ',n,v['verdict'])
print('\n--- DIFFERENT (不同实拍图, 需人工确认) 数量 ---')
diffs=[n for n,v in res.items() if v['verdict']=='DIFFERENT']
print(len(diffs),':',' '.join(diffs))

out='/tmp/herb_verify_result.json'
json.dump(res,open(out,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('\n结果已写',out)
