# -*- coding: utf-8 -*-
"""为全库每味药抓大医网 alt=药名 的权威原图, 作为药名-图片对应的交叉铁证。
保留现有展示图(网盘高清/其他源), 权威图作为 verify_reference 并存。
输出: 100本愺照片/权威参考图/{标准名}.jpg + 100本愺照片/权威核验索引.json
"""
import json,glob,re,os,hashlib,urllib.request,concurrent.futures
from PIL import Image
import io

BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHOTOS=glob.glob(os.path.join(BASE,'100本*照片'))[0]
MAN=os.path.join(PHOTOS,'herb_manifest.json')
IDX=os.path.join(PHOTOS,'dayi_index.json')
m=json.load(open(MAN,encoding='utf-8'))
idx=json.load(open(IDX,encoding='utf-8'))['index']
OUTDIR=os.path.join(PHOTOS,'权威参考图')
os.makedirs(OUTDIR,exist_ok=True)
HDR={'User-Agent':'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
PAT=re.compile(r'<img[^>]*src="(https://image\.dayi\.org\.cn/(?:img|public/uploads)/[^"?]+\.(?:jpg|jpeg|png)(?:\?[^"]*)?)"[^>]*alt="([^"]*)"')

# 异名 -> 大医网词条名 (覆盖前面salvage发现 + 常见药典异名)
ALIAS={
 '冬瓜仁':'冬瓜子','天南星':'制天南星','瓜蒌实':'瓜蒌','海金砂':'海金沙','泽兰叶':'泽兰',
 '乌头':'川乌','牵牛':'牵牛子','琐阳':'锁阳','生半夏':'半夏','皂刺':'皂角刺','皂角':'皂荚',
 '矾石':'白矾','苇茎':'芦根','蒺藜子':'蒺藜','辛夷花':'辛夷','青盐':'大青盐','麻子仁':'火麻仁',
 '龟板':'龟甲','雪上一枝蒿':'雪上一支蒿','岩白菜素':'岩白菜','炙红芪':'红芪','糯稻根须':'糯稻根',
 '鲜地黄':'生地黄','生附子':'附子','炮附子':'附子','白芨':'白及','淮山':'山药','玄明粉':'芒硝',
 ' Iwai':'', '青霜':'', '关木通':'',
}
# 标准名或别名 -> 大医ID
def resolve(nm):
    for cand in [nm, ALIAS.get(nm,'')]:
        if cand and cand in idx: return cand, idx[cand]
    return None,None

def fetch(nm):
    alt_name,did=resolve(nm)
    if not did:
        return nm,{'status':'NO_ENTRY','alt_label':None,'dayi_id':None,'source_page':None,'source_url':None}
    page='https://www.dayi.org.cn/cmedical/'+str(did)
    try:
        html=urllib.request.urlopen(urllib.request.Request(page,headers=HDR),timeout=20).read().decode('utf-8','ignore')
    except Exception as e:
        return nm,{'status':'PAGE_ERR','err':str(e)[:40],'alt_label':alt_name,'dayi_id':did,'source_page':page}
    # 优先 alt==别名(大医词条名), 其次 alt==标准名, 再次任一带 class="img" 的主图
    url=None; matched_alt=None
    for src,a in PAT.findall(html):
        if a==alt_name:
            url=src.split('?')[0]; matched_alt=a; break
    if not url:
        for src,a in PAT.findall(html):
            if a==nm:
                url=src.split('?')[0]; matched_alt=a; break
    if not url:
        # 兜底: 页面里 class="img" 的主图(通常是药品主图)
        mm=re.search(r'<img[^>]*src="(https://image\.dayi\.org\.cn/(?:img|public/uploads)/[^"?]+\.(?:jpg|jpeg|png))[^"]*"[^>]*class="img"[^>]*alt="([^"]*)"',html)
        if mm:
            url=mm.group(1); matched_alt=mm.group(2)
    if not url:
        return nm,{'status':'NO_ALT_IMG','alt_label':alt_name,'dayi_id':did,'source_page':page}
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=HDR),timeout=20).read()
        im=Image.open(io.BytesIO(b))
        im.verify()
        b=urllib.request.urlopen(urllib.request.Request(url,headers=HDR),timeout=20).read()
        im=Image.open(io.BytesIO(b)).convert('RGB')
        fp=os.path.join(OUTDIR,nm+'.jpg')
        open(fp,'wb').write(b)
        md5=hashlib.md5(b).hexdigest()
        return nm,{'status':'OK','alt_label':matched_alt,'dayi_id':did,'source_page':page,'source_url':url,
                   'width':im.width,'height':im.height,'bytes':len(b),'md5':md5,'file':fp}
    except Exception as e:
        return nm,{'status':'IMG_ERR','err':str(e)[:40],'alt_label':matched_alt,'dayi_id':did,'source_page':page,'source_url':url}

targets=list(m.keys())
res={}
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
    for nm,r in ex.map(fetch,targets):
        res[nm]=r

from collections import Counter
cnt=Counter(v['status'] for v in res.values())
print('全库权威参考图抓取:',len(res),'味')
for k,c in cnt.most_common(): print(' ',k,c)
print('\n无权威图(NO_ENTRY/NO_ALT_IMG/ERR)明细:')
for nm,v in res.items():
    if v['status']!='OK': print(' ',nm,v['status'],v.get('alt_label') or '')

out=os.path.join(PHOTOS,'权威核验索引.json')
json.dump({'fetched_at':__import__('datetime').datetime.now().isoformat(),'source':'www.dayi.org.cn (alt=药名 主图)','total':len(res),'index':res},
          open(out,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('\n已写',out)
